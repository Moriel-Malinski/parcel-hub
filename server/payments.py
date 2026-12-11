"""Requests to pay tax or fees on a parcel, and how ParcelHub keeps scams out of them.

The post office or a courier sometimes asks for money before it hands a parcel over: import tax,
customs, handling. A message that looks just like that is also the most common parcel scam. So:

1. ParcelHub opens only the addresses in payees.py: official sites, written there by hand, each with
   the day it was checked. It never opens a link that came in a message, and nothing from a message
   is put into an address.
2. A link in a message is only described: it leads to an official site, to a site ParcelHub does not
   know, or to an imitation of an official one.
3. A message whose link imitates an official site is a scam, whatever it says. It adds no package
   and moves no status.
4. A message that asks for money does not add a package by itself (see inbox.py). It counts for a
   package that is already here. The one exception: every link in it leads to an official site.

Who is paid, country by country: payees.py. The words of each language: paywords.py. The rules for
people, and how to add a country: docs/PAYMENTS.md. This module must not import the rest of the server.
"""
import re
import unicodedata
from functools import lru_cache
from urllib.parse import urlsplit

from . import paywords
from .payees import BY_ID, COUNTRIES, PAYEES, UPU_HOSTS, Payee  # noqa: F401  (the list is used through this module)


def _rx(*parts: str) -> re.Pattern:
    return re.compile("|".join(parts), re.I)


# ---------- what a message says ----------
#
# A message is read one sentence at a time, because the same words say opposite things:
# "payment received" is a receipt, "once payment is received" asks for one, and "no fees are due"
# asks for nothing. The words are in paywords.py, by language. A message is read with the words of
# its own language and the English ones, which turn up everywhere.

_KINDS = ("plain", "unpaid", "named", "nothing", "maybe", "paid", "not_yet", "customs", "owed")
LEX = {lang: {kind: _rx(*(words[kind] + (paywords.WORDS["en"][kind] if lang != "en" else []))) for kind in _KINDS}
       for lang, words in paywords.WORDS.items()}

_SIGN = {"₪": "₪", "שח": "₪", 'ש"ח': "₪", "ש״ח": "₪", "ש'ח": "₪", "שקל": "₪", "שקלים": "₪", "nis": "₪", "ils": "₪",
         "$": "$", "usd": "$", "us$": "$", "€": "€", "eur": "€", "euro": "€", "euros": "€", "£": "£", "gbp": "£",
         "¥": "¥", "円": "¥", "jpy": "¥", "元": "¥", "cny": "¥", "rmb": "¥", "₩": "₩", "원": "₩", "krw": "₩",
         "₽": "₽", "руб": "₽", "rub": "₽", "₴": "₴", "грн": "₴", "uah": "₴", "₺": "₺", "tl": "₺", "try": "₺",
         "r$": "R$", "brl": "R$", "₹": "₹", "rs": "₹", "inr": "₹", "chf": "CHF ", "zł": "zł ", "pln": "zł ",
         "sek": "SEK ", "aed": "AED ", "egp": "EGP ", "cad": "CA$", "aud": "A$", "nzd": "NZ$", "mxn": "MX$"}
_CUR = (r"₪|ש[\"״']ח|שח\b|שקלים|שקל\b|\bNIS\b|\bILS\b|R\$|US\$|\$|\bUSD\b|€|\bEUR\b|\beuros?\b|£|\bGBP\b|¥|円|元|\bJPY\b|\bCNY\b|\bRMB\b"
        r"|₩|원|\bKRW\b|₽|руб\b|\bRUB\b|₴|грн\b|\bUAH\b|₺|\bTL\b|\bTRY\b|\bBRL\b|₹|\bRs\b|\bINR\b|\bCHF\b|zł|\bPLN\b|\bSEK\b"
        r"|\bAED\b|\bEGP\b|\bCAD\b|\bAUD\b|\bNZD\b|\bMXN\b")
_NUM = r"\d{1,3}(?:[., \u00a0\u202f]\d{3})+(?:[.,]\d{1,2})?|\d{1,6}(?:[.,]\d{1,2})?"
MONEY = re.compile(rf"(?P<c1>{_CUR})\s?(?P<n1>{_NUM})(?![\d])|(?<![0-9A-Za-z.,])(?P<n2>{_NUM})\s?(?P<c2>{_CUR})", re.I)

# Where one sentence ends, and where one part of it ends: at a comma, at a dash that stands alone.
_SENTENCE = re.compile(r"(?<=[.!?;:…])\s+|\n+|[。！？；]|[؛؟]\s*")
_PART = re.compile(r",\s+|\s+[-–—|•·]\s+|[，、]|،\s*")

# A quick look before the careful reading: only a text with one of these can ask, say "paid" or carry an address.
_HINT = re.compile(
    r"תשלו|לשלם|שול[םמ]|עסקה|חוב|חייב|pa[yi]|pag|\bdue\b|owed|outstanding|settle|fees?\b|charges?\b|zahl|fällig|gebühr|zoll|einfuhr"
    r"|douan|frais|taxe|r[èé]gl|impay|dogan|oneri|daz[io]|saldare|alf[aâ]ndeg|tribut|aduan|tasa|impuesto|abon|öde|gümrük|borc"
    r"|плат|пошлин|мит[оа]н?|задолж|заборг|رسوم|دفع|سداد|تسديد|جمارك|جمرك|भुगतान|शुल्क|बकाया|支付|缴|繳|付款|关税|關稅|税款|稅款|欠|支払|納付|入金|未払|関税"
    r"|결제|납부|입금|미납|관세|betal|invoer|inklaring|heffing|płat|płac|cł[oa]|celn|należn|avgift|tull|moms|\w\.[^\W\d_]{2}", re.I)


@lru_cache(maxsize=8192)   # the same steps are looked at again every time the list of packages is drawn
def may_concern(text: str | None) -> bool:
    """Could this text be about a payment, or carry an address? A cheap check, for skipping the rest."""
    return bool(_HINT.search(text or ""))


def _stands(what: re.Pattern, sentence: str, unless: re.Pattern | None = None) -> bool:
    """Is it said in this sentence, with none of the `unless` words before it?"""
    return any(not (unless and unless.search(sentence[:m.start()])) for m in what.finditer(sentence))


def _read(text: str | None) -> list[tuple[str, bool, bool, bool]]:
    """Each part of each sentence with what it says: (the part, it asks plainly, it names a payment, it says "paid").

    "No" and "not yet" reach as far as their own part of the sentence ("your payment was received, but a
    fee is due"). "May" and "if" reach to the end of the whole sentence ("fees may apply, which you pay
    on delivery").
    """
    text = text or ""
    lex = LEX[paywords.lang_of(text)]
    out = []
    for sentence in _SENTENCE.split(text):
        might = bool(lex["maybe"].search(sentence))
        before = ""
        for part in _PART.split(sentence):
            if part.strip():
                unpaid = bool(lex["unpaid"].search(part))
                quiet = bool(lex["nothing"].search(part)) and not unpaid
                earlier = bool(lex["maybe"].search(before))
                plain = not quiet and not earlier and _stands(lex["plain"], part, lex["maybe"])
                out.append((part, unpaid or plain, not quiet and not might and bool(lex["named"].search(part)),
                            _stands(lex["paid"], part, lex["not_yet"])))
            before += part + " "
    return out


def _asking(text: str | None) -> list[int]:
    """Which sentences ask for money. Naming a payment asks only when nothing in the text says it was paid."""
    said = _read(text)
    paid = any(s[3] for s in said)
    return [i for i, s in enumerate(said) if s[1] or (s[2] and not paid)]


def is_paid_notice(text: str | None) -> bool:
    """Does this text say that a payment went through, and ask for nothing more?"""
    said = _read(text)
    return any(s[3] for s in said) and not any(s[1] for s in said)


def is_request(text: str | None, exact: bool = False) -> bool:
    """Does this text ask for money for the parcel: tax, customs, a fee?

    It has to ask, and to say what for, how much, or where to pay. With exact=True (for a long text,
    such as an email) it has to name tax or customs where it asks, and a sum there or right after:
    shops write "pay", "fees" and "duties may be due" in every order email.
    """
    text = text or ""
    asking = _asking(text)
    if not asking:
        return False
    lex = LEX[paywords.lang_of(text)]
    if not exact:
        return bool(lex["owed"].search(text) or MONEY.search(text) or links(text))
    said = [s[0] for s in _read(text)]
    return any(lex["customs"].search(" ".join(said[max(0, i - 1):i + 2])) and MONEY.search(" ".join(said[i:i + 2])) for i in asking)


def is_imitation(text: str | None, home=None) -> bool:
    """Does the text carry a link that imitates an official site? Such a message is a scam, whatever it says.

    `home` is the country the parcel is received in, or several, when that is known (see _imitated).
    """
    return any(link["verdict"] == "fake" for link in links(text, _homes(home, text)))


def only_official(text: str | None) -> bool:
    """Does the text carry a link, and does every link in it lead to an official site?"""
    found = links(text)
    return bool(found) and all(link["verdict"] == "official" for link in found)


def told(subject: str, body: str | None, limit: int = 280) -> str:
    """For an email that asks for money, says it was paid, or carries an imitation: what it says, in short.

    Only an email's subject is kept as a step, and the telling sentence is often in the body alone. So
    the step gets the subject, that sentence with its neighbours, and the addresses the email gives
    (an imitation first).
    """
    body = "\n".join(" ".join(line.split()) for line in (body or "").splitlines() if line.strip())
    parts = [" ".join((subject or "").split())[:90]]
    said = _read(body)
    telling = _asking(body) or [i for i, s in enumerate(said) if s[3]]
    if telling:
        i = telling[0]
        window = " ".join(s[0].strip() for s in said[max(0, i - 1):i + 2])[:200].strip()
        if window and window not in parts[0]:
            parts.append(window)
    seen = " · ".join(parts)
    found = sorted(links(body), key=lambda link: ("fake", "unknown", "listed", "official").index(link["verdict"]))
    parts += [link["shown"] for link in found[:3] if link["shown"] not in seen]
    return " · ".join(p for p in parts if p)[:limit]


def _plain_number(number: str) -> str:
    """A sum as written anywhere ("1.200,50", "1,250.00", "1 500", "12,5") with a point before the cents and nothing else."""
    number = re.sub(r"[\s\u00a0\u202f]", "", number)
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", number):          # 3,000 or 1.200: marks between thousands only
        return re.sub(r"[.,]", "", number)
    last = max(number.rfind("."), number.rfind(","))
    return re.sub(r"[.,]", "", number[:last]) + "." + number[last + 1:] if last > 0 else number


def amount(text: str | None) -> str | None:
    """The first sum of money in the text, as "₪116.98". None when it names none."""
    m = MONEY.search(text or "")
    if not m:
        return None
    sign = _SIGN.get((m.group("c1") or m.group("c2")).lower(), "")
    return sign + _plain_number(m.group("n1") or m.group("n2"))


# ---------- links ----------

# Endings a bare name such as "isrilpost.co" must have to be read as an address ("arrived.Please" is not one).
_ENDINGS = set("""com net org info biz co il io me ly gl gd to cc tv ws xyz top site online shop store app link click live club vip
work fun icu cfd sbs buzz cyou rest quest today support help services digital center email world life space website press host tech
pro page dev cloud uk us eu de fr es it nl ru cn in br au ca jp kr tr pl ua gr ch at be se no dk fi pt ie cz ro hu bg mobi name asia
tk ml ga cf gq pw su mx ar za ng ke eg sa ae qa id th vn ph my sg hk tw nz post delivery express pay tax gov int edu""".split())
_FILE_ENDINGS = {"pdf", "jpg", "jpeg", "png", "gif", "doc", "docx", "xls", "xlsx", "zip", "txt", "csv", "htm", "html", "php", "asp", "aspx"}
_TAIL = ".,;:!?)]}>»\"'׳״"
# An address with its scheme or "www.", or a bare host such as "isrilpost.co/pay".
LINK = re.compile(
    r"(?:https?://|www\.)[^\s<>\"'֐-׿؀-ۿ]+"
    r"|(?<![\w@.\-/])(?:[a-z0-9¡-￿](?:[a-z0-9\-¡-￿]{0,61}[a-z0-9¡-￿])?\.)+[a-z]{2,24}(?![\w\-])(?:[/?#][^\s<>\"'֐-׿؀-ۿ]*)?",
    re.I)
# Letters that look like Latin ones, and the digits used in their place.
_LOOKS_LIKE = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i", "ј": "j", "ѕ": "s", "һ": "h", "ԁ": "d", "ӏ": "l",
    "ο": "o", "ν": "v", "ρ": "p", "ι": "i", "κ": "k", "τ": "t", "α": "a", "ε": "e",
    "0": "o", "1": "l", "3": "e", "5": "s", "ı": "i", "ł": "l",
})


def _skeleton(s: str) -> str:
    """Letters and digits only, with look-alike characters turned into the Latin ones they imitate."""
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).translate(_LOOKS_LIKE)
    return re.sub(r"[^a-z0-9]", "", s)


def _near(a: str, b: str) -> bool:
    """Is a the name b with one or two letters changed? Only a long name can be told from an honest word
    that happens to be close: "swissport" is one letter from "swisspost", "postal" one from "postnl"."""
    if len(b) < 10 or abs(len(a) - len(b)) > 2:
        return False
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return 0 < prev[-1] <= 2


def _host(link: str) -> tuple[str, str]:
    """The host a link leads to, and what was written before an "@" to mislead ("israelpost.co.il@evil.example")."""
    url = link if re.match(r"https?://", link, re.I) else "http://" + link
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").rstrip(".").lower()
    except ValueError:
        return "", ""
    labels = []
    for label in host.split("."):
        if label.startswith("xn--"):
            try:
                label = label.encode("ascii").decode("idna")
            except UnicodeError:
                pass
        labels.append(label)
    return ".".join(labels), parts.netloc.rpartition("@")[0]


def owner_of(host: str) -> Payee | None:
    """The payee whose own site this host is. Exact: the host is a listed domain or lies under one."""
    if not host or not host.isascii():
        return None
    return next((p for p in PAYEES for d in p.domains if host == d or host.endswith("." + d)), None)


def upu_lists(host: str) -> bool:
    """Is this host (or the one it lies under) the post office site the UPU lists for some country?"""
    return bool(host) and host.isascii() and any(host == h or host.endswith("." + h) for h in UPU_HOSTS)


# What stands between a registered name and a country's ending, where names are sold under one ("dhl.co.uk").
_SECOND = frozenset("co com net org gov gob go gouv gv govt gc ac edu or ne".split())


def _registered(labels: list[str]) -> int:
    """Which part of an address is the name that was registered: "dhl" in "www.dhl.co.uk"."""
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in _SECOND:
        return len(labels) - 3
    return len(labels) - 2


def _homes(home, text: str | None = None) -> tuple[str, ...]:
    """The countries a parcel may be received in, the likeliest first: what the caller knows (one code,
    or several), then the country the message's own language belongs to (HOME_BY_LANGUAGE)."""
    given = (home,) if isinstance(home, str) else tuple(home or ())
    spoken = HOME_BY_LANGUAGE.get(paywords.lang_of(text)) if text else None
    return tuple(dict.fromkeys(c for c in (*given, spoken) if c))


def _rank(p: Payee, home: tuple) -> int:
    """How close to home a payee is: the reader's own countries in their order, then the couriers that
    work everywhere, then other countries' post offices. Smaller is closer."""
    return home.index(p.country) if p.country in home else len(home) + (p.country is not None)


def _imitated(host: str, before_at: str = "", home: tuple = ()) -> Payee | None:
    """The payee this host pretends to be: its name is in the address, but the address is not its own.

    Only the host is judged (and a name put before an "@"). What comes after the host proves nothing:
    honest sites write "israel-post" in their paths too.

    Who can be imitated: the post office and the customs of the countries the parcel may be received
    in (`home`), and the couriers. Nobody is asked to pay another country's post office, and its name
    turns up in honest addresses (a seller's "track-chinapost.com"). When no country is known,
    everyone on the list.

    How a name counts depends on how telling it is (payees.py): a `brand` anywhere inside a word, or
    misspelt; a `mark` only as a whole word; a `generic` word only before the payee's own ending.
    A name that stands alone ("dhl.fr", "correos.com", "bpost.cloud"), or is the ending itself
    ("express.dhl"), is not called an imitation: companies hold their name in many countries, and
    ParcelHub cannot check them all. Such an address is one it does not know.
    """
    raw = host.split(".")
    alone = (_registered(raw), len(raw) - 1)
    spelled = [[w for w in (_skeleton(w) for w in re.split(r"[\-_]", label)) if w] for label in raw]
    lure = _skeleton(before_at)
    best = None
    for i, p in enumerate(PAYEES):
        if home and p.country and p.country not in home:
            continue
        ends = {d.rsplit(".", 1)[-1] for d in p.domains}
        names = p.brands + p.marks + tuple(g + e for g in p.generic for e in ends)
        labels = [words for at, (label, words) in enumerate(zip(raw, spelled)) if not (at in alone and label in names)]
        words = [w for label in labels for w in label]
        firsts = {label[0] for label in labels if label}
        runs = set(words) | {"".join(words[k:k + n]) for n in (2, 3) for k in range(len(words) - n + 1)}
        hits = [b for b in p.brands if b in lure or any(b in w for w in words) or any(r == b or _near(r, b) for r in runs)]
        hits += [m for m in p.marks if (lure.startswith(m) if lure else False) or (m in runs if len(m) >= 4 else m in firsts)]
        hits += [g + e for g in p.generic for e in ends
                 if (lure.startswith(g + e) if lure else False) or any(w.startswith(g + e) for w in words)
                 or any(a == g and b == e for a, b in zip(words, words[1:]))]
        if hits:
            # The name written in the most letters ("correosdemexico" before "correos"), then the reader's own.
            score = (max(map(len, hits)), -_rank(p, home), -i)
            if not best or score > best[0]:
                best = (score, p)
    return best[1] if best else None


def links(text: str | None, home=None) -> list[dict]:
    """Every address in the text with what ParcelHub can say about it. Never used to open anything.

    verdict: "official" (a site on ParcelHub's list), "fake" (imitates one), "listed" (the UPU lists it as a
    country's post office, and ParcelHub has not checked it) or "unknown". `home` is the country the
    parcel is received in, or several, when that is known: it says whose imitations to look for.
    """
    out, seen, home = [], set(), _homes(home)
    for m in LINK.finditer(text or ""):
        shown = m.group(0).rstrip(_TAIL)
        host, before_at = _host(shown)
        ending = host.rsplit(".", 1)[-1]
        if not host or "." not in host or ending in _FILE_ENDINGS or host in seen:
            continue
        bare = not re.match(r"https?://|www\.", shown, re.I)
        if bare and ending not in _ENDINGS and not re.search(r"[/?#]", shown):
            continue
        seen.add(host)
        owner = None if before_at else owner_of(host)
        listed = not owner and not before_at and upu_lists(host)
        fake = None if owner or listed else _imitated(host, before_at, home)
        payee = owner or fake
        out.append({"shown": shown[:80], "host": host,
                    "verdict": "official" if owner else "listed" if listed else "fake" if fake else "unknown",
                    "payee": payee.id if payee else None,
                    "real": payee.domains[0] if fake else None})
    return out


# ---------- a package's payment ----------

# A language that belongs to one country says where the reader is, when nothing else does.
HOME_BY_LANGUAGE = {"he": "IL", "ja": "JP", "ko": "KR", "uk": "UA", "tr": "TR", "hi": "IN", "pl": "PL", "sv": "SE"}


def named(text: str | None, carrier: str | None = None, home=None) -> Payee | None:
    """Who the money is said to be for: the one the message names, else the package's own carrier.

    This only chooses which official site to offer, so a sender's name may be part of the text,
    although anyone can write any name there. When several are named: the post office or courier
    before the customs it collects for, then the name written in full ("Correos de México" before
    "Correos"), then the one of the reader's own country.
    """
    text, home = text or "", _homes(home)
    hits = [(p.kind != "customs", max(len(m.group(0)) for m in p.words.finditer(text)), -_rank(p, home), -i, p)
            for i, p in enumerate(PAYEES) if p.words and p.words.search(text)]
    if hits:
        return max(hits, key=lambda hit: hit[:4])[4]
    carrier = (carrier or "").lower()
    found = [p for p in PAYEES if any(c in carrier for c in p.carriers)]
    return min(found, key=lambda p: _rank(p, home)) if found else None


def authority(country: str | None) -> Payee | None:
    """The customs or tax authority of a country, when it is on the list."""
    return next((p for p in PAYEES if p.kind == "customs" and p.country == country), None) if country else None


def _public(p: Payee | None) -> dict | None:
    return {"id": p.id, "kind": p.kind, "names": p.names, "site": p.domains[0], "domains": list(p.domains),
            "pay_url": p.pay_url, "site_url": p.site_url, "check_url": p.check_url} if p else None


def summary(events: list[dict], *, carrier: str | None, delivered_at: str | None, country=None) -> dict | None:
    """What a package is asked to pay, from its steps (newest first, each with time, description and kind),
    the time it was handed over, if it was, and the country it is received in (or several, the likeliest
    first), when that is known.

    None when nothing is asked: no request, or the parcel was handed over since. Otherwise state "due"
    or "paid", the sum the message names, who to pay and where (from payees.py only), every link the
    request carried with its verdict, where the request came from ("message", "email" or "carrier":
    a step of the carrier's own tracking), and an overall verdict: "ok", "careful" or "scam".
    """
    asked = next((e for e in events if e.get("kind") in ("payment", "scam")), None)
    if not asked:
        return None
    when = asked.get("time") or ""
    paid = any(e.get("kind") == "paid" and (e.get("time") or "") >= when for e in events if e is not asked)
    after_delivery = bool(delivered_at and when and when > delivered_at)
    # Handed over since: nothing is asked any more. That is not "paid", and "released from customs" is
    # not enough to close a request either: the post releases a parcel and still asks for the tax.
    if not paid and delivered_at and when and delivered_at >= when:
        return None
    said = asked.get("description") or ""
    source = "message" if said.startswith("💬") else "email" if said.startswith("✉") else "carrier"
    if source == "carrier" and delivered_at:   # the carrier's own steps are not always in order
        return None
    text = re.sub(r"^[💬✉]️?\s*", "", said)
    sender = asked.get("carrier") or ""
    home = _homes(country, text)
    found = links(text, home)
    fake = next((link for link in found if link["verdict"] == "fake"), None)
    # Who to pay: the one an imitation pretends to be, else the one the words name (not the addresses: they
    # are judged one by one, and "correos.cl" must not name Spain's Correos), else the owner of an official link.
    payee = (BY_ID.get(fake["payee"]) if fake else None) or named(f"{LINK.sub(' ', text)} {sender}", carrier, home) \
        or next((BY_ID[link["payee"]] for link in found if link["payee"]), None)
    # Where to check that something is owed: the payee's own page for that, else the customs of its country,
    # else (for a courier, or when nobody is named) the customs of the country the parcel is received in.
    checker = payee if payee and payee.check_url else authority(payee.country) if payee and payee.country \
        else next((a for a in map(authority, home) if a), None)
    # After delivery: a scam when it names someone who is always paid before the parcel is handed over.
    # A courier ParcelHub does not know may bill later, so there it only calls for care.
    scam = bool(fake or asked.get("kind") == "scam" or (after_delivery and payee and payee.paid_before_handover))
    careful = after_delivery or any(link["verdict"] in ("unknown", "listed") for link in found)
    return {
        "state": "paid" if paid and not scam else "due",
        "amount": amount(text),
        "tax": bool(LEX[paywords.lang_of(text)]["customs"].search(text)),
        "source": source,
        "asked_at": asked.get("time"),
        "text": text,
        "sender": sender or None,
        "payee": _public(payee),
        "checker": _public(checker),
        "links": found,
        "after_delivery": after_delivery,
        "verdict": "scam" if scam else "careful" if careful else "ok",
    }
