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
from email.header import decode_header, make_header
from datetime import timezone
from email.utils import parseaddr, parsedate_to_datetime

from . import db, email_tracking, settings, tracker
from .detect import DETECTOR_VERSION, find_tracking_numbers

log = logging.getLogger("parcelhub")

SEARCH_WORDS = [
    "tracking", "shipped", "shipment", "dispatched", '"on its way"', '"out for delivery"',
    "delivery", "parcel", "package", "aliexpress", "temu", "shein", "amazon", "ebay", "iherb",
    "משלוח", "מעקב", "נשלח", "חבילה", "ההזמנה", "דואר", "נמסרה", "איסוף", "מכס", "שליח",
    '"out for delivery"', "delivered", "pickup", "customs", "order",
]
MAX_MESSAGES = 300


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


def scan(days: int | None = None) -> dict:
    cfg = settings.get_all()
    address, password = cfg.get("gmail_address"), cfg.get("gmail_app_password")
    if not address or not password:
        return {"ok": False, "error": "Gmail is not connected"}
    days = int(days or cfg.get("gmail_scan_days") or 30)

    if db.kv_get("detector_version") != DETECTOR_VERSION:
        with db.tx() as c:
            c.execute("DELETE FROM scanned_emails")
        db.kv_set("detector_version", DETECTOR_VERSION)

    added, seen_msgs, steps = [], 0, 0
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
        query = f'newer_than:{days}d -category:social ({" OR ".join(SEARCH_WORDS)})'
        # Gmail's own search syntax over IMAP; sent as a literal so Hebrew words work.
        imap.literal = query.encode("utf-8")
        typ, data = imap.uid("SEARCH", "CHARSET", "UTF-8", "X-GM-RAW")
        uids = (data[0].split() if data and data[0] else [])[-MAX_MESSAGES:]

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
            store = _store_name(msg.get("From", ""))
            pkg_ids = []
            for number in find_tracking_numbers(text):
                pkg, created = tracker.add_package(
                    number, title=subject[:120] or None, store=store,
                    source="gmail", email_subject=subject[:200], order_date=order_date)
                pkg_ids.append(pkg["id"])
                if created:
                    added.append(pkg["id"])
            # Turn "shipped / arrived / out for delivery / delivered" emails into journey steps.
            steps += email_tracking.handle_email(subject=subject, text=text, when=when, store=store,
                                                 package_ids=pkg_ids)
            with db.tx() as c:
                c.execute("INSERT OR IGNORE INTO scanned_emails(message_id, scanned_at) VALUES(?, ?)",
                          (mid, db.now_iso()))
    finally:
        try:
            imap.logout()
        except Exception:
            pass

    db.kv_set("last_gmail_scan", db.now_iso())
    db.kv_set("last_gmail_error", None)
    if added:
        tracker.refresh_async(added)
    return {"ok": True, "emails_checked": seen_msgs, "added": len(added), "steps": steps}
