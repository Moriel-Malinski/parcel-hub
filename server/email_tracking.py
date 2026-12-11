"""Track packages from the emails stores and carriers send.

Shops and couriers email you at every step: order placed, shipped, arrived in
the country, out for delivery, ready for pickup, delivered. ParcelHub turns
each of those emails into a step in the package's journey.

An email is linked to a package when it mentions the package's tracking number
or its order number (e.g. Temu "PO-097-1234…", AliExpress "Order 8123…").
The shop's confirmation of a new order starts a package of its own, with no
parcel number yet (orders.py, gmail.order_of). Other order-only emails that
arrive before the tracking number is known are remembered and attached once
the package appears.
"""
import re
from datetime import datetime, timedelta, timezone, tzinfo

from . import db, orders, payments, phases, settings
from . import statuses as S
from .detect import mentions

# Out of customs and moving again: the parcel is on its way, although the words still say "customs".
RELEASED = re.compile(
    r"שחרור ממכס\s*[-–—:]?\s*(?:ה?יבוא\s*)?הושלם|שוחרר(?:ה)? מ(?:ה)?מכס|(?:הועבר|יצא)(?:ה)? מ(?:ה)?מכס|עבר(?:ה)? את (?:ה)?מכס|"
    r"released (?:from|by) customs|cleared customs|left customs|passed (?:through )?customs|handed over (?:from|by) customs|"
    r"customs (?:clearance )?(?:is |has been |was )?(?:complete|completed|finished|successful|cleared)|"
    r"clearance (?:is |has been |was )?(?:complete|completed|finished|successful)", re.I)

# "Has not passed customs yet" holds the same words and says the opposite.
NOT_RELEASED = re.compile(
    r"(?:\bnot|n't|\byet to|\bwaiting to|\bawaiting)\s+(?:yet\s+)?(?:been\s+)?(?:be\s+)?(?:passed|pass|cleared|clear|released|left|leave)\b[^.]{0,30}customs|"
    r"(?:לא|טרם|עדיין לא)\s+(?:עבר(?:ה)?|שוחרר(?:ה)?|יצא(?:ה)?|הועבר(?:ה)?)\s+(?:את\s+|מ)?(?:ה)?מכס", re.I)

# Checked in this order: the first rule that matches decides the step.
# Each pattern covers English and Hebrew wording shops commonly use.
RULES: list[tuple[str, re.Pattern]] = [
    (S.DELIVERED, re.compile(
        r"\b(?:has been delivered|was delivered|delivered successfully|your (?:order|package|parcel) (?:was|has been) delivered|"
        r"picked up by you|collected)\b|נמסר(?:ה)?\s+(?:בהצלחה|לך)|החבילה נמסרה|ההזמנה נמסרה|נאספה בהצלחה|נמסר ליעדו", re.I)),
    (S.READY_FOR_PICKUP, re.compile(
        r"\b(?:ready for (?:pick ?up|collection)|available for pick ?up|waiting for you at|arrived at (?:the )?(?:pick ?up|parcel) (?:point|locker|shop))\b|"
        r"ממתינה? לאיסוף|מוכנה? לאיסוף|הגיעה? לנקודת (?:ה)?איסוף|הגיעה? ללוקר|ממתינה? לך ב(?:לוקר|נקודת)", re.I)),
    (S.OUT_FOR_DELIVERY, re.compile(
        r"\b(?:out for delivery|on (?:its|the) way to you today|with (?:the|our) courier|arriving today)\b|"
        r"יצא(?:ה)? למסירה|יצא(?:ה)? לחלוקה|השליח בדרך|בדרך אליך היום|תגיע היום", re.I)),
    (S.EXCEPTION, re.compile(
        r"\b(?:delivery (?:attempt )?failed|failed delivery|unable to deliver|could not be delivered|returned to sender|delivery exception)\b|"
        r"לא נמסר(?:ה)?|ניסיון מסירה|מסירה נכשלה|הוחזר(?:ה)? לשולח", re.I)),
    (S.CUSTOMS, NOT_RELEASED),
    (S.IN_TRANSIT, RELEASED),
    (S.CUSTOMS, re.compile(r"\b(?:customs|import duty|clearance)\b|מכס|שחרור מהמכס", re.I)),
    (S.IN_TRANSIT, re.compile(
        r"\b(?:arrived in (?:your country|israel)|has arrived in|in transit|on (?:its|the) way|has shipped|was shipped|"
        r"has been shipped|shipped|dispatched)\b|"
        r"הגיע(?:ה)? (?:לישראל|לארץ)|נשלח(?:ה)?|בדרך אליך|בדרכ[וה] אליך|יצא(?:ה)? מהמחסן|במשלוח|נקלט(?:ה)? (?:אצלנו|במרכז|במחסן)", re.I)),
    (S.PENDING, orders.CONFIRMED),      # the shop got the order: orders.py has the wording, language by language
]

# In Hebrew one word says both "shipped" and "sent". A confirmation, a receipt or an order's details that were sent
# by email are not a parcel on its way: "אישור הזמנה נשלח למייל שלך", "פרטי ההזמנה נשלחו אליך במייל".
_A_PAPER = re.compile(r"(?:אישור|קבלה|חשבונית|פרטי|פירוט|מידע|קוד|סיכום|הודעה|מייל|אימייל)[^.!?\n]{0,25}$")
_BY_MAIL = re.compile(r"^[הו]?\s(?:(?:אליך|אלייך|לך|אליכם|לכם)\s)?(?:ב|ל|אל\s)(?:ה)?(?:מייל|אימייל|דוא\"?ל|דואר האלקטרוני|sms|מסרון|כתובת)", re.I)


def _says(rx: re.Pattern, text: str) -> re.Match | None:
    """Where a rule's wording stands in a text, leaving out "sent" when what was sent is a paper, by email."""
    for found in rx.finditer(text):
        if found.group(0).startswith("נשלח") and (_A_PAPER.search(text[:found.start()]) or _BY_MAIL.search(text[found.end():found.end() + 40])):
            continue
        return found
    return None


# "We'll tell you when it has shipped" is a promise, not news: after a confirmation it changes nothing.
_PROMISED = re.compile(r"(?:\b(?:when|once|as soon as|after|until|will|we['’]ll)\b|כש|ברגע ש|כאשר|לאחר ש|אחרי ש|נעדכן|נודיע)[^.!?\n]{0,50}$", re.I)

# Marketing mail mentions "free shipping" etc.; skip anything that looks like an ad.
AD_RE = re.compile(r"^\s*(?:פרסומת|advertisement|\[ad\])|\b(?:sale|% off|coupon|deal of the day)\b|קופון|מבצע", re.I)

def classify(subject: str, body: str) -> str | None:
    """Which step does this email announce? None if it isn't a shipping update."""
    if AD_RE.search(subject or ""):
        return None
    head = f"{subject}\n{(body or '')[:1500]}"
    for status, rx in RULES:
        if _says(rx, subject or ""):
            return status
    for status, rx in RULES:
        found = _says(rx, head)
        if found:
            if status == S.IN_TRANSIT and _PROMISED.search(head[max(0, found.start() - 60):found.start()]):
                said = orders.CONFIRMED.search(head)
                if said and said.start() < found.start():
                    return S.PENDING        # "Your order is confirmed. We will notify you when it has shipped."
            return status
    return None


# ---------- a list of tracking updates inside one email ----------
# Temu's "the shipping status of your order was updated" emails hold a list: what happened, then when,
# the newest first.
#   ... עדכוני המעקב האחרונים של החבילה שלך: <what> העדכני ביותר [place] 10 בדצמבר 2026 0:31 <what> 9 בדצמבר 2026 23:29 ...
# The subject of such an email says only that something changed. So each line becomes a step of its own,
# at its own time, and the package's status follows the newest of them.
UPDATES_START = re.compile(r"עדכוני (?:ה)?מעקב האחרונים[^:]{0,60}:|latest tracking updates[^:]{0,60}:", re.I)
UPDATES_END = re.compile(r"יש ללחוץ על|מעקב אחר הזמנתך|track your order|click (?:on )?[\"“']?track", re.I)
NEWEST_LABEL = re.compile(r"העדכני ביותר|\b(?:latest|most recent)\b", re.I)
_MARKS = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069\xa0]")     # direction marks and hard spaces
_MONTHS = {"ינואר": 1, "פברואר": 2, "מרץ": 3, "מרס": 3, "אפריל": 4, "מאי": 5, "יוני": 6, "יולי": 7, "אוגוסט": 8,
           "ספטמבר": 9, "אוקטובר": 10, "נובמבר": 11, "דצמבר": 12,
           "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
_EN = r"(?P<m>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_CLOCK = r"(?P<h>\d{1,2}):(?P<mi>\d{2})(?::\d{2})?(?:\s*(?P<ap>[ap])\.?m\b\.?)?"
_WHENS = [
    # "10 בדצמבר 2026 0:31"
    re.compile(r"(?P<d>\d{1,2})\s+ב?(?P<m>ינואר|פברואר|מרץ|מרס|אפריל|מאי|יוני|יולי|אוגוסט|ספטמבר|אוקטובר|נובמבר|דצמבר)\s+(?P<y>20\d\d),?\s+" + _CLOCK),
    # "10 December 2026 0:31", "10 Dec 2026, 12:31 AM"
    re.compile(r"(?P<d>\d{1,2})\s+" + _EN + r",?\s+(?P<y>20\d\d),?\s+(?:at\s+)?" + _CLOCK, re.I),
    # "Dec 10, 2026 12:31 AM"
    re.compile(_EN + r"\s+(?P<d>\d{1,2}),?\s+(?P<y>20\d\d),?\s+(?:at\s+)?" + _CLOCK, re.I),
]
# A step before the parcel is with any carrier, and a hand-over between carriers: neither is the end of the journey.
NOT_SHIPPED_YET = re.compile(r"נארז|אריזה|תווית|הוכנ(?:ה)? למשלוח|ממתינ(?:ה)? לאיסוף (?:על ידי|ע\"י|ע״י)|המוכר|"
                             r"\bpack(?:ed|aged|ing)\b|\blabel|\bseller\b|awaiting (?:carrier )?pick-?up by", re.I)
_CARRIER_EN = r"(?:carrier|courier|airline|(?:delivery|shipping|logistics|courier) (?:company|partner|provider|service))"
_CARRIER_HE = r"(?:חברת (?:ה)?(?:שליחויות|שילוח|משלוחים|הפצה|תעופה)|(?:ה)?מוביל|(?:ה)?שליח)"
HANDED_ON = re.compile(r"(?:picked up|collected|received|accepted)\s+by\s+(?:the\s+|a\s+)?(?:carrier|courier|airline|logistics|shipping|delivery|local)|"
                       + _CARRIER_EN + r"\s+(?:has\s+|have\s+)?(?:picked up|collected|received|accepted)|"
                       r"נאספ(?:ה)? על ידי|התקבל(?:ה)? (?:על ידי|אצל)|נמסר(?:ה)? ל(?:חברת|שליח|מוביל|דואר)|"
                       + _CARRIER_HE + r" (?:אספ(?:ה)?|קיבל(?:ה)?) את", re.I)


def _update_status(line: str) -> str:
    """How far along one line of a list of tracking updates is. A line nobody knows is still "on the way"."""
    if NOT_RELEASED.search(line):
        return S.CUSTOMS
    if RELEASED.search(line) or HANDED_ON.search(line):
        return S.IN_TRANSIT
    if NOT_SHIPPED_YET.search(line):
        return S.INFO_RECEIVED
    for status, rx in RULES:
        if status != S.PENDING and rx.search(line):
            return status
    return S.IN_TRANSIT


def updates_in(text: str | None, zone: tzinfo | None = None) -> list[dict]:
    """The tracking updates an email lists, as it lists them (newest first): time, text, location, status.

    The times in such an email carry no time zone: they are the reader's own clock, so `zone` is the
    reader's time zone (settings.reader_zone). Empty when the email holds no such list.
    """
    # Link targets are kept in an email's text (gmail._body_text); they are no part of what happened.
    text = re.sub(r"https?://\S+", " ", _MARKS.sub(" ", text or ""))
    start = UPDATES_START.search(text)
    if not start:
        return []
    block = text[start.end():start.end() + 2500]
    end = UPDATES_END.search(block)
    if end:
        block = block[:end.start()]
    whens = sorted((m for rx in _WHENS for m in rx.finditer(block)), key=lambda m: m.start())
    out, at = [], 0
    for m in whens:
        if m.start() < at:
            continue                                   # the same date, found by two patterns
        what = " ".join(NEWEST_LABEL.sub(" ", block[at:m.start()]).split()).strip(" -–—:,.|")
        at = m.end()
        place = re.search(r"(?:^|\s)([A-Z]{3})$", what)   # an airport's three letters after the words: "... TLV"
        if place:
            what = what[:place.start()].strip(" -–—:,.|")
        if not what or len(what) > 200:
            break                                      # not a list any more
        hour = int(m["h"]) % 12 + (12 if (m["ap"] or "").lower() == "p" else 0) if m["ap"] else int(m["h"])
        try:
            when = datetime(int(m["y"]), _MONTHS[m["m"].lower()[:3] if m["m"].isascii() else m["m"]], int(m["d"]),
                            hour, int(m["mi"]), tzinfo=zone or timezone.utc)
        except ValueError:
            break
        out.append({"time": when.astimezone(timezone.utc).isoformat(), "text": what,
                    "location": place.group(1) if place else None, "status": _update_status(what)})
    return out


def find_order_refs(text: str) -> list[str]:
    """The order numbers in a text that are long enough to be nobody else's. (orders.refs also gives the short ones.)"""
    return orders.strong_refs(text)


def _add_event(pkg: dict, when: str | None, status: str | None, subject: str, store: str | None, limit: int = 160) -> bool:
    desc = f"✉ {subject.strip()[:limit]}" if subject else "✉ Email update"
    with db.tx() as c:
        cur = c.execute(
            "INSERT OR IGNORE INTO events(package_id, time, description, location, status, carrier) VALUES(?,?,?,?,?,?)",
            (pkg["id"], when, desc, None, status, f"Email · {store}" if store else "Email"))
        if cur.rowcount > 0:
            return True
        # The step is there already. When an earlier version read the same email differently ("customs"
        # for an email that says the parcel has passed customs), the step takes what is understood now.
        c.execute("UPDATE events SET status = ? WHERE package_id = ? AND time IS ? AND description = ? "
                  "AND carrier LIKE 'Email%' AND COALESCE(status, '') != COALESCE(?, '')",
                  (status, pkg["id"], when, desc, status))
        return False


def _add_updates(pkg: dict, updates: list[dict], subject: str, store: str | None) -> int:
    """Each line of an email's list of tracking updates becomes a step, at its own time. Returns steps added.

    The step that used to be made from the same email's subject ("the status was updated") goes. A line
    the carrier's own tracking already told, at the same minute, is not told twice.
    """
    with db.tx() as c:
        c.execute("DELETE FROM events WHERE package_id = ? AND description = ? AND carrier LIKE 'Email%'",
                  (pkg["id"], f"✉ {subject.strip()[:160]}"))
    told = []
    for e in db.query("SELECT time FROM events WHERE package_id = ? AND time IS NOT NULL "
                      "AND description NOT LIKE '✉%' AND description NOT LIKE '💬%'", (pkg["id"],)):
        try:
            told.append(datetime.fromisoformat(e["time"]))
        except ValueError:
            pass
    added = 0
    for u in reversed(updates):        # oldest first, so that of two updates in one minute the newer is the later step
        when = datetime.fromisoformat(u["time"])
        if any(t.tzinfo and abs(t - when) <= timedelta(seconds=90) for t in told):
            continue
        with db.tx() as c:
            cur = c.execute(
                "INSERT OR IGNORE INTO events(package_id, time, description, location, status, carrier) VALUES(?,?,?,?,?,?)",
                (pkg["id"], u["time"], f"✉ {u['text'][:160]}", u.get("location"), u.get("status"),
                 f"Email · {store}" if store else "Email"))
            added += cur.rowcount > 0
    return added


# How far into an email the request to pay is looked for. Further down, shops write about customs in general.
HEAD = 900


def asked_to_pay(pid: int) -> bool:
    """Is a request to pay open on this package?"""
    pkg = db.one("SELECT carrier, delivered_at, dest_country FROM packages WHERE id = ?", (pid,))
    if not pkg:
        return False
    home = settings.homes(pkg["dest_country"])
    steps = db.query("SELECT time, description, status, carrier FROM events WHERE package_id = ? "
                     "ORDER BY COALESCE(time, '') DESC, id DESC", (pid,))
    for e in steps:
        e["kind"] = phases.kind_of(e["description"], e["status"], home)
    pay = payments.summary(steps, carrier=pkg["carrier"], delivered_at=pkg["delivered_at"], country=home)
    return bool(pay and pay["state"] == "due")


def recompute(pkg_id: int) -> None:
    """Make the package's status and latest event follow its newest event from any source."""
    pkg = db.one("SELECT * FROM packages WHERE id = ?", (pkg_id,))
    if not pkg:
        return
    ev = db.one("SELECT time, description, location, status FROM events WHERE package_id = ? AND time IS NOT NULL "
                "ORDER BY time DESC, id DESC LIMIT 1", (pkg_id,))
    if not ev:
        return
    status = pkg["status"]
    if ev["status"] and ev["status"] != S.PENDING:
        status = ev["status"]
    if pkg["status"] == S.DELIVERED:
        status = S.DELIVERED  # never go back from delivered
    delivered_at = pkg["delivered_at"] or (ev["time"] if status == S.DELIVERED else None)
    changed = status != pkg["status"] or ev["time"] != pkg["last_event_time"]
    with db.tx() as c:
        c.execute("""UPDATE packages SET status=?, last_event=?, last_location=?, last_event_time=?, delivered_at=?,
                     unseen_change=CASE WHEN ? THEN 1 ELSE unseen_change END, updated_at=? WHERE id=?""",
                  (status, ev["description"], ev["location"], ev["time"], delivered_at,
                   1 if changed else 0, db.now_iso(), pkg_id))


def handle_email(*, subject: str, text: str, when: str | None, store: str | None,
                 package_ids: list[int], country: str | None = None) -> int:
    """Attach this email as a journey step to the packages it belongs to. Returns steps added.

    `country` is the reader's own country when the email comes from an address inside it (gmail.shop_country).
    An order whose shop confirms it from there is a delivery inside the country: no customs on its way.
    """
    status = classify(subject, text)
    found = orders.refs(f"{subject}\n{text}")       # the order numbers it gives, the long ones first
    refs = [r for r in found if orders.is_strong(r)]
    # Money and scams (payments.py). An email that asks for tax or a fee is a step even when it says
    # nothing else, and the step holds the sentence that asks. An email that says it was paid is a
    # step only on a package that was asked to pay. An email whose link imitates an official site is
    # kept and shown as a scam, and does not move the package's status.
    head = f"{subject}\n{(text or '')[:HEAD]}"
    scam = payments.is_imitation(head, settings.homes())
    asks = payments.is_request(head, exact=True)
    paid = not asks and payments.is_paid_notice(head)
    said = payments.told(subject, (text or "")[:HEAD]) if (asks or scam or paid) else subject
    if scam:
        status = None
    # A list of tracking updates, each with its own time (Temu): they are the steps, not the email itself.
    updates = [] if (scam or asks) else updates_in(text, settings.reader_zone())

    # Packages this email talks about: the ones it gave us + any whose number/order it mentions.
    ids = set(package_ids)
    upper = f"{subject}\n{text}".upper()
    for p in db.query("SELECT id, tracking_number, order_ref, store, handle_only FROM packages"):
        if (not p["handle_only"] and mentions(upper, p["tracking_number"])) or orders.belongs(p["order_ref"], p["store"], found, store):
            ids.add(p["id"])

    added = 0
    for pid in ids:
        pkg = db.one("SELECT * FROM packages WHERE id = ?", (pid,))
        if not pkg:
            continue
        # The package learns its order's number. A short one ("#1001") only from its own shop: it is every shop's.
        if found and not pkg["order_ref"] and (refs or orders.same_shop(pkg["store"], store)):
            with db.tx() as c:
                c.execute("UPDATE packages SET order_ref = ? WHERE id = ?", (found[0], pid))
            pkg["order_ref"] = found[0]
            added += _attach_waiting(pkg)
        # An order that a message started may have no shop's name ("from 050-1234567"). The shop's email brings it.
        if pkg["handle_only"] and not pkg["store"] and store:
            with db.tx() as c:
                c.execute("UPDATE packages SET store = ? WHERE id = ?", (store, pid))
        if country and status == S.PENDING and pkg["handle_only"] and not pkg["origin_country"] and orders.is_confirmation(subject, text):
            with db.tx() as c:      # the shop that confirms the order is inside the reader's country (tracker.set_local)
                c.execute("UPDATE packages SET origin_country = ?, dest_country = COALESCE(dest_country, ?) "
                          "WHERE id = ? AND origin_country IS NULL", (country, country, pid))
        money = asks or scam or (paid and asked_to_pay(pid))
        if updates and not money:
            added += _add_updates(pkg, updates, subject, store)
        elif (status or money) and _add_event(pkg, when, status, said if money else subject, store, limit=300 if money else 160):
            added += 1
        recompute(pid)

    # An order email with no package yet (e.g. the confirmation): keep it for later.
    if not ids and (status or updates) and refs and not asks and not scam:
        waiting = db.kv_get("email_orders_waiting", {})
        for ref in refs[:1]:
            items = waiting.setdefault(ref, [])
            if not any(i["subject"] == subject and i["when"] == when for i in items):
                items.append({"when": when, "status": status, "subject": subject, "store": store,
                              **({"updates": updates} if updates else {})})
        # keep it small: only the 200 most recent order refs
        if len(waiting) > 200:
            for k in sorted(waiting, key=lambda k: max((i["when"] or "") for i in waiting[k]))[:-200]:
                waiting.pop(k)
        db.kv_set("email_orders_waiting", waiting)
    return added


def _attach_waiting(pkg: dict) -> int:
    waiting = db.kv_get("email_orders_waiting", {})
    items = waiting.pop(pkg["order_ref"], [])
    n = 0
    for i in items:
        if i.get("updates"):
            n += _add_updates(pkg, i["updates"], i["subject"], i.get("store"))
        elif _add_event(pkg, i["when"], i["status"], i["subject"], i.get("store")):
            n += 1
    if items:
        db.kv_set("email_orders_waiting", waiting)
    return n
