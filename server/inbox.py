"""Messages forwarded from the phone become steps in a package's journey.

The ParcelHub Helper app (Android) forwards text messages that look like delivery
notices: "your parcel arrived in Israel", "the courier is on the way". A message is
linked to a package when it mentions the package's tracking number or order number.
A message with a tracking number ParcelHub doesn't know yet adds that package, unless
it asks for money or looks like a scam (payments.py). So does a message about a parcel
that gives the courier's own number ("משלוח מספר 123456789"): couriers that deliver
inside a country often tell of a parcel by text message only. A shop's confirmation of an
order ("your order 1234 was received") adds the order as a package with no parcel number
yet (orders.py): by the order's number, or with no number when it is a company's own SMS. A
message with no number joins the one open package its sender has been telling about. Anything
else is ignored.
"""
import hashlib
import re
from datetime import datetime, timedelta, timezone

from . import db, email_tracking, gmail, orders, payments, settings, talk, tracker
from . import statuses as S
from .detect import COURIER, TRACKING, find_numbers, find_tracking_numbers, is_strong, mentions

MAX_TEXT = 2000
KEEP_RECENT = 30
DOUBLE_WINDOW = timedelta(minutes=15)

RECENT_KEY = "inbox_recent"  # the last messages that arrived and what was done with each
SEEN_KEY = "inbox_seen"      # fingerprints of the last few minutes, to drop doubles

# A new package is only added for a message that is plainly about a delivery.
DELIVERY_RE = re.compile(
    r"\b(?:parcel|package|shipment|delivery|delivered|courier|tracking|pick ?up)\b|חביל|משלוח|שליח|מסירה|איסוף|דואר", re.I)

# A courier's own number adds a package only when the message names a parcel. "Your order is on its way,
# the courier arrives in 12 minutes" is a meal, and "free shipping" is an advertisement.
PARCEL_RE = re.compile(r"\b(?:parcel|package|shipment|consignment)\b|חביל|משלוח(?!\s*חינם)|דבר(?:\s+ה)?דואר", re.I)
# Never a package, and never a step: a code for signing in, and an advertisement.
LOGIN_CODE_RE = re.compile(r"קוד (?:ה)?אימות|קוד חד|סיסמה חד|\b(?:verification code|one[- ]time|OTP|passcode)\b", re.I)
AD_RE = re.compile(r"קופון|מבצע|הנחה|משלוח\s*חינם|\b(?:coupon|sale|free shipping|% ?off)\b", re.I)
SAME_SENDER_DAYS = 2        # a message may still come this long after its package was delivered
NUMBER_COMES_DAYS = 14      # a parcel told of without a number may get its number this long after
# A parcel with no number at all is started only by a company's own SMS that says "parcel" plainly. A company
# sends under a name in Latin letters; a person's message, a chat and a meal's "delivery" start nothing.
# The same holds for an order with no order number: only a company's own SMS starts it.
COMPANY_SENDER_RE = re.compile(r"^(?=(?:.*[A-Za-z]){3})[A-Za-z0-9 .&_\-]{3,11}$")
NAMES_A_PARCEL_RE = re.compile(r"\b(?:parcel|package)\b|חביל|דבר(?:\s+ה)?דואר", re.I)

APP_NAMES = {"com.whatsapp": "WhatsApp", "com.whatsapp.w4b": "WhatsApp", "org.telegram.messenger": "Telegram",
             "org.thunderdog.challegram": "Telegram", "com.facebook.orca": "Messenger", "com.viber.voip": "Viber",
             "org.thoughtcrime.securesms": "Signal", "com.google.android.gm": "Gmail", "com.google.android.gm.lite": "Gmail"}

# The Gmail app, when ParcelHub reads that mailbox itself (gmail.py). Its notification says what the email says,
# and it comes at once, while the mailbox is read later. So it may add a step to a package that is here, and it
# makes the mailbox be read now. But the email is the one that counts: where the email is a step, its
# notification is none, whichever came first (email_tracking.stands, drop_copies). And a notification of an
# email that the reader sent to himself is no step anywhere, once that email was read.
# Before this, the same email stood in a package's journey twice, and the reader's own daily digest of his mail
# stood there as a message "from me".
MAIL_APPS = {"com.google.android.gm", "com.google.android.gm.lite"}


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


def _squeeze(name: str | None) -> str:
    return re.sub(r"[\W_]+", "", name or "").lower()


def _same_sender(sender: str | None, label: str, anybody: bool = False) -> list[dict]:
    """The open packages this sender has been telling about. `anybody`: the sender is a chat or a plain phone
    number, where a friend writes as well as a courier. Then only what it told as a notice counts: a friend who
    once asked about a parcel by its number has not become that parcel's courier.

    Couriers give the number in their first message and often not in the next ("the courier is on his
    way"). Such a message belongs to the package this sender told about before, or to the package that
    carries the sender's name as its shop or its carrier ("GAASH" and "Temu / Gaash"). When there are two
    such packages nobody can tell which one is meant, and the message is left alone.
    """
    if not (sender or "").strip():
        return []                       # nobody to recognise
    since = (datetime.now(timezone.utc) - timedelta(days=SAME_SENDER_DAYS)).isoformat()
    open_ = db.query("SELECT id, tracking_number, order_ref, title, store, carrier, dest_country, handle_only, created_at FROM packages "
                     "WHERE archived = 0 AND (status != ? OR COALESCE(delivered_at, '') >= ?)", (S.DELIVERED, since))
    told = {e["package_id"] for e in db.query("SELECT package_id, description FROM events WHERE carrier = ?", (label,))
            if not (anybody and talk.talks((e["description"] or "")[2:]))}
    name = _squeeze(_store(sender))
    mine = []
    for p in open_:
        names = {_squeeze(part) for field in (p["store"], p["carrier"]) for part in re.split(r"[/(),·]", field or "")}
        if p["id"] in told or (len(name) >= 3 and name in names):
            mine.append(p)
    return mine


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
    # What the package is called in the list of messages and in the helper. A parcel with no number yet goes by
    # its sender, or by its order's number.
    title = (package.get("title") or ((package.get("store") or package.get("order_ref")) if package.get("handle_only") else None)
             or package["tracking_number"]) if package else None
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

    Returns {"result": "step" | "added" | "ignored" | "double" | "email" | "pay_unknown" | "scam_unknown", "package": title}.
    "email": a notification of the Gmail app that makes no step, because ParcelHub reads that mailbox itself:
    its email is a step already, or is the reader's own, or it tells of no package that is here.
    "pay_unknown": it asks for money for a package that is not here. Kept aside, no package was added.
    "scam_unknown": its link imitates an official site, and it names no package of ours. Left alone.
    """
    text = " ".join((text or "").split())[:MAX_TEXT]
    source = "sms" if source == "sms" else "notification"
    if len(text) < 6:
        return {"ok": True, "result": "ignored", "package": None, "package_id": None}
    mail = source == "notification" and app in MAIL_APPS and gmail.connected()
    waits = mail and bool(settings.get("gmail_auto_scan"))
    if waits:
        gmail.scan_soon()       # an email has just come: the mailbox is read now, and not at the next full hour
    if mail and email_tracking.own_read(text):
        return _remember(source, sender, text, when, "email", None)
    if _is_double(text, datetime.now(timezone.utc)):
        return _remember(source, sender, text, when, "double", None)

    # Who is speaking? A company that sends an SMS under its own name, and the sender of an email, are taken at
    # their word. A chat and a plain phone number are anybody: a courier's system, a shop's owner, a friend, a
    # family group. With the marks of talk it is a person talking (talk.py). What a person says about a parcel is
    # shown and not believed: it moves no status, starts no order and no parcel under a courier's own number, and
    # does not become "the sender's next message". Two things stay. It is a step of a package that it names by
    # its number. And a tracking number in a shape that only tracking numbers have still adds its package: the
    # tracking site says the rest, not the message.
    company = source == "sms" and bool(COMPANY_SENDER_RE.match((sender or "").strip()))
    anybody = not company and not (source == "notification" and app in MAIL_APPS)
    person = anybody and talk.talks(text)
    status = None if person else email_tracking.classify("", text)
    found = orders.refs(text)          # the order numbers it gives; a short one counts only from the order's own shop
    shop = _store(sender)
    upper = text.upper()
    if found and orders.serves_meals(sender) and (source == "sms" or app in MAIL_APPS):
        # Who serves meals tells of an order: it is a meal. The order that the restaurant's plain "order 1234
        # received" started a moment ago is taken away, and the number is remembered (tracker.not_a_parcel).
        # By a company's SMS and by an email's sender only. A chat goes by any name, a person's too, and a
        # name must not be enough for a chat to take an order away.
        tracker.not_a_parcel(found, [sender])
    matched = [p for p in db.query("SELECT id, tracking_number, order_ref, title, store, dest_country, handle_only FROM packages")
               if (not p["handle_only"] and mentions(upper, p["tracking_number"]))
               or orders.belongs(p["order_ref"], p["store"], found, shop)]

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
    if mail:
        # Where its email is a step already, it is no second one. And while the mailbox is being read it starts
        # no package: the email itself does, and that reading knows the reader's own emails by their address.
        new_to = [p for p in matched if not email_tracking.stands(p["id"], text)]
        if (matched and not new_to) or (waits and not matched):
            return _remember(source, sender, text, when, "email", None)
        matched = new_to
    junk = bool(LOGIN_CODE_RE.search(text))
    about_delivery = bool(status or asks or DELIVERY_RE.search(text))
    numbers = find_numbers(text)
    number = next((n for n, how in numbers if how == TRACKING and (not person or is_strong(n))), None) if about_delivery else None
    if not number and not person and PARCEL_RE.search(text):   # the courier's own number, in a message that names a parcel
        number = next((n for n, how in numbers if how == COURIER), None)
    # The shop says it got an order, and it is not a meal, a ticket or an advertisement (orders.py).
    order = (status == S.PENDING and not asks and not scam and not junk and orders.is_confirmation("", text)
             and not AD_RE.search(text) and not orders.is_not_a_parcel(text, sender=sender))
    if not matched and not junk and (not asks or payments.only_official(text)):
        theirs = _same_sender(sender, label, anybody)   # the open packages this sender has been telling about
        if number:
            try:
                # The number of the parcel this sender told of before without one: that parcel gets it.
                lately = (datetime.now(timezone.utc) - timedelta(days=NUMBER_COMES_DAYS)).isoformat()
                unnumbered = [p for p in theirs if p["handle_only"] and p["created_at"] >= lately]
                pkg = tracker.give_number(unnumbered[0]["id"], number) if len(unnumbered) == 1 else None
                if pkg is None:
                    # A friend who passes a number on is not the parcel's shop: the package does not take his name.
                    pkg, created = tracker.add_package(number, store=None if person else shop, source="sms")
                    if created and found and not person and (orders.is_strong(found[0]) or shop):
                        tracker.set_order_ref(pkg["id"], found[0])
                matched = [pkg]
            except ValueError:
                pass
        elif order and (found or company) and not tracker.order_dismissed(found, shop):
            # A new order: it becomes a package now, with no parcel number so far. It comes before "the sender's
            # one open package": a confirmation is a new order, not news of the last one.
            # It needs the order's number. Without one, only a company's own SMS starts it: a chat goes by the name
            # that the reader or the other side gave it, and "your order was approved" is said there of a table,
            # a ride and a booking just as well.
            matched, created = [tracker.add_unnumbered(shop, when, order_ref=found[0] if found else None)], True
        elif about_delivery and not asks and not AD_RE.search(text) and not person:
            if len(theirs) == 1:                     # no number in it: the sender's next message about its one package
                matched = theirs
            elif (not theirs and source == "sms" and status != S.DELIVERED
                  and COMPANY_SENDER_RE.match((sender or "").strip()) and NAMES_A_PARCEL_RE.search(text)):
                # A company tells of a parcel and gives no number. (One that was handed over already is not started.)
                matched, created = [tracker.add_unnumbered(shop, when)], True
    elif len(matched) == 1 and matched[0]["handle_only"] and number and not asks and not scam and not junk:
        # It names an order that is here without a parcel number, and gives the number: the order gets it.
        matched = [tracker.give_number(matched[0]["id"], number) or matched[0]]
    if created and not status and not scam and not asks and not person:
        status = S.IN_TRANSIT  # a courier that tells of a parcel has it, whatever words it chose
    if not matched and asks:  # kept aside: if that package is added later, the request joins it
        tracker.keep_request(when, text, label, status)
        return _remember(source, sender, text, when, "pay_unknown", None)
    if not matched:
        return _remember(source, sender, text, when, "ignored", None)

    if scam:
        status = None  # an imitation is kept and shown as one, but it does not move the package's status
    if order and len(matched) == 1 and matched[0]["handle_only"]:
        # The shop's link ends with the reader's own country's ending: a delivery inside the country, with no customs.
        tracker.set_local(matched[0]["id"], orders.country_of(settings.homes(), text=text))
    added = 0
    for p in matched:
        if _add_event(p["id"], when, text, status, label):
            added += 1
        email_tracking.recompute(p["id"])
    result = "added" if created else ("step" if added else "double")
    return _remember(source, sender, text, when, result, matched[0])
