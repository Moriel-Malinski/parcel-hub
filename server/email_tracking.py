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
import hashlib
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
        r"picked up by you|collected)\b|נמסר(?:ה)?\s+(?:בהצלחה|לך)|"
        # "החבילה נמסרה", and as shops write it to a buyer: "החבילה שלך נמסרה", "הזמנת Lamp שלך נמסרה".
        # Not "נמסרת" (is being handed over).
        r"(?:(?:החבילה|ההזמנה)(?: של(?:ך|כם))? נמסרה|הזמנת\s+(?:ה[-\s]?)?\S+\s+שלך\s+נמסרה)(?![א-ת])|"
        r"נאספה בהצלחה|נמסר ליעדו|"
        # As a courier's own system writes it: "השליח דיווח על ביצוע המסירה" (the courier reported the delivery
        # as done), "השליחות בוצעה". Not "עם ביצוע השליחות" (once it is done), and not "לא בוצעה".
        r"(?<!לא )דיווח(?:ה)? (?:על )?ביצוע (?:ה)?(?:שליחות|מסירה)|(?<!ניסיון )(?:שליחות|מסירה) בוצעה", re.I)),
    (S.READY_FOR_PICKUP, re.compile(
        r"\b(?:ready for (?:pick ?up|collection)|available for pick ?up|waiting for you at|arrived at (?:the )?(?:pick ?up|parcel) (?:point|locker|shop))\b|"
        r"ממתינה? לאיסוף|מוכנה? לאיסוף|הגיעה? לנקודת (?:ה)?איסוף|הגיעה? ללוקר|ממתינה? לך ב(?:לוקר|נקודת)|"
        r"נמסר(?:ה)? ל(?:לוקר|נקודת|סניף|תא\b)", re.I)),
    (S.OUT_FOR_DELIVERY, re.compile(
        r"\b(?:out for delivery|on (?:its|the) way to you today|with (?:the|our) courier|arriving today)\b|"
        # Past and present: "יצאה למסירה" (went out), "יוצאת למסירה" (is going out).
        r"יצא(?:ה)? למסירה|יצא(?:ה)? לחלוקה|יוצא(?:ת)? ל(?:מסירה|חלוקה)|השליח בדרך|בדרך אליך היום|תגיע היום", re.I)),
    (S.EXCEPTION, re.compile(
        r"\b(?:delivery (?:attempt )?failed|failed delivery|unable to deliver|could not be delivered|returned to sender|delivery exception)\b|"
        r"לא נמסר(?:ה)?|ניסיון מסירה|מסירה נכשלה|הוחזר(?:ה)? לשולח|(?:שליחות|מסירה) לא בוצעה", re.I)),
    (S.CUSTOMS, NOT_RELEASED),
    (S.IN_TRANSIT, RELEASED),
    (S.CUSTOMS, re.compile(r"\b(?:customs|import duty|clearance)\b|מכס|שחרור מהמכס", re.I)),
    (S.IN_TRANSIT, re.compile(
        r"\b(?:arrived in (?:your country|israel)|has arrived in|in transit|on (?:its|the) way|has shipped|was shipped|"
        r"has been shipped|shipped|dispatched|collected by (?:the |a |our )?(?:courier|carrier|(?:delivery|shipping|courier) company))\b|"
        r"הגיע(?:ה)? (?:לישראל|לארץ)|נשלח(?:ה)?|בדרך אליך|בדרכ[וה] אליך|יצא(?:ה)? מהמחסן|במשלוח|נקלט(?:ה)? (?:אצלנו|במרכז|במחסן)|"
        r"יצא(?:ה)? למשלוח|יוצא(?:ת)? למשלוח|"
        r"נמסר(?:ה)? ל(?:ידי )?(?:חברת|(?:ה)?שליח|(?:ה)?מוביל|(?:ה)?דואר|הפצה|משלוח)", re.I)),
    (S.PENDING, orders.CONFIRMED),      # the shop got the order: orders.py has the wording, language by language
]

# In Hebrew one word says both "shipped" and "sent". A confirmation, a receipt or an order's details that were sent
# by email are not a parcel on its way: "אישור הזמנה נשלח למייל שלך", "פרטי ההזמנה נשלחו אליך במייל".
_A_PAPER = re.compile(r"(?:אישור|קבלה|חשבונית|פרטי|פירוט|מידע|קוד|סיכום|הודעה|מייל|אימייל)[^.!?\n]{0,25}$")
_BY_MAIL = re.compile(r"^[הו]?\s(?:(?:אליך|אלייך|לך|אליכם|לכם)\s)?(?:ב|ל|אל\s)(?:ה)?(?:מייל|אימייל|דוא\"?ל|דואר האלקטרוני|sms|מסרון|כתובת)", re.I)
# "נמסרה" is "was delivered", and with a carrier after it "was handed to": "ההזמנה נמסרה לחברת השליחויות" is a parcel
# that has just set out. The same in English: "collected" by the buyer, or "collected by the courier".
_TO_A_CARRIER = re.compile(r"^\s+(?:ל(?:ידי\s+)?(?:חברת|(?:ה)?שליח|(?:ה)?מוביל|(?:ה)?דואר|הפצה|משלוח)|"
                           r"by\s+(?:the\s+|a\s+|our\s+)?(?:courier|carrier|(?:delivery|shipping|courier)\s+company))", re.I)
# And a parcel that was left at a pickup place waits there: "החבילה שלך נמסרה ללוקר", "נמסרה לנקודת האיסוף".
_TO_A_PICKUP = re.compile(r"^\s+ל(?:לוקר|נקודת|סניף|תא\b)")
# And "במשלוח" says that a parcel is on its way ("ההזמנה שלך במשלוח"), but it also names a way of getting an order:
# "במשלוח או באיסוף עצמי", "מועד האספקה במשלוח עד הבית". A way of getting it is not news of the parcel.
_A_WAY = re.compile(r"^\s*(?:לבית|עד הבית)?\s*(?:או|/)\s*(?:ב|ל)?(?:איסוף|אסיפה)")
_OF_SUPPLY = re.compile(r"אספק[הת][^.!?\n]{0,30}$")


# "We'll tell you when it has shipped" is a promise, not news: after a confirmation it changes nothing. So is the
# Hebrew future: "הודעה תישלח אליך כשההזמנה תצא", "עדכון יישלח בקרוב" (will be sent), "נעדכן", "נודיע".
_PROMISED = re.compile(r"(?:\b(?:when|once|as soon as|after|until|will|we['’]ll)\b|כש|ברגע ש|כאשר|לאחר ש|אחרי ש|נעדכן|נודיע|תעודכנ?ו?|"
                       r"יי?שלחו?|תי?שלחו?)[^.!?\n]{0,50}$", re.I)


def _says(rx: re.Pattern, text: str) -> re.Match | None:
    """Where a rule's wording stands in a text, leaving out "sent" when what was sent is a paper, by email,
    "by delivery" when it names the way an order will be handed over, "delivered" when it was to a carrier or
    to a pickup place, and "is going out" when it is promised for later."""
    for found in rx.finditer(text):
        word, before, after = found.group(0), text[:found.start()], text[found.end():found.end() + 40]
        if word.lower().endswith(("נמסר", "נמסרה", "collected")) and (_TO_A_CARRIER.search(after) or _TO_A_PICKUP.search(after)):
            continue
        if word.startswith("נשלח") and (_A_PAPER.search(before) or _BY_MAIL.search(after)):
            continue
        if word == "במשלוח" and (_A_WAY.search(after) or _OF_SUPPLY.search(before)):
            continue
        if word.startswith("יוצא") and _PROMISED.search(before[-60:]):
            continue        # "נעדכן אותך כשהחבילה יוצאת למסירה": the present tense after "when" is a promise
        return found
    return None


# Marketing mail mentions "free shipping" etc.; skip anything that looks like an ad.
AD_RE = re.compile(r"^\s*(?:פרסומת|advertisement|\[ad\])|\b(?:sale|% off|coupon|deal of the day)\b|קופון|מבצע", re.I)

# Direction marks and the like take no room and nobody sees them, but they stand between the words of a Hebrew
# text that holds a number or a Latin name, and a rule that looks for two words in a row would miss them.
_UNSEEN = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")


def classify(subject: str, body: str) -> str | None:
    """Which step does this email announce? None if it isn't a shipping update."""
    subject, body = _UNSEEN.sub("", subject or ""), _UNSEEN.sub("", body or "")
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


# ---------- an email that also came as a notification of the phone's email app ----------
# The phone helper can pass on the notifications of every app, the email app's among them. Such a notification
# says what the email says: its subject, then how it begins. It is taken like any message, because it comes at
# once and the mailbox is read later. But when the email itself is read from the mailbox, the step that the
# notification made is a second copy of it, read from less of it and with less care. So where the email stands
# as a step of a package, its notification's step goes (drop_copies), and a notification that comes later makes
# none there (stands). An email that the reader sent to himself (a daily digest of his mail) is never a step:
# its notification's step goes wherever it is, and a later one makes none (remember_own, own_read).
# All of it is judged package by package, by the email's own step: two shops write "Your order has shipped".
COPY_LABELS = ("Message", "Gmail")      # how inbox.py labels the notification of an app that is no messenger
OWN_KEY = "own_emails_read"             # the subjects of the reader's own emails: their length and a hash, not their words
KEEP_OWN = 400
SUBJECT = 160                           # as much of a subject as an email's step keeps (_add_event)


def _plain(text: str | None) -> str:
    """A text as it is compared: without the marks nobody sees, with single spaces, in small letters."""
    return " ".join(_UNSEEN.sub("", text or "").split()).casefold()


def _subject(subject: str | None) -> str:
    """A subject as it is compared. Empty when it is too short to tell one email from another ("Re:")."""
    said = _plain((subject or "").strip()[:SUBJECT])
    return said if len(said) >= 8 else ""


def _mark(words: str) -> str:
    return hashlib.sha1(words.encode("utf-8")).hexdigest()[:16]


def remember_own(subject: str | None) -> None:
    """Notes that an email with this subject, which the reader sent to himself, was read from the mailbox."""
    said = _subject(subject)
    if said:
        entry = [len(said), _mark(said)]
        read = [e for e in db.kv_get(OWN_KEY, []) if e != entry]
        db.kv_set(OWN_KEY, (read + [entry])[-KEEP_OWN:])


def own_read(text: str | None) -> bool:
    """Does this notification begin with the subject of an email that the reader sent to himself?"""
    said = _plain(text)
    read = db.kv_get(OWN_KEY, [])
    known = {mark for _, mark in read}
    return any(len(said) >= length and _mark(said[:length]) in known for length in {length for length, _ in read})


def _email_steps(pid: int | None = None) -> list[dict]:
    """The steps that emails made, with their subjects as they are compared."""
    rows = db.query("SELECT package_id, time, description FROM events WHERE description LIKE '✉ %' AND carrier LIKE 'Email%'"
                    + (" AND package_id = ?" if pid is not None else ""), (pid,) if pid is not None else ())
    return [{"package_id": r["package_id"], "time": r["time"], "subject": _subject(r["description"][2:])} for r in rows]


def where_it_stands(subject: str | None, when: str | None = None) -> set[int]:
    """The packages on which an email with this subject is a step. With `when`, the time the email was sent:
    the packages on which this very email is a step. Two orders of one shop get emails with the same subject."""
    said = _subject(subject)
    return {e["package_id"] for e in _email_steps() if e["subject"] == said and (when is None or e["time"] == when)} if said else set()


def stands(pid: int, text: str | None) -> bool:
    """Is the email that this notification tells of a step of this package already?"""
    said = _plain(text)
    return any(e["subject"] and said.startswith(e["subject"]) for e in _email_steps(pid))


def _restate(pid: int) -> None:
    """After a step was taken away or is read differently: the package says what its steps say now.

    recompute() alone never goes back to "ordered", so that a late confirmation does not undo real news. Here
    the news itself is gone. Only for a package that nobody tracks by a number: its steps are all there is.
    """
    from . import tracker
    pkg = db.one("SELECT * FROM packages WHERE id = ?", (pid,))
    if pkg and tracker.told_by_messages(pkg) and pkg["status"] not in (S.PENDING, S.DELIVERED):
        told = db.one("SELECT status FROM events WHERE package_id = ? AND time IS NOT NULL AND status IS NOT NULL "
                      "AND status != ? ORDER BY time DESC, id DESC LIMIT 1", (pid, S.PENDING))
        with db.tx() as c:
            c.execute("UPDATE packages SET status = ? WHERE id = ?", (told["status"] if told else S.PENDING, pid))
    recompute(pid)


def drop_copies(subject: str | None, own: bool = False) -> int:
    """Takes away the steps that a notification of this email made: on the packages where the email itself is a
    step, or everywhere when it is the reader's own email, which is a step nowhere. Returns how many."""
    said = _subject(subject)
    if not said:
        return 0
    where = None if own else where_it_stands(subject)
    gone: dict[int, int] = {}
    for e in db.query("SELECT id, package_id, description, carrier FROM events WHERE description LIKE '💬 %'"):
        if where is not None and e["package_id"] not in where:
            continue
        if (e["carrier"] or "").split(" · ")[0] in COPY_LABELS and _plain(e["description"][2:]).startswith(said):
            with db.tx() as c:
                c.execute("DELETE FROM events WHERE id = ?", (e["id"],))
            gone[e["package_id"]] = gone.get(e["package_id"], 0) + 1
    for pid in gone:
        _restate(pid)
    return sum(gone.values())


REREAD_DAYS = 30        # as far back as the mailbox is read again


def person_talking(label: str | None, text: str | None) -> bool:
    """Was the message of this step a person talking (talk.py)? Judged from how inbox.py labelled it: a company's
    SMS and the email app's notification are taken at their word, a chat and a plain phone number are anybody."""
    from . import inbox, talk
    kind, _, sender = (label or "").partition(" · ")
    if kind == "Gmail" or (kind == "SMS" and inbox.COMPANY_SENDER_RE.match(sender.strip())):
        return False
    return talk.talks(text)


def reread_messages() -> int:
    """After an update that reads words differently: the steps that messages made are read again, as far as
    that is safe. A message's words are kept, so this needs no mailbox. Three corrections are made:
    - a step that was taken for "on the way" by words that are still in it, and that the rules now read as the
      shop's confirmation of the order ("an update will be sent to you");
    - a step of the last days that said nothing, and that the rules now read as news ("is going out for
      delivery"). Not one whose link imitates an official site: that one moves no status (inbox.handle);
    - a step of the last days in which a person was talking, in a chat or from a plain phone number, and that
      was believed: it stays in the journey and says nothing any more. A package that it marked as delivered
      stays delivered: that is never taken back here.
    Returns how many packages changed."""
    way = [rx for status, rx in RULES if status == S.IN_TRANSIT][-1]
    since = (datetime.now(timezone.utc) - timedelta(days=REREAD_DAYS)).isoformat()
    changed: set[int] = set()
    news: set[int] = set()          # the steps that said nothing and are news now
    for e in db.query("SELECT e.id, e.package_id, e.description, e.carrier FROM events e WHERE e.description LIKE '💬 %' "
                      "AND e.status IS NOT NULL AND e.time >= ?", (since,)):
        if person_talking(e["carrier"], _UNSEEN.sub("", e["description"][2:])):
            with db.tx() as c:
                c.execute("UPDATE events SET status = NULL WHERE id = ?", (e["id"],))
            changed.add(e["package_id"])
    for e in db.query("SELECT e.id, e.package_id, e.description, e.status, e.carrier, p.dest_country FROM events e "
                      "JOIN packages p ON p.id = e.package_id WHERE e.description LIKE '💬 %' "
                      "AND (e.status = ? OR (e.status IS NULL AND e.time >= ?))", (S.IN_TRANSIT, since)):
        text = _UNSEEN.sub("", e["description"][2:])
        if person_talking(e["carrier"], text):
            continue                # shown, not believed
        reads = classify("", text)
        if e["status"] == S.IN_TRANSIT:
            if not (way.search(text) and reads == S.PENDING):
                continue
        elif reads in (None, S.PENDING) or payments.is_imitation(text, settings.homes(e["dest_country"])):
            continue
        else:
            news.add(e["id"])
        with db.tx() as c:
            c.execute("UPDATE events SET status = ? WHERE id = ?", (reads, e["id"]))
        changed.add(e["package_id"])
    for pid in changed:
        # A step that is news now, with no news after it, is what the package says: had it been understood when
        # it came, the package would have followed it. Steps that say nothing may have come since.
        told = db.one("SELECT id, time, status FROM events WHERE package_id = ? AND time IS NOT NULL AND status IS NOT NULL "
                      "AND status NOT IN (?, ?) ORDER BY time DESC, id DESC LIMIT 1", (pid, *S.NOTHING_KNOWN))
        if told and told["id"] in news:
            with db.tx() as c:
                c.execute("UPDATE packages SET status = ?, delivered_at = COALESCE(delivered_at, ?) WHERE id = ? AND status != ?",
                          (told["status"], told["time"] if told["status"] == S.DELIVERED else None, pid, S.DELIVERED))
        _restate(pid)
    return len(changed)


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
        if status != S.PENDING and _says(rx, line):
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
    status, since = pkg["status"], ev["time"]
    if ev["status"] and ev["status"] != S.PENDING:
        status = ev["status"]
    elif status in S.NOTHING_KNOWN:
        # The newest step says nothing, and the package says nothing either: a tracking site was asked and has no
        # information about this number. That does not undo what an email or a message told before.
        told = db.one("SELECT time, status FROM events WHERE package_id = ? AND time IS NOT NULL AND status IS NOT NULL "
                      "AND status NOT IN (?, ?) ORDER BY time DESC, id DESC LIMIT 1", (pkg_id, *S.NOTHING_KNOWN))
        if told:
            status, since = told["status"], told["time"]
    if pkg["status"] == S.DELIVERED:
        status = S.DELIVERED  # never go back from delivered
    delivered_at = pkg["delivered_at"] or (since if status == S.DELIVERED else None)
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
