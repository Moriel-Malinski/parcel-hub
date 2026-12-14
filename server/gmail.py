"""Find tracking numbers in Gmail through IMAP with an app password.

Why IMAP + app password instead of Google OAuth: it needs no Google Cloud
project, no consent screen and no verification, which suits a self-hosted
app. The app only reads; it never changes, moves or deletes mail.
"""
import email
import html
import imaplib
import logging
import re
import threading
import time
from email.header import decode_header, make_header
from datetime import timezone
from email.utils import parseaddr, parsedate_to_datetime

from . import db, email_tracking, mailphotos, orders, payments, settings, tracker
from . import statuses as S
from .detect import DETECTOR_VERSION, find_tracking_numbers, normalize

log = logging.getLogger("parcelhub")

SEARCH_WORDS = [
    "tracking", "shipped", "shipment", "dispatched", '"on its way"', '"out for delivery"',
    "delivery", "parcel", "package", "aliexpress", "temu", "shein", "amazon", "ebay", "iherb",
    "משלוח", "מעקב", "נשלח", "חבילה", "ההזמנה", "דואר", "נמסרה", "איסוף", "מכס", "שליח",
    '"out for delivery"', "delivered", "pickup", "customs",
]
BASIC_WORDS = list(SEARCH_WORDS)     # the question as it was before orders: asked again if Gmail refuses the long one
# An order's confirmation often has none of those words ("Receipt for your order no. 1234"), so the word
# for an order is asked for too, in every language ParcelHub reads.
SEARCH_WORDS += [w for w in orders.MAIL_WORDS if w not in SEARCH_WORDS]
MAX_MESSAGES = 300
_STARTED = time.monotonic()
ZONE_WAIT = 10 * 60        # seconds to wait, after a start, for the app to say which time zone the reader is in


def _decode(value: str | None) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value


def _body_text(msg: email.message.Message) -> str:
    plain, rich = [], []
    for part in msg.walk():
        if part.get_content_maintype() == "multipart" or part.get_filename():
            continue
        ctype = part.get_content_type()
        if ctype not in ("text/plain", "text/html"):
            continue
        try:
            payload = part.get_payload(decode=True) or b""
            text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        except Exception:
            continue
        (plain if ctype == "text/plain" else rich).append(text)
    if rich:
        # Keep link targets: many shops only put the number inside a tracking URL.
        joined = "\n".join(rich)
        joined = re.sub(r"(?is)<(script|style).*?</\1>", " ", joined)
        joined = re.sub(r'(?i)href="([^"]+)"', r" \1 ", joined)
        joined = re.sub(r"(?s)<[^>]+>", " ", joined)
        plain.append(html.unescape(joined))
    return re.sub(r"[ \t\r\f\v]+", " ", "\n".join(plain))


def _store_name(from_header: str) -> str:
    name, addr = parseaddr(_decode(from_header))
    if name:
        return name.strip(' "')
    domain = addr.split("@")[-1] if "@" in addr else addr
    parts = domain.split(".")
    return parts[-2].capitalize() if len(parts) >= 2 else domain


def _all_mail_folder(imap: imaplib.IMAP4_SSL) -> str:
    typ, boxes = imap.list()
    for raw in boxes or []:
        line = raw.decode(errors="replace")
        if "\\All" in line:
            m = re.search(r'"([^"]+)"\s*$', line) or re.search(r"(\S+)\s*$", line)
            if m:
                return f'"{m.group(1)}"'
    return "INBOX"


def clean_password(pw: str) -> str:
    """App passwords are shown as 'abcd efgh ijkl mnop'; copying can add
    non-breaking or zero-width spaces, which Gmail rejects. Keep letters only."""
    return re.sub(r"[^A-Za-z0-9]", "", pw or "")


def test_login(address: str, app_password: str) -> None:
    imap = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    try:
        imap.login(address.strip(), clean_password(app_password))
    finally:
        try:
            imap.logout()
        except Exception:
            pass


def _ask(imap, days: int, words: list[str]) -> list[bytes]:
    """The ids of the emails of the last `days` days that hold one of the words. Raises when Gmail refuses the question."""
    query = f'newer_than:{days}d -category:social ({" OR ".join(words)})'
    # Gmail's own search syntax over IMAP; sent as a literal so Hebrew words work.
    imap.literal = query.encode("utf-8")
    typ, data = imap.uid("SEARCH", "CHARSET", "UTF-8", "X-GM-RAW")
    if typ != "OK":
        raise imaplib.IMAP4.error(f"search refused: {typ}")
    return data[0].split() if data and data[0] else []


def find_emails(imap, days: int) -> list[bytes]:
    """Asks Gmail which emails to read. The question grew long with the word for an order in every language.
    Should Gmail ever refuse it, the shorter question of before is asked, so that reading never stops."""
    try:
        return _ask(imap, days, SEARCH_WORDS)
    except imaplib.IMAP4.error as e:
        log.warning("Gmail refused the long search (%s). Asking with the shorter one.", e)
        return _ask(imap, days, BASIC_WORDS)


def packages_of(subject: str, text: str, store: str | None, order_date: str | None) -> tuple[list[int], list[int]]:
    """The packages an email brings: every tracking number in it. Returns (their ids, the ids just added).

    An email that asks for money, or whose link imitates an official site, brings none (payments.py):
    it counts only for a package that is already here, and handle_email links it to that one by its
    number. The one exception is a request whose every link leads to an official site.
    """
    head = text[:email_tracking.HEAD]
    if payments.is_imitation(head, settings.homes()) or (payments.is_request(head, exact=True) and not payments.only_official(head)):
        return [], []
    ids, new = [], []
    found = orders.refs(text)
    for number in find_tracking_numbers(text):
        pkg, created = None, False
        if not db.one("SELECT 1 AS x FROM packages WHERE tracking_number = ?", (normalize(number),)):
            # The parcel number of an order that is here already, started by its confirmation: that order gets it.
            order = tracker.order_awaiting_number(found, store)
            pkg = tracker.give_number(order["id"], number) if order else None
            created = pkg is not None
        if pkg is None:
            pkg, created = tracker.add_package(
                number, title=subject[:120] or None, store=store,
                source="gmail", email_subject=subject[:200], order_date=order_date)
        ids.append(pkg["id"])
        if created:
            new.append(pkg["id"])
    return ids, new


def is_own(sender: str | None, address: str | None) -> bool:
    """Did the reader send this email to himself? A note, or a digest of his other emails: it quotes what shops
    wrote and is none of them. Parcel numbers in it are still taken; it starts no order and is no step."""
    mine = (address or "").strip().lower()
    return bool(mine) and parseaddr(_decode(sender))[1].strip().lower() == mine


def order_of(subject: str, text: str, store: str | None, when: str | None, order_date: str | None,
             sender: str | None = None) -> int | None:
    """The package of the order this email confirms, started here. None when the email starts nothing.

    A shop confirms an order days before the parcel has a number, and some never send one. So the
    confirmation itself starts a package, in "Ordered", with no parcel number yet (orders.py). It needs
    the order's number, it has to be new (an old order has arrived long ago), and it must not be a meal,
    a ticket or a plan. An order that is here already, or that the reader deleted, is not started again.
    """
    head = text[:email_tracking.HEAD]
    if payments.is_imitation(head, settings.homes()) or payments.is_request(head, exact=True):
        return None
    if email_tracking.classify(subject, text) != S.PENDING or not orders.is_confirmation(subject, text):
        return None
    found = orders.refs(text)
    if not found or not orders.is_fresh(when) or orders.is_not_a_parcel(subject, text[len(subject):], sender or store):
        return None
    if any(orders.belongs(p["order_ref"], p["store"], found, store)
           for p in db.query("SELECT order_ref, store FROM packages WHERE order_ref IS NOT NULL")):
        return None                         # told of already: handle_email links this email to it
    if tracker.order_dismissed(found, store):
        return None
    return tracker.add_unnumbered(store, when, source="gmail", order_ref=found[0], subject=subject, order_date=order_date)["id"]


def shop_country(sender: str | None) -> str | None:
    """The reader's own country, when the email comes from an address with that country's ending (orders.country_of)."""
    return orders.country_of(settings.homes(), sender=sender)


def reread_due() -> bool:
    """This version reads emails differently from the one that read them, so they are to be read again."""
    return db.kv_get("detector_version") != DETECTOR_VERSION


def zone_settled() -> bool:
    """The reader's time zone is known, or it has been waited for long enough.

    Some emails give a time without a zone ("10 December, 0:31"), and it is the reader's own. The app
    tells the zone when it is opened, which after an update is a few seconds later than the server's
    start. Reading the emails again before that would date their steps by the server's clock, and a
    server in a data centre keeps another time than the reader does.
    """
    if settings.get("timezone") or settings.get("utc_offset") is not None:
        return True
    return time.monotonic() - _STARTED > ZONE_WAIT


def ready_to_reread() -> bool:
    return reread_due() and zone_settled()


def read_again() -> None:
    """The next reading of the mailbox reads all its emails again: a setting changed what is taken from them."""
    db.kv_set("detector_version", None)


def _start_reread() -> bool:
    """Forgets which emails were read, so that this scan reads them all again. False when there is no need, or not yet."""
    if not ready_to_reread():
        return False
    with db.tx() as c:
        c.execute("DELETE FROM scanned_emails")
    db.kv_set("detector_version", DETECTOR_VERSION)
    return True


def take(subject: str, text: str, sender: str, when: str | None, order_date: str | None,
         address: str | None) -> tuple[list[int], bool, int]:
    """What one email brings. `text` is its subject and its body, `address` the reader's own.
    Returns (the packages it added, did it start an order, the steps it added)."""
    store = _store_name(sender)
    pkg_ids, new = packages_of(subject, text, store, order_date)
    order, steps, own = None, 0, is_own(sender, address)
    if own:
        email_tracking.remember_own(subject)
    else:
        if orders.serves_meals(sender):
            # Who serves meals writes about an order: it is a meal. The order that the restaurant's plain text
            # message started is taken away, and the number is remembered (tracker.not_a_parcel).
            tracker.not_a_parcel(orders.refs(f"{subject}\n{text}"), orders.names_of(_decode(sender)))
        if not pkg_ids:             # no parcel number in it: is it a new order's confirmation?
            order = order_of(subject, text, store, when, order_date, sender)
            if order:
                pkg_ids = [order]
        # Turn "shipped / arrived / out for delivery / delivered" emails into journey steps.
        steps = email_tracking.handle_email(subject=subject, text=text, when=when, store=store,
                                            package_ids=pkg_ids, country=shop_country(sender))
    # The same email as a notification of the phone's email app, which the phone passed on: where the email is a
    # step now, that copy goes. The reader's own email is a step nowhere, so its copy goes wherever it is.
    email_tracking.drop_copies(subject, own)
    return new, bool(order), steps


def connected() -> bool:
    """Does ParcelHub read the mailbox itself?"""
    cfg = settings.get_all()
    return bool(cfg.get("gmail_address") and cfg.get("gmail_app_password"))


# The phone says that an email has just come (inbox.py): the mailbox is read now, and not at the next full hour.
# Emails often come two or three together, so the reading waits a moment, and one more reading follows if the
# phone spoke again meanwhile.
SOON = 8.0
RECENT_DAYS = 2     # that reading looks at the last two days only. The hourly one reads the whole period, as before.
_asked = threading.Event()
_reader_lock = threading.Lock()
_reader: threading.Thread | None = None


def _read_when_asked() -> None:
    while _asked.is_set():
        time.sleep(SOON)
        _asked.clear()
        try:
            scan(RECENT_DAYS, quick=True)
        except Exception:  # the next notification, or the next hour, tries again
            log.exception("Reading the mailbox after a notification failed")


def scan_soon() -> None:
    global _reader
    _asked.set()
    with _reader_lock:
        if _reader is None or not _reader.is_alive():
            _reader = threading.Thread(target=_read_when_asked, daemon=True, name="parcelhub-mail")
            _reader.start()


_scan_lock = threading.Lock()       # the hourly reading and one that the phone asked for do not run side by side


def scan(days: int | None = None, *, quick: bool = False) -> dict:
    """Reads the mailbox. `quick` is the reading that the phone asked for: it leaves the hourly reading's clock
    alone, and it does not start the reading of all emails again that follows an update."""
    with _scan_lock:
        return _scan(days, quick)


def _scan(days: int | None = None, quick: bool = False) -> dict:
    cfg = settings.get_all()
    address, password = cfg.get("gmail_address"), cfg.get("gmail_app_password")
    if not address or not password:
        return {"ok": False, "error": "Gmail is not connected"}
    days = int(days or cfg.get("gmail_scan_days") or 30)
    if not quick:
        _start_reread()

    added, seen_msgs, steps, orders_added = [], 0, 0, 0
    try:
        imap = imaplib.IMAP4_SSL("imap.gmail.com", 993)
        imap.login(address.strip(), clean_password(password))
    except imaplib.IMAP4.error as e:
        db.kv_set("last_gmail_error", str(e))
        return {"ok": False, "error": "Gmail login failed. Check the address and the app password."}
    except OSError as e:
        return {"ok": False, "error": f"Can't reach Gmail: {e}"}

    try:
        imap.select(_all_mail_folder(imap), readonly=True)
        uids = find_emails(imap, days)[-MAX_MESSAGES:]

        for uid in reversed(uids):
            typ, msg_data = imap.uid("FETCH", uid, "(BODY.PEEK[])")
            if not msg_data or not isinstance(msg_data[0], tuple):
                continue
            msg = email.message_from_bytes(msg_data[0][1])
            mid = msg.get("Message-ID") or f"uid-{uid.decode()}"
            if db.one("SELECT 1 FROM scanned_emails WHERE message_id = ?", (mid,)):
                continue
            seen_msgs += 1
            subject = _decode(msg.get("Subject"))
            text = subject + "\n" + _body_text(msg)
            try:
                sent = parsedate_to_datetime(msg.get("Date")).astimezone(timezone.utc).replace(microsecond=0)
                when, order_date = sent.isoformat(), sent.date().isoformat()
            except Exception:
                when = order_date = None
            sender = _decode(msg.get("From", ""))
            new, order, told = take(subject, text, sender, when, order_date, address)
            added += new
            orders_added += 1 if order else 0
            steps += told
            if cfg.get("gmail_photos") and not is_own(sender, address):
                try:        # the photo in a shop's "delivered" email (mailphotos.py)
                    mailphotos.keep(msg, subject, text, sender, when, mid)
                except Exception:   # a picture is an extra: the reading of the mailbox goes on without it
                    log.exception("Taking the photo of an email failed")
            with db.tx() as c:
                c.execute("INSERT OR IGNORE INTO scanned_emails(message_id, scanned_at) VALUES(?, ?)",
                          (mid, db.now_iso()))
    finally:
        try:
            imap.logout()
        except Exception:
            pass

    if not quick:
        db.kv_set("last_gmail_scan", db.now_iso())
    db.kv_set("last_gmail_error", None)
    if added:
        tracker.refresh_async(added)
    return {"ok": True, "emails_checked": seen_msgs, "added": len(added) + orders_added, "steps": steps}
