"""Which part of the journey a step belongs to, for the icon next to it in the timeline.

A status (server/statuses.py) says how far a package has come. A phase says what kind of
place or hand-over a single step was: a warehouse, a plane, customs, the courier's van, home.
A kind is a little more exact (arrived at a sorting centre, left the origin country) and
gives the step a name the app can show in the reader's language.
Both are worked out from the step's status and its wording, each time it is shown;
nothing is stored.
"""
import re
from functools import lru_cache

from . import payments
from . import statuses as S

LABEL = "label"                # label created, order registered
PICKUP = "pickup"              # the carrier took the parcel from the seller
WAREHOUSE = "warehouse"        # sorting centre, depot, hub
PLANE = "plane"                # flight, airport, leaving or entering a country
SHIP = "ship"                  # sea freight
CUSTOMS = "customs"
TRUCK = "truck"                # on the road, out for delivery
PICKUP_POINT = "pickup_point"  # waiting at a locker, shop or post office
HOME = "home"                  # delivered
PROBLEM = "problem"            # failed attempt, returned
PAYMENT = "payment"            # tax or a fee is asked for before the parcel is handed over (see payments.py)
MESSAGE = "message"            # a text message from the phone that says nothing more specific
EMAIL = "email"                # an email that says nothing more specific
OTHER = "other"

ALL = [LABEL, PICKUP, WAREHOUSE, PLANE, SHIP, CUSTOMS, TRUCK, PICKUP_POINT, HOME, PROBLEM, PAYMENT, MESSAGE, EMAIL, OTHER]

# Kinds that say more than their phase does. Every other kind has the same name as its phase.
WAREHOUSE_IN = "warehouse_in"          # arrived at a sorting centre
WAREHOUSE_OUT = "warehouse_out"        # left a sorting centre
PLANE_OUT = "plane_out"                # left the origin country
PLANE_IN = "plane_in"                  # arrived in the destination country
CUSTOMS_DONE = "customs_done"          # released from customs
OUT_FOR_DELIVERY = "out_for_delivery"  # with the courier
TRANSIT = "transit"                    # somewhere on the way
PAID = "paid"                          # what was asked for has been paid
SCAM = "scam"                          # a message whose link imitates an official site

PHASE_OF_KIND = {WAREHOUSE_IN: WAREHOUSE, WAREHOUSE_OUT: WAREHOUSE, PLANE_OUT: PLANE, PLANE_IN: PLANE,
                 CUSTOMS_DONE: CUSTOMS, OUT_FOR_DELIVERY: TRUCK, TRANSIT: TRUCK, PAID: PAYMENT, SCAM: PROBLEM}
KINDS = [k for k in ALL if k != TRUCK] + list(PHASE_OF_KIND)

# A step's own status settles the phase when it is one of these.
BY_STATUS = {
    S.DELIVERED: HOME,
    S.EXCEPTION: PROBLEM,
    S.READY_FOR_PICKUP: PICKUP_POINT,
    S.OUT_FOR_DELIVERY: OUT_FOR_DELIVERY,
    S.CUSTOMS: CUSTOMS,
    S.INFO_RECEIVED: LABEL,
}


def _rx(*parts: str) -> re.Pattern:
    return re.compile("|".join(parts), re.I)


# Looked at in this order; the first that fits wins. English and Hebrew.
BY_WORDING: list[tuple[str, re.Pattern]] = [
    # Out of customs and into the courier's hands: the hand-over is the news, not the customs.
    (PICKUP, _rx(r"מ(?:ה)?מכס (?:אל |ל)(?:חברת|ה?שליח|ה?מוביל)", r"from customs to (?:the |a )?(?:local )?(?:carrier|courier|delivery|shipping)")),
    (CUSTOMS, _rx(r"customs", r"clearance", r"\bduty\b", r"\bduties\b", r"מכס", r"עמיל")),
    (PROBLEM, _rx(r"\bfail", r"unsuccessful", r"undeliver",
                  r"return(?:ed|ing)? to (?:the )?(?:sender|seller|shipper|origin|country)",
                  r"\brefus", r"\bdamag", r"\blost\b", r"wrong address", r"incorrect address",
                  r"נכשל", r"הוחזר", r"מוחזר", r"סירוב", r"סורב", r"לא אותר", r"כתובת שגויה")),
    # "Delivered to the carrier" and "נמסר לשליח" are hand-overs on the way, not the end of the journey.
    (HOME, _rx(r"\bdelivered\b(?! to (?:the |a |an )?(?:carrier|courier|local|air|sort|facility|hub|depot|post|agent|partner|customs|pick))",
               r"signed (?:for )?by", r"received by (?:the )?(?:recipient|customer|addressee)",
               r"נמסר(?:ה)? (?:לנמען|ללקוח|למזמין|ליעד|בהצלחה)", r"נמסר(?:ה)?[.!]?$", r"מסירה בוצעה")),
    (PLANE, _rx(r"\bflight", r"airline", r"air ?port", r"aircraft", r"\bair (?:cargo|freight|carrier|transport)",
                r"country of origin", r"origin country", r"destination country", r"country of destination",
                r"(?:departed|departure|left|leaving|leaves) (?:from )?(?:the )?(?:origin|country)",
                r"(?:arrived|arrival|arrives) (?:at|in) (?:the )?destination(?! (?:sort|facility|hub|depot|post|station))",
                r"international (?:departure|arrival|dispatch)", r"\b(?:export|import) scan",
                r"טיסה", r"המריא", r"\bנחת(?:ה)?\b", r"נמל (?:ה)?תעופה", r"שדה (?:ה)?תעופה", r"נתב\"?ג", r"אווירי",
                r"הגיע(?:ה)? לישראל", r"הגיע(?:ה)? לארץ", r"(?:מדינת|ארץ) (?:ה)?(?:מוצא|יעד)")),
    (SHIP, _rx(r"\bvessel", r"by sea", r"sea ?freight", r"sea ?port", r"\bport of\b", r"container ship",
               r"אוני?יה", r"נמל (?:הים|אשדוד|חיפה)")),
    (PICKUP_POINT, _rx(r"pick-?up point", r"pick-?up location", r"collection point", r"\blocker", r"parcel ?shop",
                       r"ready for (?:pick-?up|collection)", r"await(?:ing|s) (?:pick-?up|collection)",
                       r"available for (?:pick-?up|collection)", r"at (?:the )?post office",
                       r"ממתינ(?:ה|ים)? לאיסוף", r"ממתין לאיסוף", r"נקודת (?:ה)?(?:איסוף|מסירה|חלוקה)", r"לוקר", r"מוכנ(?:ה)? לאיסוף")),
    (OUT_FOR_DELIVERY, _rx(r"out for delivery", r"with (?:the )?(?:delivery )?(?:courier|driver)", r"on (?:the )?(?:delivery )?vehicle",
                r"loaded (?:on|onto)", r"יצא(?:ה)? לחלוקה", r"בדרך אלי", r"\b[הלב]?שליח\b")),
    (WAREHOUSE, _rx(r"warehouse", r"sorting", r"sort (?:cent|facility)", r"\bsorted\b", r"facility", r"\bhub\b", r"depot",
                    r"(?:distribution|logistics?|processing|fulfil+ment|operations?|transit|delivery|mail|parcel) cent(?:er|re)",
                    r"office of exchange", r"exchange office", r"linehaul", r"line-haul", r"\bterminal\b", r"\bstation\b",
                    r"\binbound\b", r"\boutbound\b", r"consolidat",
                    r"מרכז (?:ה)?(?:מיון|הפצה|לוגיסטי|חלוקה)", r"מיון", r"מחסן", r"מרלו\"?ג", r"יחידת (?:ה)?דואר", r"מתקן")),
    (PICKUP, _rx(r"picked up", r"pick-?up by", r"\bcollected\b", r"\baccepted\b", r"acceptance", r"\bposted\b", r"posting",
                 r"received by (?:the )?(?:carrier|courier|logistics|post|shipping)",
                 r"(?:handed|delivered) (?:over )?to (?:the |a )?(?:local )?(?:carrier|courier|post|shipping)",
                 r"(?:shipment|parcel|package|item) received",
                 r"(?:carrier|courier|(?:delivery|shipping|logistics|courier) (?:company|partner|provider|service)) (?:has |have )?(?:collected|received)",
                 r"\bנאספ?(?:ה)?\b", r"נקלט(?:ה)?", r"התקבל(?:ה)? (?:ל|ב)", r"נמסר(?:ה)? ל(?:חברת|דואר|מוביל)",
                 r"(?:חברת (?:ה)?(?:שליחויות|שילוח|משלוחים|הפצה)|(?:ה)?מוביל) (?:אספ(?:ה)?|קיבל(?:ה)?) את")),
    (LABEL, _rx(r"\blabel", r"information received", r"info received", r"pre-?advice", r"electronic (?:notification|information)",
                r"order (?:has been |was |is )?(?:placed|received|processed|confirmed|packed)", r"\bseller\b", r"(?:shipment|order) (?:created|registered)",
                r"\bregistered\b", r"\bmanifest", r"התקבלה הזמנה", r"תווית", r"פרטי המשלוח התקבלו", r"הוזמן")),
    (TRANSIT, _rx(r"in transit", r"on (?:the|its) way", r"en route", r"\bdeparted\b", r"\barrived\b", r"\bleft\b",
                r"forwarded", r"dispatched", r"\bshipped\b", r"\bsent\b", r"בדרך", r"\bיצא(?:ה)?\b", r"\bהגיע(?:ה)?\b", r"\bנשלח(?:ה)?\b", r"\bהועבר(?:ה)?\b",
                r"בתהליך (?:ה)?(?:מעבר|משלוח|העברה|שינוע)", r"\bבמעבר\b")),
]

# How a step that came from the phone or from an email starts.
MESSAGE_MARK = "💬"
EMAIL_MARK = "✉"
# A step that is nothing but this mark was added by the reader: "I've paid".
PAID_MARK = "✔"


# Wording that makes a kind more exact.
ARRIVED = _rx(r"\barriv", r"\breceived\b", r"\binbound\b", r"\breached\b", r"accepted at", r"הגיע", r"התקבל", r"נקלט")
DEPARTED = _rx(r"\bdepart", r"\bleft\b", r"\bleaving\b", r"\boutbound\b", r"dispatch", r"forwarded", r"\bsent\b",
               r"יצא", r"נשלח", r"הועבר")
LEFT_ORIGIN = _rx(r"(?:depart\w*|left|leav\w+|export\w*)\b.*?(?:origin|country)", r"international (?:departure|dispatch)",
                  r"export scan", r"(?:יצא|המריא|עזב)\w*\b.*?(?:מדינת|ארץ) המוצא")
REACHED_DESTINATION = _rx(r"destination country", r"country of destination",
                          r"(?:arrived|arrival|arrives) (?:at|in) (?:the )?destination", r"international arrival",
                          r"import scan", r"הגיע(?:ה)? לישראל", r"הגיע(?:ה)? לארץ", r"הגיע(?:ה)? (?:אל |ל)(?:מדינת|ארץ) היעד")
CLEARED = _rx(r"releas", r"\bcleared\b", r"clearance (?:is )?(?:complete|finished|success|done)", r"\bcompleted\b", r"\bpassed\b",
              r"שוחרר", r"הסתיים", r"אושר", r"הושלם", r"(?:הועבר|יצא)(?:ה)? מ(?:ה)?מכס", r"עבר(?:ה)? את (?:ה)?מכס")


@lru_cache(maxsize=8192)   # the same steps are read again every time the list is drawn
def kind_of(description: str | None, status: str | None = None, home: tuple = ()) -> str:
    """What happened in one step, from its status and its wording. `home` is the countries the parcel may
    be received in, when that is known: it says whose imitations to look for (payments.py)."""
    text = (description or "").strip()
    source = MESSAGE if text.startswith(MESSAGE_MARK) else EMAIL if text.startswith(EMAIL_MARK) else None
    if source:
        text = text[1:].lstrip("\ufe0f ").strip()
    # Money comes first: a request to pay tax also talks about customs, and must not be read as only that.
    # And before money, a link that imitates an official site: that message is a scam whatever it says.
    if text == PAID_MARK:
        return PAID
    if payments.may_concern(text):
        if payments.is_imitation(text, home):
            return SCAM
        if source and payments.is_paid_notice(text):
            return PAID
        if payments.is_request(text):
            return PAYMENT
    kind = BY_STATUS.get(status)
    if not kind:
        kind = next((k for k, pattern in BY_WORDING if pattern.search(text)), None)
    if not kind:
        return source or OTHER      # wording we do not know is shown as it is, not given a name it may not deserve
    if kind == WAREHOUSE:
        return WAREHOUSE_OUT if DEPARTED.search(text) else WAREHOUSE_IN if ARRIVED.search(text) else WAREHOUSE
    if kind == PLANE:
        return PLANE_OUT if LEFT_ORIGIN.search(text) else PLANE_IN if REACHED_DESTINATION.search(text) else PLANE
    if kind == CUSTOMS:
        return CUSTOMS_DONE if CLEARED.search(text) else CUSTOMS
    return kind


def phase_of_kind(kind: str, status: str | None = None) -> str:
    """The phase a kind of step belongs to: which icon it gets."""
    if kind == OTHER and status == S.IN_TRANSIT:
        return TRUCK                # on the way, whatever the words were
    return PHASE_OF_KIND.get(kind, kind)


def phase_of(description: str | None, status: str | None = None, home: tuple = ()) -> str:
    """The phase of one step, from its status and its wording."""
    return phase_of_kind(kind_of(description, status, home), status)
