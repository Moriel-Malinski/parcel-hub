"""An order that was just placed: the shop's confirmation, before the parcel has a number.

A shop confirms an order at once, by email and often by text message, and gives the order's
number. The parcel's own number comes days later, or never: a local shop hands the parcel to a
courier that tells of it by message only. A package used to need a parcel number, so a new order
was not shown at all. Now the confirmation starts a package of its own, in the first chapter of
the journey ("Ordered"), with no parcel number yet (packages.handle_only). What comes later joins
it: by the order's number, or from the same shop.

Shops confirm an order in the same few ways in every country: "order confirmation", "thank you for
your order", "your order 1234 was received". The patterns below describe those everyday phrases in
each language ParcelHub reads. They were written for ParcelHub, after reading how large shop
platforms word their default messages (docs/ORDERS.md says which); nothing of theirs is included.
English is tried on every text, as it turns up everywhere.

Not every order is a parcel: a meal, a flight, a ticket, a subscription and a hosting plan are
"orders" too. NOT_A_PARCEL keeps the plain ones out, and so does a sender whose own name says that
it serves meals (serves_meals). One that slips through is shown as an order that stays "Ordered";
deleting it is remembered, and the same order is not started again.

This module only reads text. It must not import the rest of the server.
"""
import re
from datetime import datetime, timedelta, timezone
from email.utils import parseaddr


def _rx(*parts: str) -> re.Pattern:
    return re.compile("|".join(parts), re.I)


# An order's number as it stands inside a sentence: "1001", "#1001", "PO-097-0123456789", "73910005".
_REF = r"[#№]?\s?[A-Z0-9][A-Z0-9\-]{2,29}"


def _n(*labels: str) -> str:
    """An optional number right after the word for an order: " 1234", " #1234", " no. 1234", " מס' 1234"."""
    return rf"(?:\s(?:(?:{'|'.join(labels)})\s?)?:?\s?{_REF})?"


# ---------- "we got your order", language by language ----------

CONFIRMED_BY_LANGUAGE: dict[str, list[str]] = {
    "en": [
        # "Order #1001 confirmed", "your order has been received", "Your order of $50.14 with MyStore is confirmed"
        rf"\border{_n('number', r'no\.?', r'nr\.?', 'id')}(?: of [^!?\n]{{1,30}}?)?(?: (?:with|from|at) [^.!?\n]{{1,30}}?)?"
        r"\s(?:is |has been |was |is now |has now been )?(?:successfully )?(?:confirmed|received|placed)\b",
        r"\border confirmation\b", r"\bconfirmation of (?:your )?order\b",
        r"\bthank(?:s| you)(?: so much| very much)? for (?:your|the|placing (?:your|an)) (?:order|purchase)\b",
        r"\bthank(?:s| you) for (?:shopping|ordering)\b",
        r"\bwe(?:['’]ve| have)? (?:received|got) your order\b",
        r"\breceipt (?:for|of) (?:your )?order\b",
        r"\border (?:was |has been )?successfully placed\b", r"\byour (?:order|purchase) (?:is|was) successful\b",
    ],
    "he": [
        r"אישור (?:ה)?הזמנ",                                             # אישור הזמנה, אישור ההזמנה שלך
        rf"(?:ה)?הזמנ(?:ה|תך|תכם)(?: שלך| שלכם)?{_n('מספר', r'מס[׳’\']?\.?')}(?: שלך| שלכם)?"
        r"\s(?:התקבלה|אושרה|נקלטה|בוצעה|נרשמה|התבצעה|בטיפול)",                # הזמנתך 1234 התקבלה, ההזמנה שלך אושרה
        r"תודה (?:רבה )?(?:על (?:ה)?(?:הזמנ|רכיש|קני)|שהזמנת|שרכשת|שקנית)",
        r"קבלה (?:עבור|על) (?:ה)?הזמנ",                                   # קבלה עבור הזמנתך מס' 1234
        r"קיבלנו את (?:ה)?הזמנ",
    ],
    "de": [
        r"\b(?:bestell|auftrags)(?:eingangs)?bestätigung\b", r"\bbestelleingang\b",
        r"\b(?:vielen dank|herzlichen dank|danke) für (?:ihre|deine|eure|ihren|deinen|euren) (?:bestellung|einkauf|auftrag)\b",
        rf"\b(?:ihre|deine|eure) bestellung{_n(r'nr\.?', 'nummer')} (?:ist (?:bei uns )?eingegangen|ist bestätigt|haben wir erhalten"
        r"|wurde (?:erfolgreich )?(?:bestätigt|aufgenommen|übermittelt|aufgegeben))",
        r"\bwir haben (?:ihre|deine|eure) bestellung (?:erhalten|bekommen)\b",
    ],
    "fr": [
        r"\bconfirmation de (?:votre |ta |la )?commande\b",
        r"\bmerci (?:beaucoup )?(?:pour|de) (?:votre|ta) (?:commande|achat)\b",
        rf"\b(?:votre|ta) commande{_n(r'n[°ºo]\.?', 'numéro')} (?:a (?:bien )?été (?:enregistrée|confirmée|reçue|validée|prise en compte)"
        r"|est (?:confirmée|validée|enregistrée))",
        r"\bnous avons (?:bien )?reçu (?:votre|ta) commande\b", r"\bcommande (?:confirmée|validée|enregistrée)\b",
    ],
    "es": [
        r"\bconfirmaci[oó]n de(?:l| tu| su)? pedido\b", r"\bgracias por (?:tu|su|el) (?:pedido|compra)\b",
        r"\bhemos recibido (?:tu|su) pedido\b",
        rf"\b(?:tu|su|el) pedido{_n(r'n\.?[ºo°]\.?', 'n[uú]mero')} (?:ha sido (?:confirmado|recibido|realizado)"
        r"|se ha (?:confirmado|realizado|recibido)|está confirmado|fue (?:confirmado|recibido))",
        r"\bpedido (?:confirmado|recibido|realizado)\b",
    ],
    "it": [
        r"\bconferma (?:del(?: tuo| suo| vostro)? |dell['’]|d['’])ordine\b",
        r"\bgrazie per (?:il (?:tuo|suo|vostro) |l['’])?(?:ordine|acquisto)\b",
        r"\babbiamo ricevuto il (?:tuo|suo|vostro) ordine\b",
        rf"\b(?:tuo|suo|vostro) ordine{_n(r'n\.?[°º]?', 'numero')} è stato (?:confermato|ricevuto|registrato|preso in carico|effettuato)",
        r"\bordine (?:confermato|ricevuto)\b",
    ],
    "pt": [
        r"\bconfirma[cç][aã]o d[oae] (?:seu |sua |teu |tua )?(?:pedido|encomenda|compra)\b",
        r"\bobrigad[oa] (?:pelo|pela|por) (?:o seu |a sua |seu |sua |teu |tua )?(?:pedido|encomenda|compra)\b",
        r"\brecebemos (?:o seu|a sua|seu|sua|o teu|a tua) (?:pedido|encomenda)\b",
        rf"\b(?:seu|sua|teu|tua) (?:pedido|encomenda){_n(r'n\.?[ºo°]\.?', 'n[uú]mero')} foi (?:confirmad[oa]|recebid[oa]|realizad[oa]|regist[r]?ad[oa])",
        r"\bpedido (?:confirmado|recebido|realizado)\b",
    ],
    "ru": [
        r"подтверждение (?:вашего )?заказа", r"(?:спасибо|благодарим(?: вас)?) за (?:ваш )?(?:заказ|покупку)",
        rf"\bзаказ{_n('номер')} (?:успешно )?(?:принят|оформлен|подтвержд[её]н|получен|создан)", r"мы получили ваш заказ",
    ],
    "uk": [
        r"підтвердження (?:вашого )?замовлення", r"дякуємо (?:вам )?за (?:ваше )?(?:замовлення|покупку)",
        rf"\bзамовлення{_n('номер')} (?:успішно )?(?:прийнято|оформлено|підтверджено|отримано|створено)", r"ми отримали ваше замовлення",
    ],
    "tr": [
        r"\bsipariş onay", r"\bsipariş(?:iniz)? için teşekkür", r"\bsiparişinizi aldık",
        rf"\bsiparişiniz{_n('no', 'numaralı')} (?:başarıyla )?(?:alındı|alınmıştır|onaylandı|onaylanmıştır|oluşturuldu|oluşturulmuştur)",
    ],
    "ar": [
        r"ت[أا]كيد (?:ال)?طلب", r"تم (?:استلام|ت[أا]كيد|تسجيل|استقبال) (?:ال)?طلب", r"استلمنا طلبك",
        r"شكر[اًا]{1,2} (?:لك |لكم )?(?:على |ل)(?:طلبك|طلبكم|الطلب|الشراء|شرائك|تسوقك)",
    ],
    "hi": [
        r"(?:ऑर्डर|आदेश) (?:की )?(?:पुष्टि|कन्फर्म|कंफर्म)", r"(?:ऑर्डर|आदेश|खरीदारी) के लिए धन्यवाद",
        r"(?:आपका|आपके) (?:ऑर्डर|आदेश)[^।.!?\n]{0,40}(?:प्राप्त|कन्फर्म|कंफर्म|पुष्टि|सफल)",
    ],
    "zh": [
        r"订单(?:已)?(?:确认|提交成功|提交|收到|生成|支付成功|付款成功)", r"訂單(?:已)?(?:確認|成立|收到|付款成功)", r"下[单單]成功",
        r"感[谢謝]您的(?:购买|订购|惠顾|订单|購買|訂購|訂單)", r"已收到您的[订訂][单單]",
    ],
    "ja": [
        r"(?:ご)?注文(?:を)?(?:いただき)?[、,]?\s?(?:誠に)?ありがとうございま", r"ご注文を(?:承りました|受け付けました|お受けしました)",
        r"(?:ご)?注文(?:内容)?の(?:ご)?確認", r"ご購入(?:いただき)?[、,]?\s?(?:誠に)?ありがとうございま", r"注文を受け付けました",
    ],
    "ko": [
        r"주문(?:이)?\s?(?:완료|확인|접수)", r"주문해\s?주셔서 감사", r"구매해\s?주셔서 감사",
    ],
    "nl": [
        r"\b(?:bestel|order)bevestiging\b", r"\bbedankt voor (?:je|uw|jouw) (?:bestelling|aankoop|order)\b",
        rf"\b(?:je|uw|jouw) bestelling{_n(r'nr\.?', 'nummer')} (?:is (?:ontvangen|bevestigd|geplaatst|binnen)|hebben we ontvangen)\b",
        r"\bwe hebben (?:je|uw|jouw) bestelling (?:goed )?ontvangen\b",
    ],
    "pl": [
        r"\bpotwierdzenie (?:złożenia )?zamówienia\b", r"\bdziękujemy za (?:złożenie )?zamówieni[ea]\b", r"\bdziękujemy za zakup",
        r"\botrzymaliśmy (?:twoje |państwa )?zamówienie\b",
        rf"\bzamówienie{_n(r'nr\.?', 'numer')} zostało (?:przyjęte|złożone|potwierdzone|zarejestrowane)",
    ],
    "sv": [
        r"\b(?:order|beställnings)bekräftelse\b", r"\btack för din (?:beställning|order)\b", r"\btack för ditt köp\b",
        r"\bvi har (?:tagit emot|mottagit) din (?:beställning|order)\b",
        rf"\bdin (?:beställning|order){_n(r'nr\.?', 'nummer')} (?:är (?:bekräftad|mottagen)|har (?:tagits emot|bekräftats|mottagits))",
    ],
}
LANGUAGES = tuple(CONFIRMED_BY_LANGUAGE)
CONFIRMED = _rx(*(p for patterns in CONFIRMED_BY_LANGUAGE.values() for p in patterns))

# How far into an email the confirmation is looked for: it is what the email opens with. A long email
# that thanks for an order somewhere near its end is about something else.
OPENING = 500


def is_confirmation(subject: str | None, body: str | None) -> bool:
    """Does the shop say here that it got the order? `body` may start with the subject, as an email's text does."""
    subject = subject or ""
    return bool(CONFIRMED.search(subject) or CONFIRMED.search((body or "")[:len(subject) + OPENING]))


# ---------- orders that are not parcels ----------

NOT_A_PARCEL = _rx(
    # a trip, a room, a table
    r"\bflights?\b", r"\bairline", r"\bboarding\b", r"\bitinerar", r"\bhotel", r"\bhostel", r"\bcheck-?in\b", r"\bbooking\b",
    r"\breservation", r"\bcar (?:rental|hire)\b",
    r"טיסה", r"טיסת", r"מלון", r"צימר", r"הזמנת (?:מקום|שולחן|חדר)", r"שולחן ל", r"סועדים", r"השכרת רכב",
    r"\bbuchung", r"\breservierung", r"\bflug\b", r"\bréservation", r"\bvol\b", r"\bhôtel", r"\breserva\b", r"\bvuelo", r"\bprenotazione",
    r"\bvolo\b", r"бронирован", r"\bрейс", r"отел[ья]", r"бронюванн", r"готел", r"\brezervasyon", r"\buçuş", r"\botel\b", r"حجز", r"رحلة",
    r"فندق", r"बुकिंग", r"उड़ान", r"होटल", r"预订", r"預訂", r"机票", r"機票", r"酒店", r"航班", r"予約", r"航空券", r"ホテル", r"예약", r"항공", r"호텔",
    r"\breservering", r"\bvlucht", r"\brezerwacj", r"\bbokning", r"\bflyg\b",
    # a ticket, a show
    r"\be-?tickets?\b", r"\btickets? (?:for|to)\b", r"\byour tickets?\b", r"כרטיס(?:י)? (?:כניסה|טיסה)", r"כרטיסים ל", r"הופעה", r"הצגה",
    r"\beintrittskarte", r"\bbillets?\b", r"\bbiglietti?\b", r"билет", r"квит(?:ок|ки)", r"\bbilet", r"تذكرة", r"تذاكر", r"टिकट", r"门票", r"門票",
    r"チケット", r"티켓",
    # a meal: a restaurant, or a courier who comes within minutes
    r"\bwolt\b", r"\buber ?eats\b", r"\bdoordash\b", r"\bdeliveroo\b", r"\bjust ?eat\b", r"\bglovo\b", r"\bfoodpanda\b", r"\b10bis\b",
    r"\bgrubhub\b", r"\bpostmates\b", r"\binstacart\b", r"\bswiggy\b", r"\bzomato\b", r"\brappi\b", r"\bifood\b", r"\blieferando\b",
    r"\byemeksepeti\b", r"\btalabat\b", r"משלוחה",
    r"תן ביס", r"\brestaurant", r"\bpizza", r"\bburger", r"\bsushi\b", r"\bmeal\b", r"מסעד", r"פיצ[הר]", r"המבורגר", r"סושי", r"ארוחה", r"ארוחת",
    r"(?:\bin|within|תוך|בעוד|בתוך)\s(?:about\s|כ-?\s?)?\d{1,3}(?:\s?[-–]\s?\d{1,3})?\s?(?:min(?:ute)?s?\b|דקות|דק['׳]?)",
    # nothing to carry: a subscription, a licence, a download, a gift card, a place on the internet
    r"\bsubscri(?:ption|bed)\b", r"\blicen[cs]e key\b", r"\bdownload link\b", r"\bdigital download\b", r"\bgift ?card\b", r"\be-?gift\b",
    r"\bvoucher\b", r"\besim\b", r"\bdomain\b", r"\b(?:web ?)?hosting\b", r"\bvps\b", r"\btop-?up\b", r"\bdonation\b",
    r"\bgoogle play\b", r"\bapp store\b", r"\bitunes\b", r"\bsteam\b", r"\bplaystation\b", r"\bxbox\b", r"\bnintendo\b",
    r"מנוי", r"רישיון", r"הורדה דיגיטלית", r"שובר", r"גיפט ?קארד", r"דומיין", r"אחסון אתר", r"תרומ[הת]",
    r"\babonnement", r"\blizenz", r"\bgutschein", r"\bsuscripci[oó]n", r"\blicencia", r"\babbonamento", r"\blicenza", r"\bassinatura",
    r"\blicença", r"подписк", r"лицензи", r"підписк", r"ліцензі", r"\babonelik", r"\blisans\b", r"اشتراك", r"ترخيص", r"सदस्यता", r"订阅", r"訂閱",
    r"许可证", r"サブスクリプション", r"ライセンス", r"구독", r"라이선스", r"\bsubskrypcj", r"\blicencj", r"\bprenumeration", r"\blicens\b",
    # a ride, an appointment
    r"\btaxi\b", r"\bappointment\b", r"מונית", r"(?:קביעת|זימון) תור", r"\btermin\b", r"\brendez-vous\b",
    # not a new order: it asks what you thought of an old one, or says the order is off
    r"\breview\b", r"\brate (?:your|us)\b", r"\bfeedback\b", r"\bsurvey\b", r"חוות דעת", r"דרג[וי] את", r"\bסקר\b", r"\bbewertung", r"\bvotre avis\b",
    r"\bopini[oó]n\b", r"\brecensione", r"\bavalia[cç][aã]o", r"отзыв", r"відгук", r"\bdeğerlendir", r"تقييم", r"समीक्षा", r"评价", r"評價", r"レビュー", r"리뷰",
    r"\bcancel(?:l?ed|lation)\b", r"\brefund", r"בוטלה", r"ביטול (?:ה)?הזמנ", r"זיכוי", r"\bstorniert", r"\bannul", r"\bcancelad[oa]", r"\breembolso",
    r"\brimborso", r"отмен[её]н", r"возврат", r"скасован", r"\biptal\b", r"تم إلغاء", r"रद्द", r"已取消", r"キャンセル", r"취소",
)


# A meal, told by who sends it. A restaurant's own text message often says no more than "order 1234 received", and
# who sent it says the rest: a food app, or a name that says what is served. The words are looked for inside a name
# as well. An address has no spaces ("mayasburgers@..."), and the sender of a text message has room for eleven
# letters ("PIZZAROMA"). A few names only look like food: a town's people ("Hamburger Sparkasse"), "Pizzazz",
# "Sushil", and in Hebrew a company that distributes ("מפיצה").
_FOOD_APP = _rx(r"\bwolt\b", r"\buber ?eats\b", r"\bdoordash\b", r"\bdeliveroo\b", r"\bjust ?eat\b", r"\bglovo\b", r"\bfoodpanda\b",
                r"\b10bis\b", r"\btenbis\b", r"\bgrubhub\b", r"\bpostmates\b", r"\binstacart\b", r"\bswiggy\b", r"\bzomato\b", r"\brappi\b",
                r"\bifood\b", r"\blieferando\b", r"\byemeksepeti\b", r"\btalabat\b", r"משלוחה", r"תן ביס")
_SERVES = _rx(r"burgers", r"(?<![a-z])burger", r"pizza(?!zz)", r"pizzeria", r"sushi(?!l)", r"kebab", r"falafel", r"sha?w[ae]rma", r"hummus",
              r"steakhouse", r"trattoria", r"ristorante", r"restaurant", r"bistro",
              r"מסעד", r"(?<!מ)פיצ[הר]", r"בורגר", r"סושי", r"פלאפל", r"שו?וארמ")


def serves_meals(sender: str | None) -> bool:
    """Does the sender's own name say that it serves meals? "Wolt", "Maya's Burgers", "mayasburgers@...", "פיצה רומא"."""
    name = sender or ""
    return bool(_FOOD_APP.search(name) or _SERVES.search(name))


def is_not_a_parcel(subject: str | None, body: str | None = None, sender: str | None = None) -> bool:
    """A meal, a trip, a ticket, something to download, or a word about an old order. The sender's name counts too:
    a food app's receipt says "thank you for your order" like any shop's."""
    return serves_meals(sender) or bool(NOT_A_PARCEL.search(f"{sender or ''}\n{subject or ''}\n{(body or '')[:1500]}"))


# ---------- the order's number ----------

# The word for an order, as it stands right before the order's number.
_WORD = (r"orders?|purchase|(?:ה)?הזמנ(?:ה|תך|תכם)(?: שלך| שלכם)?|bestellung|auftrag|commande|pedido|ordine|encomenda|заказ[ае]?|замовлення"
         r"|sipariş(?:iniz)?|(?:ال)?طلب(?:ك|كم)?|ऑर्डर|आदेश|订单|訂單|(?:ご)?注文|주문|bestelling|zamówieni[ea]|beställning(?:en)?")
# What stands between that word and the number: "number", "no.", "#", "מס'", "n°".
_LABEL = (r"number|no\b\.?|nr\b\.?|num\b\.?|id\b|n[°º]|n\.º?|numéro|n[uú]mero|nummer|numarası|numaranız|numer|מספר|מס[׳’']?\.?|מזהה|номер"
          r"|番号|号码|号|编号|編號|번호|رقم|नंबर|संख्या|आईडी")
# The label as one word or one phrase of its own: "Bestellnummer", "numéro de commande", "订单号".
_NAMED = (r"bestell(?:nummer|nr\.?)|auftrags(?:nummer|nr\.?)|order(?:nummer|nr\.?)|bestel(?:nummer|nr\.?)|beställningsnummer"
          r"|numéro de (?:la |votre )?commande|n[°º] (?:de )?commande|n[uú]mero d[eo]l? (?:tu |su |seu |sua )?(?:pedido|encomenda)"
          r"|n\.?[º°] (?:de |do |da )?(?:pedido|encomenda)|numero (?:d['’]|dell['’]|di |del (?:tuo |suo )?)ordine|номер (?:вашего )?заказа"
          r"|номер (?:вашого )?замовлення|sipariş (?:no|numarası|numaranız)|رقم (?:ال)?طلب(?:ك|كم)?|(?:מספר|מס[׳’']?\.?) (?:ה)?הזמנה(?: שלך| שלכם)?"
          r"|[订訂][单單](?:号码|號碼|号|號|编号|編號)|(?:ご)?注文番号|주문\s?번호|numer (?:twojego |państwa )?zamówienia|ऑर्डर (?:नंबर|संख्या|आईडी|id)")
# "is", between the label and the number: "Your order number is: 1234", "注文番号は1234".
_IS = r"(?:(?:is|est|es|ist|lautet|è|é|to|är|הוא|היא)(?=[\s:：])|[は是为為는은이가])?"
_ANY = r"([A-Z0-9][A-Z0-9\-]{2,29})"

TEMU = re.compile(r"\b(PO-\d{3}-\d{10,20})\b")
# "order 73910005", "הזמנתך 73910005": no label, so only a number that is long enough to be nobody else's.
_BARE = re.compile(rf"(?:{_WORD})\s*[:：]?\s*{_ANY}", re.I)
# "order #1001", "order no. 1001", "Bestellnummer: 1001", "订单号：1001": the label says it is the order's number, however short.
_LABELLED = re.compile(rf"(?:(?:{_WORD})\s*(?:(?:{_LABEL})|[:：]?\s*[#№])|(?:{_NAMED}))\s*{_IS}\s*[:：]?\s*[#№]?\s*{_ANY}", re.I)


def is_strong(ref: str | None) -> bool:
    """Long enough to be this order's alone: six characters, five digits in a row. "1001" is every shop's."""
    return bool(ref) and len(ref) >= 6 and bool(re.search(r"\d{5}", ref))


def refs(text: str | None) -> list[str]:
    """The order numbers a text gives, the strong ones first. A short one ("#1001") counts only with its shop: see belongs()."""
    text = text or ""
    strong, weak = [], []
    for rx, labelled in ((TEMU, True), (_LABELLED, True), (_BARE, False)):
        for m in rx.finditer(text):
            ref = m.group(1).upper().strip("-")
            if is_strong(ref):
                if ref not in strong:
                    strong.append(ref)
            elif labelled and len(re.findall(r"\d", ref)) >= 3 and ref not in weak:
                weak.append(ref)
    return strong + [r for r in weak if r not in strong]


def strong_refs(text: str | None) -> list[str]:
    return [r for r in refs(text) if is_strong(r)]


def _squeeze(name: str | None) -> str:
    return re.sub(r"[\W_]+", "", name or "").lower()


def same_shop(a: str | None, b: str | None) -> bool:
    """ "MYSHOP" the sender of a message and "MyShop" the sender of an email are one shop."""
    a, b = _squeeze(a), _squeeze(b)
    return len(a) >= 3 and len(b) >= 3 and (a == b or a in b or b in a)


# The box an email comes from, when it is a box every shop has: it names nobody.
_ANY_SHOPS_BOX = {"orders", "order", "info", "noreply", "no-reply", "donotreply", "do-not-reply", "sales", "support", "service", "shop",
                  "store", "mail", "hello", "hi", "contact", "admin", "team", "news", "billing", "office", "help", "notifications",
                  "notification", "customerservice", "customercare"}
_ANY_SITES_END = {"co", "com", "org", "net", "ac", "gov", "edu", "ne", "or"}     # "lamp-house.co.uk": the shop is "lamp-house"


def names_of(sender: str | None) -> list[str]:
    """The names an email's sender goes by: the name it shows, the box it writes from, and its site's own name.

    A shop on a shared platform writes from "mayasburgers@shop-platform.example" and shows no name: the box is the
    shop. A sender with no address in it (the sender of a text message) goes by that name alone."""
    name, address = parseaddr(sender or "")
    if "@" not in address:
        return [n for n in [" ".join((sender or "").split())] if n]
    box, _, host = address.lower().partition("@")
    labels = [part for part in host.split(".") if part][:-1]
    if len(labels) > 1 and labels[-1] in _ANY_SITES_END:
        labels = labels[:-1]
    names = [name.strip(' "\''), "" if box in _ANY_SHOPS_BOX else box, labels[-1] if labels else ""]
    return [n for n in dict.fromkeys(names) if n]


def belongs(order_ref: str | None, shop: str | None, found: list[str], sender: str | None) -> bool:
    """Is a text that gives the order numbers `found`, from `sender`, about the order `order_ref` of `shop`?

    A long number is enough. A short one is every shop's ("#1001"), so the shop has to be the same too.
    """
    if not order_ref or order_ref not in found:
        return False
    return is_strong(order_ref) or same_shop(shop, sender)


# ---------- where the shop is ----------

# An address: what stands after "@" in who sent an email, or the host of a link in a message.
_HOST = re.compile(r"(@)?((?:[a-z0-9-]+\.)+[a-z]{2,})(?![\w-])", re.I)
_ENDING = {"GB": "uk"}       # a country's own ending is its code in small letters, with this one exception


def country_of(homes, *, sender: str | None = None, text: str | None = None) -> str | None:
    """The reader's own country, when the shop's address ends with that country's ending (".il", ".de", ".uk").

    A shop at such an address sells inside the country, and what it sends meets no customs. `sender` is who
    sent an email: the address after "@" counts. `text` is a message: the links in it count, and an email
    address in it does not, because that one is the buyer's own. None says nothing either way: a shop
    inside the country may well live at ".com".
    """
    hosts = [m.group(2).lower() for m in _HOST.finditer(sender or "") if m.group(1)]
    hosts += [m.group(2).lower() for m in _HOST.finditer(text or "") if not m.group(1)]
    for code in homes or ():
        ending = "." + _ENDING.get(code.upper(), code.lower())
        if any(h.endswith(ending) for h in hosts):
            return code.upper()
    return None


# ---------- when ----------

FRESH_DAYS = 7      # an order starts a package only while it is new: an old one has arrived long ago, or never will


def is_fresh(when: str | None, now: datetime | None = None) -> bool:
    """Was this said in the last few days? A text with no time is taken as said now."""
    if not when:
        return True
    try:
        at = datetime.fromisoformat(when)
    except ValueError:
        return True
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    return (now or datetime.now(timezone.utc)) - at <= timedelta(days=FRESH_DAYS)


# Words Gmail is asked for, so that an order's email is read at all: the word for an order, in each language.
# Gmail looks for whole words, and Hebrew joins "the", "to" and "and" to a word: each form is a word of its own.
MAIL_WORDS = ["order", "purchase", "הזמנה", "ההזמנה", "להזמנה", "הזמנת", "הזמנתך", "להזמנתך", "והזמנתך", "הזמנתכם", "bestellung", "bestellbestätigung", "commande", "pedido", "ordine",
              "encomenda", "заказ", "заказа", "замовлення", "sipariş", "siparişiniz", "طلبك", "الطلب", "ऑर्डर", "订单", "訂單", "注文", "주문",
              "bestelling", "zamówienie", "zamówienia", "beställning"]
