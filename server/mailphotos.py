"""The delivery photo in a shop's "delivered" email, kept with the package. Only when the reader turned it on.

An email shows its pictures by having whatever reads it load them from the sender's server. ParcelHub reads the
reader's mailbox, so it can load such a picture too. It loads one kind only:

- the email reads "delivered" and is a step of a package that was followed here before that email came: a parcel
  that is first heard of when it is "delivered" is what a made-up delivery notice looks like;
- the picture's address is https and lies under the sender's own domain: the shop's file server, not another
  site's, and never a link that somebody put into a text message;
- it is a photo: a JPEG by its address and by its first bytes, and not a few bytes (a tracking dot, an icon).

The address is opened once, without cookies. A redirect is followed only inside the same site, and an address
that leads to this computer or to a private network is never opened. It is off until the reader turns it on
(Settings, Gmail), because loading a picture tells the sender's server that the email was read, and from where.

A name is looked up once, and the connection goes to the very address that was checked (`_load`). Looking it up
again for the connection would let its owner answer "a public address" the first time and "your home network"
the second. That is also why this never goes through a proxy: the check and the connection are made here.
"""
import hashlib
import ipaddress
import logging
import re
import socket
import time
from datetime import datetime, timezone
from email.message import Message
from email.utils import parseaddr
from html import unescape
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from . import db, email_tracking, photos, settings
from . import statuses as S
from .payments import _host, _registered

log = logging.getLogger("parcelhub")
MAX_PER_EMAIL = 2           # the first photos an email shows: the parcel at the door, and sometimes the door itself
MIN_BYTES = 8 * 1024        # less than this is no photo
TAKEN_KEY = "mail_photos_taken"     # the pictures that were taken already: one is never taken twice
KEEP_TAKEN = 500
MAX_ADDRESSES = 3           # a name's addresses that are tried, when the first does not answer
PATIENCE = 30.0             # seconds for one picture to arrive; the reading of the mailbox waits for it
_NAT64 = ipaddress.ip_network("64:ff9b::/96")      # an IPv4 address written as an IPv6 one, on a network without IPv4
_IMG = re.compile(r"<img\b[^>]*>", re.I)
_SRC = re.compile(r"""\bsrc\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.I)
_DOT = re.compile(r"""\b(?:width|height)\s*=\s*["']?[01]\s*(?:px)?["'\s/>]""", re.I)        # width="1": a tracking dot


def site_of(host: str | None) -> str:
    """The registered name a host lies under: "lamp-house.co.il" for "files.eu.lamp-house.co.il"."""
    host = (host or "").strip(".").lower()
    labels = host.split(".")
    if len(labels) < 2 or not host.isascii() or not all(labels):
        return ""
    return ".".join(labels[max(0, _registered(labels)):])


def sender_site(sender: str | None) -> str:
    """The site an email's sender writes from, by the address in its "From"."""
    address = parseaddr(sender or "")[1]
    return site_of(address.rpartition("@")[2]) if "@" in address else ""


def html_of(msg: Message) -> str:
    """The email as its sender laid it out, with the addresses of its pictures."""
    parts = []
    for part in msg.walk():
        if part.get_content_type() != "text/html" or part.get_filename():
            continue
        try:
            parts.append((part.get_payload(decode=True) or b"").decode(part.get_content_charset() or "utf-8", errors="replace"))
        except Exception:
            continue
    return "\n".join(parts)


def candidates(html: str, sender: str | None) -> list[str]:
    """The addresses of the photos an email shows from its sender's own site, in the email's order."""
    site = sender_site(sender)
    found: list[str] = []
    for tag in _IMG.findall(html or "") if site else []:
        if _DOT.search(tag):
            continue
        m = _SRC.search(tag)
        src = unescape((m.group(1) or m.group(2) or "").strip()) if m else ""
        try:
            parts = urlsplit(src)
            port = parts.port
        except ValueError:
            continue
        host, before_at = _host(src)
        if parts.scheme.lower() != "https" or before_at or port not in (None, 443):
            continue
        if site_of(host) != site or not re.search(r"\.jpe?g$", parts.path, re.I):
            continue
        if src not in found:
            found.append(src)
    return found[:MAX_PER_EMAIL]


def _shown(name: str | None) -> str:
    """A name as it may stand in the log: it comes from an email, so nothing but the letters of a name."""
    return re.sub(r"[^a-z0-9.\-]", "?", (name or "").lower()[:80]) or "?"


def _addresses(host: str | None) -> list[str]:
    """The addresses a name leads to, when every one of them is out on the internet. Otherwise none: a name that
    also leads to this computer, a home network or a VPN is not opened at all. IPv4 first: a server in a container
    often has no way out over IPv6."""
    try:
        found = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return []
    out: list[str] = []
    for info in found:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            return []
        inside = ip
        if ip.version == 6 and ip.ipv4_mapped:          # "::ffff:10.0.0.5" reaches 10.0.0.5
            inside = ip.ipv4_mapped
        elif ip.version == 6 and ip in _NAT64:
            inside = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        if not inside.is_global or inside.is_multicast:
            return []
        if str(ip) not in out:
            out.append(str(ip))
    return sorted(out, key=lambda address: ":" in address)


def _load(url: str, host: str, address: str) -> tuple[str | None, bytes | None]:
    """Asks the server at `address`, and no other, for `url`. Returns where it sends us on, or what it sent.

    The connection goes to the address that `_addresses` checked. The name still has its say: it is the name the
    server is asked for, and the name its certificate has to carry (`sni_hostname`), so another server at that
    address cannot answer in its place."""
    parts = urlsplit(url)
    at = f"[{address}]" if ":" in address else address
    pinned = urlunsplit(("https", at, parts.path or "/", parts.query, ""))
    headers = {"Host": host, "Accept": "image/jpeg,image/*;q=0.8", "User-Agent": "ParcelHub"}
    until = time.monotonic() + PATIENCE
    with httpx.Client(trust_env=False, follow_redirects=False, timeout=15) as client:
        with client.stream("GET", pinned, headers=headers, extensions={"sni_hostname": host}) as r:
            if r.status_code in (301, 302, 303, 307, 308):
                return (r.headers.get("location") or None), None
            if r.status_code != 200:
                log.info("No delivery photo from %s: it answered %s", _shown(host), r.status_code)
                return None, None
            data = bytearray()
            for chunk in r.iter_bytes():
                data += chunk
                if len(data) > photos.MAX_BYTES or time.monotonic() > until:
                    log.info("No delivery photo from %s: too big, or too slow", _shown(host))
                    return None, None
            return None, bytes(data)


def fetch(url: str, site: str) -> bytes | None:
    """The photo at this address, or None. Every address on the way has to be https, under `site`, and public."""
    for _ in range(3):          # the address itself, and at most two redirects inside the same site
        try:
            parts = urlsplit(url)
            host, port = (parts.hostname or "").lower(), parts.port
        except ValueError:
            return None
        if parts.scheme.lower() != "https" or port not in (None, 443) or parts.username is not None \
                or not site or site_of(host) != site:
            log.info("No delivery photo: the address is not the sender's own (%s)", _shown(site))
            return None
        addresses = _addresses(host)
        if not addresses:
            log.info("No delivery photo from %s: the name leads nowhere, or not out to the internet", _shown(host))
            return None
        moved = data = None
        for n, address in enumerate(addresses[:MAX_ADDRESSES]):
            try:
                moved, data = _load(url, host, address)
                break
            except (httpx.ConnectError, httpx.ConnectTimeout) as e:
                if n + 1 == len(addresses[:MAX_ADDRESSES]):
                    log.info("No delivery photo from %s: no connection (%s)", _shown(host), type(e).__name__)
                    return None
            except (httpx.HTTPError, OSError, ValueError) as e:
                log.info("No delivery photo from %s: %s", _shown(host), type(e).__name__)
                return None
        if moved:
            url = urljoin(url, moved)
            continue
        kind = photos.kind_of(data) if data else None
        if kind and kind[0] == "image/jpeg" and len(data) >= MIN_BYTES:
            return data
        if data is not None:
            log.info("No delivery photo from %s: what it sent is not a photo (%d bytes)", _shown(host), len(data))
        return None
    return None


def followed_before(pid: int, when: str) -> bool:
    """Was this package here before the email of `when`? It was added before it, or a step of it is older."""
    try:
        sent = datetime.fromisoformat(when)
    except (TypeError, ValueError):
        return False
    if sent.tzinfo is None:
        sent = sent.replace(tzinfo=timezone.utc)
    known = db.query("SELECT created_at AS at FROM packages WHERE id = ? UNION ALL SELECT time FROM events WHERE package_id = ?",
                     (pid, pid))
    for row in known:
        try:
            at = datetime.fromisoformat(row["at"])
        except (TypeError, ValueError):
            continue
        if (at if at.tzinfo else at.replace(tzinfo=timezone.utc)) < sent:
            return True
    return False


def keep(msg: Message, subject: str, text: str, sender: str | None, when: str | None, message_id: str) -> int:
    """Takes the delivery photo of this email, when it has one, and keeps it with its package. Returns how many
    pictures were added. `text` is the email's subject and body, and `when` the time it was sent, as the mailbox
    reader made them: the email's own step in a package carries that time."""
    if not when or not settings.get("gmail_photos") or email_tracking.classify(subject, text) != S.DELIVERED:
        return 0
    # This very email, not another with its subject. And only a package that was followed before it came.
    packages = {pid for pid in email_tracking.where_it_stands(subject, when) if followed_before(pid, when)}
    if not packages:
        return 0
    site, added = sender_site(sender), 0
    for url in candidates(html_of(msg), sender):
        mark = hashlib.sha1(f"{message_id}|{urlsplit(url).path}".encode("utf-8")).hexdigest()[:20]
        taken = db.kv_get(TAKEN_KEY, [])
        if mark in taken:
            continue                # taken before: not again, even if the reader deleted it since
        data = fetch(url, site)
        if not data:
            continue                # not reachable now, or no photo: the next reading of this email may try again
        for pid in sorted(packages):
            try:
                photos.add(pid, data)
                added += 1
            except (photos.TooMany, photos.NotAPicture):
                pass
        db.kv_set(TAKEN_KEY, (taken + [mark])[-KEEP_TAKEN:])
        log.info("A delivery photo from %s was kept with its package (%d bytes)", _shown(site), len(data))
    return added
