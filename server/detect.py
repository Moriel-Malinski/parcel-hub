"""Find tracking numbers in free text (emails) and guess the carrier.

Strong formats (validated by check digits or a fixed prefix) are accepted
anywhere in the text. Weak formats (plain digit / letter runs) are accepted
only right after words like "tracking number" / "מספר מעקב", so order numbers
and phone numbers don't end up as packages.
"""
import re

# Bump when detection improves: Gmail emails that were already checked get checked again.
DETECTOR_VERSION = 10

# UPU S10: 2 letters, 8 digits + check digit, 2-letter country (e.g. RR123456785IL)
S10_RE = re.compile(r"\b([A-Z]{2})(\d{8})(\d)([A-Z]{2})\b")
S10_WEIGHTS = [8, 6, 4, 2, 3, 5, 9, 7]

STRONG_PATTERNS = [
    ("UPS", re.compile(r"\b(1Z[0-9A-Z]{16})\b")),
    ("Cainiao", re.compile(r"\b(LP\d{14,16})\b")),
    ("Cainiao", re.compile(r"\b(CN[A-Z]{2}\d{12,14}[A-Z]{0,2})\b")),
    ("Yanwen", re.compile(r"\b((?:YT|UG)\d{16})\b")),
    ("4PX", re.compile(r"\b(4PX\d{10,16}[A-Z]{0,2})\b")),
    ("YunExpress", re.compile(r"\b(YT\d{16}|YN\d{14}|YW\d{14})\b")),
    ("J&T", re.compile(r"\b(JT\d{13})\b")),
    ("SF Express", re.compile(r"\b(SF\d{12,13})\b")),
    ("Amazon", re.compile(r"\b(TBA\d{12})\b")),
    ("Temu / Gaash", re.compile(r"\b(TMU\d{9,12})\b")),
    # The number Israel Post gives a parcel inside the country: its messages, receipts and invoices use it.
    ("Israel Post", re.compile(r"\b(RS\d{10}Y)\b")),
]

CONTEXT_WORDS = [
    r"tracking\s*(?:number|no\.?|#|id|code)?",
    r"track(?:ing)?\s+your\s+(?:package|order|parcel)",
    r"waybill",
    r"shipment\s*(?:number|no\.?|#)",
    r"מספר\s*(?:ה)?מעקב",
    r"מס['׳]?\s*מעקב",
    r"קוד\s*מעקב",
    r"מספר\s*משלוח",
    r"air\s*waybill",
    r"\bAWB\b",
    r"номер\s*отслеживания",
    r"трек[-\s]?номер",
]
KEYWORD_RE = re.compile(r"(?:" + "|".join(CONTEXT_WORDS) + r")", re.IGNORECASE)
# After a keyword, the number may come a few words later:
# "מספר המעקב של Gaash הינו TMU123456789", "tracking number for your DHL parcel is 1234567890".
WINDOW = 90
TOKEN_RE = re.compile(r"(?<![A-Za-z0-9\-])([A-Za-z0-9][A-Za-z0-9\-]{7,34})(?![A-Za-z0-9\-])")
# Order numbers, not tracking numbers.
ORDER_ID_RE = re.compile(r"^(?:PO-|#)", re.IGNORECASE)

# Things that look like numbers but are not tracking numbers.
BLOCKLIST = re.compile(r"^(?:\d{1,3}(?:-\d+)*|0\d{8,9}|\+?\d{11,13}|20\d{2}\d{4})$")


def s10_valid(number: str) -> bool:
    m = S10_RE.fullmatch(number)
    if not m:
        return False
    digits = m.group(2)
    check = int(m.group(3))
    total = sum(int(d) * w for d, w in zip(digits, S10_WEIGHTS))
    c = 11 - (total % 11)
    c = 0 if c == 10 else 5 if c == 11 else c
    return c == check


def is_strong(number: str | None) -> bool:
    """A number in a shape that only a tracking number has: its check digit holds (RR123456785IL), or it carries a
    carrier's own prefix (1Z..., LP...). A run of digits after the words "tracking number" is not: anybody types one."""
    n = (number or "").strip().upper()
    return bool(n) and (s10_valid(n) or any(rx.fullmatch(n) for _, rx in STRONG_PATTERNS))


def guess_carrier(number: str) -> str | None:
    n = number.upper()
    if s10_valid(n):
        country = n[-2:]
        if country == "IL":
            return "Israel Post"
        return f"Postal ({country})"
    for name, rx in STRONG_PATTERNS:
        if rx.fullmatch(n):
            return name
    if re.fullmatch(r"\d{12}|\d{15}|\d{20}|\d{22}", n):
        return None  # FedEx / USPS-like - let the provider decide
    return None


def mentions(upper_text: str, number: str) -> bool:
    """Is this number in the text as a whole, and not as a piece of a longer run of letters and digits?

    A courier's own number is short ("87654321"), and such digits also sit inside phone numbers and inside
    other parcels' numbers. `upper_text` is the text in capital letters.
    """
    at = upper_text.find(number)
    while at >= 0:
        before = upper_text[at - 1] if at else " "
        end = at + len(number)
        after = upper_text[end] if end < len(upper_text) else " "
        if not (before.isascii() and before.isalnum()) and not (after.isascii() and after.isalnum()):
            return True
        at = upper_text.find(number, at + 1)
    return False


def normalize(number: str) -> str:
    return re.sub(r"[\s\-]", "", number or "").upper()


# ---- A courier's own number, in a short message ----
# Couriers that deliver inside a country give a parcel a number of their own, a plain run of digits, and
# name it in their own words: "משלוח מספר 123456789", "חבילתך מס' 87654321", "DHL: משלוח 1234567890",
# "parcel no. 4455667788". In a short message from the phone such a number is taken right after the
# word. Not in an email: an email is long, and full of order, invoice and phone numbers.
_PARCEL_HE = r"(?:ה)?(?:משלוח(?:ך|כם)?|חביל(?:ה|תך|תכם)|פריט|דבר(?:\s+ה)?דואר)(?:\s+של(?:ך|כם))?"
COURIER_RE = re.compile(
    r"(?:(?:מספר|מס['׳]?)\s*" + _PARCEL_HE
    + r"|" + _PARCEL_HE + r"(?:\s*(?:מספר|מס['׳]?|שמספר[וה]))?"
    + r"|\b(?:parcel|package|shipment|consignment|item)(?:\s*(?:number|no\.?|num\.?|id))?)"
    + r"\s*[:#\-–]?\s*(?:הוא|הינו|is\s)?\s*#?([A-Za-z0-9][A-Za-z0-9\-]{6,33})(?![A-Za-z0-9])", re.IGNORECASE)
# Phone numbers, the way they are written in the countries of the app's languages. A message has no room
# for much else that looks like a parcel's number, so this list is narrower than BLOCKLIST.
PHONE_RE = re.compile(r"^(?:\d{1,3}(?:-\d+)*|0\d{8,10}|972\d{8,9}|1[2-9]\d{9}|44\d{10}|49\d{10,11}|33\d{9}|34\d{9}|39\d{9,10}"
                      r"|351\d{9}|55\d{10,11}|7\d{10}|380\d{9}|90\d{10}|91\d{10}|81\d{9,10}|82\d{9,10}|86\d{11}|20\d{2}\d{4})$")

TRACKING, COURIER = "tracking", "courier"


def find_numbers(text: str) -> list[tuple[str, str]]:
    """The numbers a short message gives for a parcel, with how each was told.

    TRACKING: a shape tracking sites know (RR123456785IL, 1Z...), or a number that follows words such as
    "tracking number". COURIER: the courier's own number, told in its own words. Tracking numbers come first.
    """
    out = [(n, TRACKING) for n in find_tracking_numbers(text, PHONE_RE)]
    seen = {n for n, _ in out}
    for m in COURIER_RE.finditer(text or ""):
        raw = m.group(1)
        n = normalize(raw)
        if (ORDER_ID_RE.match(raw) or n in seen or len(n) < 8 or not re.search(r"\d{4}", n)
                or sum(ch.isdigit() for ch in n) < 6 or PHONE_RE.match(n)):
            continue
        seen.add(n)
        out.append((n, COURIER))
    return out


def find_tracking_numbers(text: str, not_these: re.Pattern = BLOCKLIST) -> list[str]:
    if not text:
        return []
    found: list[str] = []
    upper = text.upper()

    for m in S10_RE.finditer(upper):
        n = m.group(0)
        if s10_valid(n):
            found.append(n)
    for _, rx in STRONG_PATTERNS:
        for m in rx.finditer(upper):
            found.append(m.group(1))
    for kw in KEYWORD_RE.finditer(text):
        window = text[kw.end():kw.end() + WINDOW]
        window = re.split(r"[.!?\n]\s", window, maxsplit=1)[0]  # stay in the same sentence
        for m in TOKEN_RE.finditer(window):
            raw = m.group(1)
            if ORDER_ID_RE.match(raw):
                continue
            n = normalize(raw)
            if len(n) < 8 or not re.search(r"\d", n) or not re.search(r"\d{4}", n) or not_these.match(n):
                continue
            found.append(n)
            break

    seen, out = set(), []
    for n in found:
        if n not in seen:
            seen.add(n)
            out.append(n)
    return out
