"""Messages forwarded from the phone become steps in a package's journey.

The ParcelHub Helper app (Android) forwards text messages that look like delivery
notices: "your parcel arrived in Israel", "the courier is on the way". A message is
linked to a package when it mentions the package's tracking number or order number.
A message with a tracking number ParcelHub doesn't know yet adds that package, unless
it asks for money or looks like a scam (payments.py). Anything else is ignored.
"""
import hashlib
import re
from datetime import datetime, timedelta, timezone

from . import db, email_tracking, payments, settings, tracker
from .detect import find_tracking_numbers

MAX_TEXT = 2000
KEEP_RECENT = 30
DOUBLE_WINDOW = timedelta(minutes=15)

RECENT_KEY = "inbox_recent"  # the last messages that arrived and what was done with each
SEEN_KEY = "inbox_seen"      # fingerprints of the last few minutes, to drop doubles

# A new package is only added for a message that is plainly about a delivery.
DELIVERY_RE = re.compile(
    r"\b(?:parcel|package|shipment|delivery|delivered|courier|tracking|pick ?up)\b|חביל|משלוח|שליח|מסירה|איסוף|דואר", re.I)

APP_NAMES = {"com.whatsapp": "WhatsApp", "com.whatsapp.w4b": "WhatsApp"}


def _label(source: str, app: str | None, sender: str | None) -> str:
    """Shown next to the step, where a carrier's name normally is: "SMS · Cheetah"."""
    app = app or ""
    if source == "sms" or "messag" in app or "mms" in app:
        kind = "SMS"
    else:
        kind = APP_NAMES.get(app, "Message")
    sender = " ".join((sender or "").split())[:40]
    return f"{kind} · {sender}" if sender else kind


def _store(sender: str | None) -> str | None:
    """A sender written in letters ("CHEETAH") is a name worth keeping; a phone number is not."""
    sender = " ".join((sender or "").split())[:40]
    return sender if re.search(r"[^\W\d_]{3}", sender) else None


def _is_double(text: str, now: datetime) -> bool:
    """The same text again within a few minutes: an SMS and its notification, or a retry."""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]
    seen = {}
    for key, at in db.kv_get(SEEN_KEY, {}).items():
        try:
            if now - datetime.fromisoformat(at) < DOUBLE_WINDOW:
                seen[key] = at
        except ValueError:
            pass
    double = digest in seen
    seen.setdefault(digest, now.isoformat())
    db.kv_set(SEEN_KEY, seen)
    return double


def _add_event(pid: int, when: str, text: str, status: str | None, label: str) -> bool:
    desc = "💬 " + text[:300]
    # The same message can arrive by two routes a moment apart, one of them cut short.
    for e in db.query("SELECT description FROM events WHERE package_id = ? AND description LIKE '💬 %' "
                      "ORDER BY id DESC LIMIT 5", (pid,)):
        if e["description"][:60] == desc[:60]:
            return False
    with db.tx() as c:
        cur = c.execute(
            "INSERT OR IGNORE INTO events(package_id, time, description, location, status, carrier) VALUES(?,?,?,?,?,?)",
            (pid, when, desc, None, status, label))
        return cur.rowcount > 0


def _remember(source: str, sender: str | None, text: str, when: str, result: str,
              package: dict | None) -> dict:
    title = (package.get("title") or package["tracking_number"]) if package else None
    if result != "double":
        recent = db.kv_get(RECENT_KEY, [])
        entry = {"when": when, "source": source, "sender": " ".join((sender or "").split())[:40],
                 "preview": text[:140], "result": result, "package": title,
                 "package_id": package["id"] if package else None}
        if result == "pay_unknown":  # the number it names, so the reader can add that package with one tap
            entry["number"] = next(iter(find_tracking_numbers(text)), None)
        recent.insert(0, entry)
        db.kv_set(RECENT_KEY, recent[:KEEP_RECENT])
    return {"ok": True, "result": result, "package": title, "package_id": package["id"] if package else None}


def recent() -> list[dict]:
    """The last messages and what was done with each. A request that waited for a package says so once the package is here."""
    items = db.kv_get(RECENT_KEY, [])
    for m in items:
        if m.get("result") == "pay_unknown" and m.get("number"):
            pkg = db.one("SELECT id, title, tracking_number FROM packages WHERE tracking_number = ?", (m["number"],))
            if pkg:
                m.update(result="step", package=pkg["title"] or pkg["tracking_number"], package_id=pkg["id"])
    return items


def clear_recent() -> None:
    db.kv_set(RECENT_KEY, [])


def asked_elsewhere(days: int = 7) -> dict | None:
    """Lately, did messages ask for money for packages that are not here? How many, and when the last one came.

    The app says so on its main screen: such a message is usually a scam, and sometimes a parcel of
    the reader's that ParcelHub does not know yet.
    """
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    whens = [m["when"] for m in recent() if m.get("result") == "pay_unknown" and (m.get("when") or "") >= since]
    return {"count": len(whens), "latest": max(whens)} if whens else None


def to_iso(millis: int | None) -> str:
    """The phone sends the arrival time in milliseconds; a time that is far off is replaced by now."""
    now = datetime.now(timezone.utc).replace(microsecond=0)
    if millis:
        try:
            at = datetime.fromtimestamp(millis / 1000, timezone.utc).replace(microsecond=0)
            if abs(now - at) < timedelta(days=3):
                return at.isoformat()
        except (ValueError, OverflowError, OSError):
            pass
    return now.isoformat()


def handle(*, source: str, app: str | None, sender: str | None, text: str, when: str) -> dict:
    """Use one forwarded message.

    Returns {"result": "step" | "added" | "ignored" | "double" | "pay_unknown" | "scam_unknown", "package": title}.
    "pay_unknown": it asks for money for a package that is not here. Kept aside, no package was added.
    "scam_unknown": its link imitates an official site, and it names no package of ours. Left alone.
    """
    text = " ".join((text or "").split())[:MAX_TEXT]
    source = "sms" if source == "sms" else "notification"
    if len(text) < 6:
        return {"ok": True, "result": "ignored", "package": None, "package_id": None}
    if _is_double(text, datetime.now(timezone.utc)):
        return _remember(source, sender, text, when, "double", None)

    status = email_tracking.classify("", text)
    refs = email_tracking.find_order_refs(text)
    upper = text.upper()
    matched = [p for p in db.query("SELECT id, tracking_number, order_ref, title, dest_country FROM packages")
               if p["tracking_number"] in upper or (p["order_ref"] and p["order_ref"] in refs)]

    # Scams and money first (payments.py). A message whose link imitates an official site is a scam
    # whatever it says, and a message that asks for money and names a number we do not know is the
    # classic parcel scam. Neither adds a package. The one exception: every link in it leads to an
    # official site, so it can take nobody to a scammer.
    scam = payments.is_imitation(text, settings.homes(matched[0]["dest_country"] if matched else None))
    asks = payments.is_request(text)
    label = _label(source, app, sender)
    created = False
    if not matched and scam:
        return _remember(source, sender, text, when, "scam_unknown", None)
    if not matched and (not asks or payments.only_official(text)):
        numbers = find_tracking_numbers(text)
        if numbers and (status or asks or DELIVERY_RE.search(text)):
            try:
                pkg, created = tracker.add_package(numbers[0], store=_store(sender), source="sms")
                matched = [pkg]
            except ValueError:
                pass
    if not matched and asks:  # kept aside: if that package is added later, the request joins it
        tracker.keep_request(when, text, label, status)
        return _remember(source, sender, text, when, "pay_unknown", None)
    if not matched:
        return _remember(source, sender, text, when, "ignored", None)

    if scam:
        status = None  # an imitation is kept and shown as one, but it does not move the package's status
    added = 0
    for p in matched:
        if _add_event(p["id"], when, text, status, label):
            added += 1
        email_tracking.recompute(p["id"])
    result = "added" if created else ("step" if added else "double")
    return _remember(source, sender, text, when, result, matched[0])
