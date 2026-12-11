"""Requests to pay tax or fees: what counts as one, and how scams are kept out (server/payments.py).

Every number here is made up. The scam texts are ones the press reported, retyped.
"""
import os
import tempfile
from datetime import datetime, timezone
from urllib.parse import urlsplit

os.environ.setdefault("PARCELHUB_DATA", tempfile.mkdtemp())

from fastapi.testclient import TestClient  # noqa: E402

from server import db, email_tracking, gmail, inbox, payments, paywords, phases, settings, tracker  # noqa: E402
from server import statuses as S  # noqa: E402
from server.detect import find_tracking_numbers, guess_carrier  # noqa: E402
from server.main import app, ensure_setup_code  # noqa: E402

NOW = "2026-12-09T10:00:00+00:00"


def owner() -> TestClient:
    c = TestClient(app)
    if c.get("/api/status").json()["setup_needed"]:
        c.post("/api/setup", json={"code": ensure_setup_code(), "password": "secret1"})
    c.post("/api/login", json={"password": "secret1"})
    return c


def sms(text: str, when: str = NOW, sender: str = "IsraelPost") -> dict:
    return inbox.handle(source="sms", app=None, sender=sender, text=text, when=when)


def _package(number: str) -> int:
    pkg, _ = tracker.add_package(number, source="manual")
    return pkg["id"]


# ---------- what a message says ----------

ASKS = [  # (text, the sum it names)
    ("דואר ישראל: דבר דואר RR123456785IL ממתין לתשלום מיסים בסך 116.98 ₪. לתשלום: https://israelpost.co.il/pay", "₪116.98"),
    ("חבילה שלך עצר במכס, אתה צריך לשלם 6₪ לשחרר isrilpost.co/il", "₪6"),
    ("החבילה שלך: EE123456785IL מוכן לאיסוף, אנא לחץ על הקישור והשלם את התשלום http://israelpost.co.il.p5s.net", None),
    ("Your parcel RR123456785IL is held at customs. Import duty of $12.50 is due. Pay here: https://israelposta.com/track", "$12.50"),
    ("Payment required: customs charges 45.00 ILS for LP00123456789012", "₪45.00"),
    ("לא ניתן היה לשלוח את החבילה שלך עקב אי תשלום של דמי המשלוח בעלות של 6.21 שקלים bit.ly/3xYz", "₪6.21"),
    ("החבילה שלך ממתינה למשלוח, עלינו לאשר את התשלום http://il-post.delivery-check.com", None),
    ("Your package is on hold due to an unpaid customs fee of $1.99. Update: http://redelivery-now.top", "$1.99"),
    ("Held by customs - payment of duties and taxes is required", None),
    ("DHL Express: Import duties & taxes of ILS 85.00 are due for shipment 1234567890. Pay online: https://dhl.com/pay", "₪85.00"),
    ("פריט RR123456785IL ממתין ביחידת המכס. לשחרורו יש להסדיר תשלום מסים בקישור: https://mypost.israelpost.co.il/x", None),
    ("נא להסדיר את התשלום בסך 35 ₪ עבור דמי טיפול ומכס", "₪35"),
    ("עליך לשלם מס קנייה ומע\"מ בסך 212.40 ש\"ח לפני שחרור החבילה", "₪212.40"),
    ("Awaiting payment of import duties (ILS 88.00) for parcel RR123456785IL", "₪88.00"),
    ("השליח בדרך אליך. לתשלום במזומן לשליח: 45 ₪", "₪45"),
    ("המשלוח שלך ממתין לתשלום דמי מכס", None),
    ("A small fee of 0.99 EUR is required to deliver your parcel: https://evil.example/x", "€0.99"),
    # a payment that has not happened is named in words that also mean "paid"
    ("דבר דואר RR123456785IL ממתין במכס. התשלום טרם שולם. לתשלום: https://israelpost.co.il/pay", None),
    ("החבילה RR123456785IL תוחזר לשולח אם המכס לא ישולם תוך 48 שעות. יש לשלם 6.21 ₪", "₪6.21"),
    ("המשלוח שלך לא שולם. לאישור התשלום לחצו כאן: https://isrilpost.co/il", None),
    ("לאישור התשלום והמשך המשלוח: https://bit.ly/3abc", None),
    ("החבילה לא תימסר ללא תשלום המכס. לתשלום: https://bit.ly/3abc", None),
    ("החבילה לא תשוחרר עד לתשלום המכס בסך 6 ₪ https://evil.example/x", "₪6"),
    ("Your parcel will be released once payment is received. Pay the duty of $3.10 now: https://ups-fees.example/x", "$3.10"),
    ("Your parcel RR123456785IL will be returned unless payment is completed within 48 hours: https://post-il.example", None),
    ("No payment was received for your parcel. Pay now: https://evil.example/pay", None),
    ("Payment has not been received for the customs charges on LP00123456789012", None),
    ("Your payment was received, but an extra customs fee of $2.50 is due. Pay here: https://israelposta.com", "$2.50"),
    ("After payment is confirmed your package ships. Outstanding customs fee: 12 EUR, pay at https://dhl-pay.example", "€12"),
    ("Your parcel cannot be released until the customs fee is settled: https://evil.example/x", None),
]
PAID = [  # receipts: they say it was paid, whatever nouns they carry
    "בוצע תשלום למשלוח שמספרו RR123456785IL הפריט שולם",
    "תודה על התשלום, ההזמנה אושרה",
    "אישור תשלום מיסים עבור דבר דואר RR123456785IL. התשלום התקבל בהצלחה. אסמכתא לתשלום: 123456",
    "תשלומך בסך 116.98 ₪ עבור דמי טיפול ומיסים לדבר דואר RR123456785IL התקבל. תודה",
    "קבלה על תשלום מכס: שולם 55 ₪ עבור RR123456785IL",
    "אישור עסקה - הזמנה. מספר הזמנה: 1234567. עבור: הפניית משלוח ליעד נבחר. סה\"כ הזמנה: ₪16.50. ברקוד RS1234567890Y. בברכה, דואר ישראל",
    "Payment received: $12.50 customs duty for RR123456785IL. Thank you for your payment.",
    "Your duties and taxes have been paid. Your parcel is on its way.",
    "Thank you. The customs payment was successful. Receipt no. 5521",
]
NEITHER = [
    "החבילה שוחררה מהמכס ללא תשלום ותימסר בקרוב",
    "החבילה שוחררה מהמכס ללא צורך בתשלום",
    "המשלוח פטור ממכס ויימסר מחר",
    "Your order has shipped. Free shipping, no customs fees are due.",
    "No customs fees are due for your parcel LP00123456789012",
    "Nothing to pay: your parcel is exempt from import tax",
    "החבילה שלך הגיעה ללוקר. קוד: 1234",
    "החבילה הגיעה לסניף. ניתן לאסוף עם תעודה מזהה",
    "Your parcel is out for delivery today",
    "Pay attention: your parcel arrived. Track: https://example.com/t",
    "Pickup at the locker. Apple Pay and Google Pay accepted at the counter. https://locker.example/x",
    "The total paid was $20. Tracking: LP00123456789012",
    "Your order total was $40.00 including tax. Tracking: LP00123456789012",
    "שלום, חבילה מספר LP00987654321098 נמצאת בדרך אליך ותימסר היום",
    "Customs clearance completed",
    "הגיע למכס",
    # ordinary messages from couriers and shops that use the same words
    "דואר ישראל: דבר דואר RR123456785IL ממתין לך בסניף הדואר עד לתאריך 20/12. שעות פעילות באתר https://israelpost.co.il",
    "דואר ישראל: לתיאום מסירה עד הבית בתשלום של 17.90 ₪ לחץ: https://israelpost.co.il/x",
    "Temu: Your order is out for delivery. Pay nothing extra on delivery. Track: https://temu.com/t",
    "Shipping charges of $5 were included in your order. Track: https://shop.example/t",
    "Pay later with Klarna - your order has shipped https://shop.example",
    # "due" and "pay" in their other meanings, and things that only might be
    "Your parcel is due to arrive tomorrow. Track: https://track.example/t",
    "Delivery is due on Monday between 8 and 12",
    "ייתכן שתידרש לשלם מסי יבוא בעת קבלת החבילה",
    "You may need to pay customs duties when your parcel arrives",
    "If customs fees are due, the carrier will contact you",
    # an invoice the post sends after a payment says nothing either way
    "Tax Invoice RS1234567890Y - מספר מעקב דואר ישראל. לקוח/ה יקר/ה, למייל זה מצורפת חשבונית מס עבור שטר מטען RS1234567890Y",
    # a scam that asks for no money: it is caught by its link, not by its words (see the links below)
    "IL-POST: כתובת החבילה שלך שגויה, אנא אשר את הכתובת https://il-post.example/x",
]
# Long texts, read the exact way: (text, does it ask)
EMAILS = [
    ("Your order has shipped! Tracking number: LP00123456789012. Order total: $40.00 (tax $3.20, shipping fee $2.00). "
     "Buy now, pay later with Klarna. Import duties and taxes may apply and are the buyer's responsibility. "
     "You may need to pay customs fees on delivery. Track your parcel: https://shop.example/track", False),
    ("Thanks for your order. How to pay customs fees: see our help center https://shop.example/help. Tracking: LP00123456789012", False),
    ("Payment method: Visa. Thank you for your payment. Your order LP00123456789012 is on its way. Pay with points next time!", False),
    ("Your package has shipped. Shipping fee: $3.99. Amount due: $0.00. Pay securely at checkout next time.", False),
    ("Your order has shipped. Tracking number: LP00123456789012. Order total: $40.00. Import duties are due upon delivery and are "
     "not included in the price. Questions? Visit https://shop.example/help", False),
    ("דרישת תשלום מיסים\nשלום רב,\nדבר דואר RR123456785IL הגיע לישראל. הפריט ממתין לתשלום מיסים בסך 55 ₪.\n"
     "לתשלום: https://israelpost.co.il/pay\nבברכה, דואר ישראל", True),
    ("DHL Express\nImport duties & taxes of ILS 85.00 are due for shipment 1234567890.\nPay online: https://dhl.com/pay", True),
    ("Delivery problem\nYour parcel RR123456785IL is held at customs. Pay the fee of $2.99 here: https://israelposta.com/pay", True),
]


def test_a_request_to_pay_is_told_from_everything_else():
    for text, sum_ in ASKS:
        assert payments.is_request(text) and not payments.is_paid_notice(text), text
        assert payments.amount(text) == sum_, text
        # a message whose link imitates an official site is a kind of its own, named as what it is
        assert phases.kind_of("💬 " + text) == (phases.SCAM if payments.is_imitation(text) else phases.PAYMENT), text
    for text in PAID:
        assert payments.is_paid_notice(text) and not payments.is_request(text), text
        assert phases.kind_of("💬 " + text) == phases.PAID, text
    for text in NEITHER:
        assert not payments.is_request(text) and not payments.is_paid_notice(text), text
        assert phases.kind_of("💬 " + text) not in (phases.PAYMENT, phases.PAID, phases.SCAM), text


def test_a_long_text_has_to_name_tax_or_customs_where_it_asks():
    for text, asks in EMAILS:
        assert payments.is_request(text, exact=True) == asks, text


def test_other_steps_keep_their_meaning():
    assert phases.kind_of(phases.PAID_MARK) == phases.PAID                       # "I've paid" in the app
    assert phases.kind_of("✉ Your payment was received. Thank you") == phases.PAID
    assert phases.kind_of("Delivered. COD was paid", S.DELIVERED) == phases.HOME  # a carrier's own step keeps its meaning
    assert phases.kind_of("Awaiting payment of duties & taxes by receiver") == phases.PAYMENT   # and can ask, too
    assert phases.kind_of("Payment of charges - Item being held, addressee being notified", S.CUSTOMS) == phases.PAYMENT
    assert phases.phase_of_kind(phases.PAID) == phases.PAYMENT == phases.phase_of_kind(phases.PAYMENT)
    assert phases.phase_of_kind(phases.SCAM) == phases.PROBLEM


# ---------- links ----------

LINKS = [  # (as written in a message, verdict, whose site it is or imitates)
    ("https://israelpost.co.il/x", "official", "israel_post"),
    ("https://mypost.israelpost.co.il/pay?x=1", "official", "israel_post"),
    ("see israelpost.co.il now", "official", "israel_post"),
    ("https://doar.israelpost.co.il/deliverytracking", "official", "israel_post"),
    ("https://www.gov.il/he/service/cargo-id", "official", "israel_tax"),
    ("isrilpost.co", "fake", "israel_post"),                                # two letters changed (reported)
    ("https://isrialpost.co.il", "fake", "israel_post"),                    # two letters swapped (reported)
    ("israelposta.com", "fake", "israel_post"),                             # a letter added
    ("http://israelpost.co.il.p5s.net", "fake", "israel_post"),             # the real name as the start of another host (reported)
    ("https://israelpost.paliet.top/il", "fake", "israel_post"),            # the name alone, under another site (reported)
    ("https://israel-post.il-delivery.com/pay", "fake", "israel_post"),
    ("https://isrial-post.com/pay", "fake", "israel_post"),
    ("https://israelpost.co.il@evil.example/x", "fake", "israel_post"),     # the real name before an "@"
    ("http://іsraelpost.co.il/a", "fake", "israel_post"),                   # a Cyrillic "і"
    ("http://xn--sraelpost-m2a.co.il/", "fake", "israel_post"),             # the same, written the way it travels
    ("https://gov.il.tax-pay.info/", "fake", "israel_tax"),
    ("https://govil-payments.com", "fake", "israel_tax"),
    ("my-gov-il.co/x", "fake", "israel_tax"),
    ("https://gov.il@evil.example/x", "fake", "israel_tax"),
    # other countries' post offices, couriers and customs
    ("https://www.royalmail.com/receiving-mail/pay-a-fee", "official", "royal_mail"),
    ("https://www.laposte.fr/frais-droits-douane", "official", "la_poste"),
    ("https://www.dhl.de/de/privatkunden.html", "official", "deutsche_post"),
    ("https://www.gov.uk/goods-sent-from-abroad", "official", "gov_uk"),
    ("https://delivery.dhl.com/x", "official", "dhl"),
    ("https://royalmail-redelivery-fee.com/pay", "fake", "royal_mail"),
    ("https://royal-mail.parcel-fee.top", "fake", "royal_mail"),
    ("http://usps.redelivery-notice.top/us", "fake", "usps"),
    ("https://uspsparcel-fee.com", "fake", "usps"),
    ("https://dhl-express.delivery-pay.info", "fake", "dhl"),
    ("https://la-poste.colis-frais.com", "fake", "la_poste"),
    ("https://post-at.zustellung.info", "fake", "post_at"),
    ("https://gov-uk.customs-payment.com", "fake", "gov_uk"),
    ("https://anpost.customs-charge.info/ie", "fake", "an_post"),
    # a post office the UPU lists and ParcelHub has not checked: said so, and never called an imitation
    ("https://www.correos.cl/seguimiento", "listed", None),
    ("https://www.singpost.com/track", "listed", None),
    ("bit.ly/abc", "unknown", None),
    ("usa.gov", "unknown", None),
    ("https://www.ptt.cc/bbs/index.html", "unknown", None),                  # "ptt" alone is not the Turkish post
    ("https://sign-ups.example/track", "unknown", None),                     # nor is "ups" inside another word's part
    ("https://www.washingtonpost.com/x", "unknown", None),
    # a name that stands alone is not called an imitation: companies hold their name in many countries
    ("https://www.dhl.fr/fr/particuliers.html", "unknown", None),
    ("https://www.dhl.co.uk/en/home.html", "unknown", None),
    ("https://track.bpost.cloud/btr/web", "official", "bpost"),             # bpost's own address sends people there
    ("https://mydhl.express.dhl/il/he/home.html", "official", "dhl"),        # the ending ".dhl" is DHL's own
    ("https://www.parcelforce.com/track-trace", "official", "royal_mail"),
    ("https://careers.royalmailgroup.com", "official", "royal_mail"),
    ("https://www.ems.post/en", "listed", None),                             # the UPU's own ending, for postal services only
    ("https://www.emiratespost.ae/", "listed", None),
    ("https://www.colissimo.fr/", "unknown", None),
    ("https://www.correos.com/", "unknown", None),
    ("https://www.royalmail.co.uk/", "unknown", None),
    ("https://postat.com", "unknown", None),
    ("https://usps.com.usps.top/x", "fake", "usps"),                         # ...but not when it is also put in front
    ("https://roya1mail.com", "fake", "royal_mail"),                         # nor when a digit stands in for a letter
    # honest addresses that are only close to a name, or carry it inside another word
    ("https://ruspost.eu", "unknown", None),
    ("https://postal.ninja/en", "unknown", None),
    ("https://www.swissport.com", "unknown", None),
    ("https://hauspost.de", "unknown", None),
    ("https://webpost.com", "unknown", None),
    ("https://www.lapostemobile.fr", "unknown", None),
    ("https://www.correosexpress.com", "unknown", None),
    ("https://www.postech.ac.kr", "unknown", None),
    ("https://japanpost-delivery.com", "fake", "japan_post"),                # "anpost" is in it, and it is not An Post that is meant
    ("https://correos-de-mexico.pago.com", "fake", "correos_mx"),            # the name written in full, not Spain's "correos"
    ("https://govuk-verify.com", "fake", "gov_uk"),
    ("http://192.168.1.5/pay", "unknown", None),
    ("https://il-post.delivery-check.com", "unknown", None),
    # Only the host is judged. Honest sites write the post's name after it, and so can anyone.
    ("https://www.17track.net/en/carriers/israel-post", "unknown", None),
    ("https://parcelsapp.com/en/carriers/israelpost", "unknown", None),
    ("https://evil.example/israelpost.co.il/pay", "unknown", None),
    ("https://blogpost.israel-news.example/a", "unknown", None),
]
NOT_LINKS = ["invoice.pdf", "arrived.Please check", "Dr.Cohen", "RR123456785IL", "ID_AMILUT@postil.com", "סה\"כ 12.50 ₪"]


def test_every_link_gets_a_verdict_and_only_listed_sites_are_official():
    for text, verdict, payee in LINKS:
        found = payments.links(text)
        assert len(found) == 1, text
        assert (found[0]["verdict"], found[0]["payee"]) == (verdict, payee), (text, found)
        assert (found[0]["real"] is not None) == (verdict == "fake"), text
        if verdict == "listed":
            assert payments.upu_lists(found[0]["host"]) and not payments.owner_of(found[0]["host"]), text
    # An email's step is made with its addresses, whatever their verdict.
    assert "correos.cl" in payments.told("Aviso de aduana", "Debe pagar 5,00 € de tasas de aduana: https://www.correos.cl/pago")
    for text in NOT_LINKS:
        assert payments.links(text) == [], text
    assert payments.only_official("לתשלום: https://israelpost.co.il/pay")
    assert not payments.only_official("https://israelpost.co.il/pay or bit.ly/x") and not payments.only_official("no link here")


def test_official_sites_are_exact():
    assert payments.owner_of("israelpost.co.il").id == "israel_post"
    assert payments.owner_of("x.y.israelpost.co.il").id == "israel_post"
    for host in ("israelpost.co.il.evil.com", "notisraelpost.co.il", "israelpost.co", "israelpost.co.il.", "gov.il.evil.com", ""):
        assert payments.owner_of(host) is None, host


def test_the_list_of_payees_is_sound():
    ids = [p.id for p in payments.PAYEES]
    assert len(ids) == len(set(ids)) and len(payments.COUNTRIES) >= 29
    for p in payments.PAYEES:
        assert p.kind in ("post", "customs", "courier") and p.names.get("en") and p.domains, p.id
        assert (p.country is None) == (p.kind == "courier"), p.id
        for url in (p.site_url, p.pay_url, p.check_url):
            if url:
                parts = urlsplit(url)
                assert parts.scheme == "https" and not parts.query and "@" not in parts.netloc, url
                assert payments.owner_of(parts.hostname) is p, url     # it sends people only to its own site
        assert p.site_url, p.id                                       # there is always an official place to go
        for name in p.brands + p.marks + p.generic:
            assert name == payments._skeleton(name), name
        assert all(len(b) >= 4 for b in p.brands), p.id               # a shorter name is found inside honest words
        for d in p.domains:                                           # none of its own addresses reads as an imitation of another
            host = d if "." in d else "www.name." + d                 # an ending of its own, such as ".dhl"
            assert payments.links("https://" + host + "/")[0]["verdict"] == "official", d
    assert len({p.country for p in payments.PAYEES if p.kind == "post"}) == len([p for p in payments.PAYEES if p.kind == "post"])
    # No address the UPU lists is ever called an imitation.
    for host in payments.UPU_HOSTS:
        assert payments.links("https://www." + host + "/")[0]["verdict"] in ("official", "listed"), host


# ---------- other languages ----------

SAMPLES = [  # (language, text, what it is, the sum it names)
    ("es", "Correos: su paquete RR123456785ES está retenido en aduanas. Debe pagar 12,50 € de tasas de importación: https://envio-paquete.example/pago", "ask", "€12.50"),
    ("es", "Su envío está pendiente de pago de los impuestos de aduana. Importe a pagar: 8,90 EUR", "ask", "€8.90"),
    ("es", "Hemos recibido su pago de 12,50 €. Gracias por su pago.", "paid", "€12.50"),
    ("es", "Su paquete ha sido entregado sin coste adicional.", "none", None),
    ("es", "Puede que tenga que pagar aranceles al recibir el paquete.", "none", None),
    ("pt", "Correios: objeto aguardando pagamento. Tributos a pagar: R$ 92,20. Acesse Minhas Importações.", "ask", "R$92.20"),
    ("pt", "A sua encomenda aguarda desalfandegamento. Pague as taxas aduaneiras de 6,15 € em https://entrega-encomenda.example/pt", "ask", "€6.15"),
    ("pt", "Pagamento confirmado. Obrigado pelo seu pagamento.", "paid", None),
    ("pt", "A sua encomenda foi entregue sem custos adicionais.", "none", None),
    ("pt", "Poderá ter de pagar taxas aduaneiras na entrega da sua encomenda.", "none", None),
    ("fr", "Votre colis est en attente de paiement des droits et taxes de douane (8,00 €). Payez en ligne : https://laposte.fr/frais-droits-douane", "ask", "€8.00"),
    ("fr", "Colissimo : des frais de douane de 12,40 € restent à régler pour votre colis 6A12345678901.", "ask", "€12.40"),
    ("fr", "Votre paiement a bien été reçu. Merci pour votre paiement.", "paid", None),
    ("fr", "Votre colis sera livré demain sans frais supplémentaires.", "none", None),
    ("fr", "Des droits de douane peuvent être à payer à la livraison de votre colis.", "none", None),
    ("de", "Für Ihre Sendung sind Einfuhrabgaben in Höhe von 14,28 € fällig. Bitte zahlen Sie online: https://www.dhl.de/zoll", "ask", "€14.28"),
    ("de", "Ihre Sendung wartet auf Zahlung der Zollgebühren (6,00 EUR).", "ask", "€6.00"),
    ("de", "Ihre Zahlung ist eingegangen. Vielen Dank für Ihre Zahlung.", "paid", None),
    ("de", "Ihr Paket wird morgen zugestellt. Es fallen keine Zollgebühren an.", "none", None),
    ("de", "Für Sendungen aus Nicht-EU-Ländern können Einfuhrabgaben anfallen, die Sie bezahlen müssen.", "none", None),
    ("it", "Il tuo pacco è in attesa di pagamento degli oneri doganali di 9,50 €. Paga su https://consegna-pacco.example/dogana", "ask", "€9.50"),
    ("it", "Per la consegna del pacco è necessario pagare i dazi doganali: importo dovuto 15,00 EUR.", "ask", "€15.00"),
    ("it", "Il pagamento è andato a buon fine. Grazie per il tuo pagamento.", "paid", None),
    ("it", "Il pacco sarà consegnato domani senza costi aggiuntivi.", "none", None),
    ("it", "Per il tuo pacco potrebbero essere dovuti oneri doganali alla consegna.", "none", None),
    ("tr", "Gönderiniz için 150,00 TL gümrük vergisi ödemeniz gerekmektedir. Ödeme yapın: https://kargo-teslim.example/odeme", "ask", "₺150.00"),
    ("tr", "Gönderiniz gümrükte bekliyor. Gümrük vergisi ödenmedi.", "ask", None),
    ("tr", "Ödemeniz alınmıştır. Ödemeniz için teşekkür ederiz.", "paid", None),
    ("tr", "Gönderiniz yarın teslim edilecek ve herhangi bir ücret alınmayacaktır.", "none", None),
    ("tr", "Yurt dışı gönderiler için gümrük vergisi çıkabilir.", "none", None),
    ("ru", "Почта России: посылка RA123456785RU ожидает оплаты таможенной пошлины 1 500 руб. Оплатите на сайте pochta.ru", "ask", "₽1500"),
    ("ru", "Требуется оплата таможенного сбора: сумма к оплате 850 руб.", "ask", "₽850"),
    ("ru", "Оплата получена. Спасибо за оплату.", "paid", None),
    ("ru", "Посылка будет доставлена завтра. Оплата не требуется.", "none", None),
    ("ru", "При получении может потребоваться оплата таможенной пошлины.", "none", None),
    ("uk", "Укрпошта: посилка очікує на сплату митних платежів 320 грн. Сплатити: https://ukrposhta.ua/pay", "ask", "₴320"),
    ("uk", "Необхідно сплатити мито та ПДВ: сума до сплати 1 250 грн.", "ask", "₴1250"),
    ("uk", "Оплату отримано. Дякуємо за оплату.", "paid", None),
    ("uk", "Посилку буде доставлено завтра без оплати мита.", "none", None),
    ("uk", "Якщо вартість перевищує 150 євро, може нараховуватися мито.", "none", None),
    ("ar", "شحنتك بانتظار الدفع. يرجى سداد الرسوم الجمركية 35 AED عبر الرابط https://shipment-fees.example/pay", "ask", "AED 35"),
    ("ar", "لم يتم دفع الرسوم الجمركية لشحنتك. المبلغ المستحق 120 EGP", "ask", "EGP 120"),
    ("ar", "تم استلام الدفع بنجاح. شكرا لك على الدفع.", "paid", None),
    ("ar", "سيتم توصيل شحنتك غدا بدون رسوم إضافية.", "none", None),
    ("ar", "قد تطبق رسوم جمركية عند استلام الشحنة.", "none", None),
    ("hi", "इंडिया पोस्ट: आपके पार्सल पर सीमा शुल्क ₹450 बकाया है। कृपया भुगतान करें।", "ask", "₹450"),
    ("hi", "भुगतान प्राप्त हुआ। भुगतान के लिए धन्यवाद।", "paid", None),
    ("hi", "आपका पार्सल कल पहुँचेगा। कोई शुल्क नहीं।", "none", None),
    ("zh", "中国邮政：您的包裹需缴纳关税50元，请尽快支付。", "ask", "¥50"),
    ("zh", "您的邮件尚未缴纳税款，待缴金额128元。", "ask", "¥128"),
    ("zh", "您已成功支付关税，感谢您的付款。", "paid", None),
    ("zh", "您的包裹明日送达，无需支付任何费用。", "none", None),
    ("zh", "进口包裹可能需要缴纳关税。", "none", None),
    ("ja", "日本郵便：お荷物に関税3,000円のお支払いが必要です。", "ask", "¥3000"),
    ("ja", "関税が未払いです。お支払いをお願いします。", "ask", None),
    ("ja", "お支払いが完了しました。お支払いありがとうございます。", "paid", None),
    ("ja", "お荷物は明日配達します。お支払いは不要です。", "none", None),
    ("ja", "輸入品には関税がかかる場合があります。", "none", None),
    ("ko", "우체국: 고객님의 소포에 관세 15,000원이 부과되었습니다. 납부해 주세요.", "ask", "₩15000"),
    ("ko", "관세가 미납되었습니다. 결제가 필요합니다.", "ask", None),
    ("ko", "결제가 완료되었습니다. 납부해 주셔서 감사합니다.", "paid", None),
    ("ko", "소포는 내일 배송됩니다. 추가 요금은 없습니다.", "none", None),
    ("ko", "수입 물품에는 관세가 부과될 수 있습니다.", "none", None),
    # read, though the app is not in these languages
    ("nl", "PostNL: voor uw pakket 3SABCD1234567 moet u nog € 12,45 inklaringskosten betalen. Betaal via https://www.postnl.nl/ontvangen", "ask", "€12.45"),
    ("nl", "Uw pakket wacht op betaling van invoerrechten en btw: openstaand bedrag 8,90 EUR.", "ask", "€8.90"),
    ("nl", "Uw betaling is ontvangen. Bedankt voor uw betaling.", "paid", None),
    ("nl", "Uw pakket wordt morgen bezorgd. Er zijn geen inklaringskosten.", "none", None),
    ("nl", "Voor pakketten van buiten de EU kunnen invoerrechten en btw gelden.", "none", None),
    ("pl", "Poczta Polska: przesyłka CP900000055PL oczekuje na opłatę należności celnych 45,00 zł. Zapłać online: https://www.poczta-polska.pl/oplata", "ask", "zł 45.00"),
    ("pl", "Twoja paczka została zatrzymana w urzędzie celnym. Do zapłaty: cło i VAT 23,50 PLN.", "ask", "zł 23.50"),
    ("pl", "Płatność została zaksięgowana. Dziękujemy za wpłatę.", "paid", None),
    ("pl", "Twoja paczka zostanie doręczona jutro bez dodatkowych opłat.", "none", None),
    ("pl", "Przy odbiorze może być naliczone cło.", "none", None),
    ("sv", "PostNord: ditt paket har anlänt. Du behöver betala moms och avgift på 149 SEK: https://www.postnord.se/betala", "ask", "SEK 149"),
    ("sv", "Tullavgift på 75,00 SEK är obetald för din försändelse.", "ask", "SEK 75.00"),
    ("sv", "Betalningen har mottagits. Tack för din betalning.", "paid", None),
    ("sv", "Ditt paket levereras i morgon. Ingen avgift tillkommer.", "none", None),
    ("sv", "Tull och moms kan tillkomma på varor från länder utanför EU.", "none", None),
]


def test_requests_are_read_in_every_language_of_the_app():
    assert set(paywords.LANGS) == {"en", "he"} | {lang for lang, *_ in SAMPLES} and len(paywords.LANGS) == 18   # the app's 15, and nl, pl, sv
    for lang, text, what, sum_ in SAMPLES:
        assert paywords.lang_of(text) == lang, text
        got = "ask" if payments.is_request(text) else "paid" if payments.is_paid_notice(text) else "none"
        assert (got, payments.amount(text)) == (what, sum_), text
    assert paywords.lang_of("Your parcel is held at customs") == "en" and paywords.lang_of("דבר דואר ממתין לך") == "he"
    assert paywords.lang_of("12345") == "en"                          # nothing to go by


def test_sums_are_read_however_they_are_written():
    for text, sum_ in (("1.200,50 €", "€1200.50"), ("USD 1,250.00", "$1250.00"), ("¥3,000", "¥3000"), ("12,5 EUR", "€12.5"),
                       ("12.50 zł", "zł 12.50"), ("CHF 23.40", "CHF 23.40"), ("LP00512345678901 5 ₪", "₪5"), ("no sum here", None)):
        assert payments.amount(text) == sum_, text


def test_the_post_office_and_customs_of_the_readers_country_are_offered():
    steps = lambda text: [{"time": NOW, "description": "💬 " + text, "kind": phases.kind_of("💬 " + text), "carrier": "SMS · Post"}]  # noqa: E731
    pay = lambda text, **kw: payments.summary(steps(text), carrier=kw.pop("carrier", None), delivered_at=None, **kw)                   # noqa: E731

    uk = pay("Royal Mail: a customs charge of £12.50 is due on your parcel RR123456785GB. Pay: https://www.royalmail.com/receiving-mail/pay-a-fee")
    assert (uk["payee"]["id"], uk["checker"]["id"], uk["verdict"], uk["amount"]) == ("royal_mail", "gov_uk", "ok", "£12.50")
    assert uk["payee"]["pay_url"] == "https://www.royalmail.com/receiving-mail/pay-a-fee"

    # A name that several countries use: the reader's own country decides, and so does the name written in full.
    asks = "Correos: debe pagar 12,50 € de tasas de aduanas por su paquete."
    assert pay(asks)["payee"]["id"] == "correos_es" and pay(asks, country="ES")["checker"]["id"] == "es_aeat"
    assert pay(asks.replace("Correos", "Correos de México"), country="ES")["payee"]["id"] == "correos_mx"

    # Nobody is named: the country's customs is offered for checking, and no place to pay is guessed.
    quiet = pay("Für Ihre Sendung sind Einfuhrabgaben in Höhe von 14,28 € fällig.", country="DE")
    assert (quiet["payee"], quiet["checker"]["id"]) == (None, "de_zoll")
    assert pay("Für Ihre Sendung sind Einfuhrabgaben in Höhe von 14,28 € fällig.")["checker"] is None
    # The package's own carrier tells who to pay, and a language of one country tells where the reader is.
    assert pay("Für Ihre Sendung sind Einfuhrabgaben in Höhe von 14,28 € fällig.", carrier="Deutsche Post", country="DE")["payee"]["id"] == "deutsche_post"
    assert pay("関税が未払いです。お支払いをお願いします。")["payee"] is None and pay("郵便局：関税が未払いです。お支払いをお願いします。")["payee"]["id"] == "japan_post"

    # A payee with no page that takes the payment still has its own site to go to.
    de = pay("Deutsche Post: Für Ihre Sendung sind Einfuhrabgaben in Höhe von 14,28 € fällig.")
    assert de["payee"]["pay_url"] is None and de["payee"]["site_url"].startswith("https://www.dhl.de/") and "dhl.de" in de["payee"]["domains"]

    # An imitation is named after the reader's own post office when the name fits several.
    asks = "Su paquete está retenido. Pague 2,99 € aquí: https://correos-envios.pago-tasas.com"
    assert [pay(asks, country=c)["links"][0]["real"] for c in ("MX", "ES", None)] == ["correosdemexico.gob.mx", "correos.es", "correos.es"]
    assert pay(asks, country="MX")["verdict"] == "scam" and pay(asks, country="MX")["payee"]["id"] == "correos_mx"
    assert pay("Pague aquí: https://correosdemexico-pago.com/mx")["links"][0]["real"] == "correosdemexico.gob.mx"

    # A post office the UPU lists and ParcelHub has not checked: said so, and it calls for care.
    # And "Correos de Chile" is not Spain's Correos: nobody's site is offered.
    cl = pay("Correos de Chile: debe pagar 5.000 CLP de aduana. https://www.correos.cl/pago")
    assert (cl["links"][0]["verdict"], cl["verdict"], cl["payee"]) == ("listed", "careful", None)
    assert payments.named("La Poste Suisse: des frais de douane sont à payer").id == "swiss_post"
    assert payments.named("La Poste du Sénégal: des frais de douane sont à payer") is None
    # The post office that collects comes before the customs it collects for, whichever is named in more letters.
    assert payments.named("HM Revenue & Customs: a charge is due on your Royal Mail parcel").id == "royal_mail"
    assert payments.named("HMRC: a customs charge is due on your parcel").id == "gov_uk"
    # In Germany "DHL" is Deutsche Post's parcel service; elsewhere it is the courier.
    assert [payments.named("DHL: Einfuhrabgaben sind fällig", home=c).id for c in ("DE", "IL", None)] == ["deutsche_post", "dhl", "dhl"]


def test_only_the_readers_own_post_office_and_the_couriers_can_be_imitated():
    for host, home, verdict, payee in (
            ("royalmail-fee.com", "GB", "fake", "royal_mail"), ("royalmail-fee.com", None, "fake", "royal_mail"),
            ("royalmail-fee.com", "IL", "unknown", None),                    # nobody in Israel pays Royal Mail
            ("track-chinapost.com", "IL", "unknown", None),                  # a seller's tracking link, not a scam
            ("israelpost-il.com", "IL", "fake", "israel_post"), ("israelpost-il.com", "GB", "unknown", None),
            ("gov-il.tax-pay.com", "IL", "fake", "israel_tax"), ("gov-il.tax-pay.com", "PL", "unknown", None),
            ("dhl-express.delivery-pay.info", "IL", "fake", "dhl"),          # the couriers work everywhere
            ("ups-fees.example", "JP", "fake", "ups"), ("fedex-duty.pay-now.top", "BR", "fake", "fedex"),
            ("correos-envios.pago-tasas.com", "MX", "fake", "correos_mx"), ("correos-envios.pago-tasas.com", "ES", "fake", "correos_es"),
            ("post-ch.sendung.info", "CH", "fake", "swiss_post"), ("post-ch.sendung.info", "AT", "unknown", None),
            ("royalmail-fee.com", "GA", "unknown", None)):                   # a country that is not on the list: the couriers only
        got = payments.links(f"https://{host}/x", home)[0]
        assert (got["verdict"], got["payee"]) == (verdict, payee), (host, home, got)
    # With no country, the language of a message says where it was meant for, when it is a language of one country.
    assert payments.is_imitation("Pay your fee: https://royalmail-fee.com/x") and payments.is_imitation("לתשלום: https://israelpost-il.com/x")
    assert not payments.is_imitation("לתשלום: https://royalmail-fee.com/x") and not payments.is_imitation("Pay: https://royalmail-fee.com/x", "IL")
    assert phases.kind_of("💬 Track your parcel: https://track-chinapost.com/x", None, "IL") == phases.MESSAGE
    assert phases.kind_of("💬 Track your parcel: https://track-chinapost.com/x") == phases.SCAM     # nothing says where the reader is


def test_the_app_tells_its_time_zone():
    c = owner()
    assert c.get("/api/status").json()["needs_timezone"] is True
    assert c.put("/api/settings", json={"timezone": "Asia/Jerusalem", "utc_offset": 120}).json()["timezone"] == "Asia/Jerusalem"
    assert c.get("/api/status").json()["needs_timezone"] is False and settings.reader_zone().key == "Asia/Jerusalem"
    for bad in ({"timezone": "../../etc/passwd"}, {"timezone": "two words"}, {"utc_offset": 5000}, {"utc_offset": "120"}, {"utc_offset": True}):
        assert c.put("/api/settings", json=bad).status_code == 400, bad
    assert c.put("/api/settings", json={"timezone": "", "utc_offset": 0}).json()["timezone"] == ""


def test_where_parcels_are_received():
    c = owner()
    try:
        c.put("/api/settings", json={"country": "", "language": "en"})
        assert settings.homes() == () and c.get("/api/settings").json()["country_guess"] is None
        assert settings.homes("fr") == ("FR",) and settings.homes("FRA") == ()   # a package's own destination, when it is a code
        c.put("/api/settings", json={"language": "he"})                          # the app is in Hebrew: Israel
        assert settings.homes() == ("IL",) and c.get("/api/settings").json()["country_guess"] == "IL"
        c.put("/api/settings", json={"country": "GB"})                           # an Israeli in Britain is sent both kinds of scam
        assert settings.homes() == ("GB", "IL") and settings.homes("IE") == ("IE", "GB", "IL") and settings.homes("gb") == ("GB", "IL")
        # Where most packages go is not a guess: someone who sends parcels abroad tracks them here too.
        pid = _package("RR900000501DE")
        with db.tx() as cur:
            cur.execute("UPDATE packages SET dest_country = 'DE' WHERE id = ?", (pid,))
        c.put("/api/settings", json={"country": "", "language": "en"})
        assert settings.homes() == () and tracker.get_package(pid)["dest_country"] == "DE"
        # The language of a message counts too, beside what is known: a Hebrew scam is aimed at someone in Israel.
        assert payments.is_imitation("לתשלום: https://israelpost-il.com/x", ("GB",)) and payments.is_imitation("Pay: https://royalmail-fee.com/x", ("GB",))
        assert not payments.is_imitation("Pay: https://israelpost-il.com/x", ("GB",))
    finally:
        c.put("/api/settings", json={"country": "", "language": "en"})


def test_a_sellers_tracking_link_is_not_a_scam_where_nobody_pays_that_post_office():
    c = owner()
    c.put("/api/settings", json={"country": "IL"})
    try:
        got = sms("Your order has shipped with China Post. Tracking number LP00900000000777, track it at https://track-chinapost.com/LP00900000000777",
                  sender="Shop")
        assert got["result"] == "added"
        steps = tracker.get_package(got["package_id"])
        assert steps["payment"] is None and all(e["kind"] != phases.SCAM for e in steps["events"])
    finally:
        c.put("/api/settings", json={"country": ""})


def test_the_country_is_a_setting():
    c = owner()
    got = c.get("/api/settings").json()
    assert got["country"] == "" and "IL" in got["countries"] and "GB" in got["countries"]
    assert c.put("/api/settings", json={"country": "gb"}).json()["country"] == "GB"
    assert c.put("/api/settings", json={"country": "Atlantis"}).status_code == 400
    pid = _package("RR900000401GB")
    sms("Your parcel RR900000401GB is held. A customs charge of £8.00 is due.", sender="Delivery")
    assert tracker.get_package(pid)["payment"]["checker"]["id"] == "gov_uk"          # by the reader's country
    with db.tx() as cur:
        cur.execute("UPDATE packages SET dest_country = 'IE' WHERE id = ?", (pid,))
    assert tracker.get_package(pid)["payment"]["checker"]["id"] == "ie_revenue"      # the package's own destination comes first
    assert c.put("/api/settings", json={"country": ""}).json()["country"] == ""


# ---------- in the app ----------

def test_a_request_for_a_package_that_is_not_here_never_adds_one():
    c = owner()
    before = len(tracker.list_packages(include_archived=True))
    scam = sms("דואר ישראל: החבילה RR900000001IL מעוכבת במכס. לתשלום 6 ₪: isrilpost.co/il")
    assert (scam["result"], scam["package"]) == ("scam_unknown", None)
    assert c.get("/api/packages").json()["asked_elsewhere"] is None       # a plain imitation is dropped without a word
    today = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    asks = sms("Your parcel LP00900000000002 is held. Pay the customs fee of $1.99: http://redelivery-now.top", when=today)
    assert (asks["result"], asks["package"]) == ("pay_unknown", None)
    assert c.get("/api/packages").json()["asked_elsewhere"] == {"count": 1, "latest": today}   # the main screen says so
    # a scam that asks for no money is caught by its link
    address = sms("דואר ישראל: החבילה RR900000004IL לא ניתנת למסירה, נא לאשר את הכתובת https://israelpost.paliet.top/il")
    assert (address["result"], address["package"]) == ("scam_unknown", None)
    assert len(tracker.list_packages(include_archived=True)) == before
    recent = inbox.recent()
    assert [m["result"] for m in recent[:3]] == ["scam_unknown", "pay_unknown", "scam_unknown"]
    assert recent[1]["number"] == "LP00900000000002"       # so the app can offer "add this package"
    # an ordinary delivery message about an unknown number still adds the package, as before
    assert sms("שלום, החבילה LP00900000000003 יצאה למסירה והשליח בדרך אליך")["result"] == "added"


def test_a_request_that_waited_joins_its_package_when_the_reader_adds_it():
    c = owner()
    text = "Customs fee of $4.20 is due for LP00900000000102. Pay: https://pay.some-courier.example/x"
    assert sms(text, sender="Courier", when="2026-12-08T09:00:00+00:00")["result"] == "pay_unknown"
    assert db.one("SELECT 1 FROM packages WHERE tracking_number = 'LP00900000000102'") is None
    pkg = c.post("/api/packages", json={"tracking_number": "LP00900000000102"}).json()["package"]   # "Add package ..."
    pay = pkg["payment"]
    assert (pay["state"], pay["amount"], pay["verdict"]) == ("due", "$4.20", "careful")
    assert pay["sender"] == "SMS · Courier" and pay["asked_at"] == "2026-12-08T09:00:00+00:00"
    assert not any("LP00900000000102" in i["text"] for i in db.kv_get(tracker.WAITING_KEY, []))
    listed = next(m for m in inbox.recent() if m.get("number") == "LP00900000000102")
    assert (listed["result"], listed["package_id"]) == ("step", pkg["id"])       # the list of messages follows


def test_a_request_whose_only_link_is_official_may_bring_its_package():
    out = sms("דואר ישראל: דבר דואר RS9000000201Y ממתין לתשלום מיסים בסך 30 ₪. לתשלום: https://israelpost.co.il/pay")
    assert out["result"] == "added"                          # it can take nobody to a scammer
    pkg = tracker.get_package(out["package_id"])
    assert (pkg["tracking_number"], pkg["carrier"]) == ("RS9000000201Y", "Israel Post")
    assert (pkg["payment"]["verdict"], pkg["payment"]["amount"], pkg["payment"]["payee"]["id"]) == ("ok", "₪30", "israel_post")
    # the same words with one more link, to somewhere else: left alone
    assert sms("דואר ישראל: דבר דואר RS9000000202Y ממתין לתשלום מיסים. https://israelpost.co.il/pay או bit.ly/zz")["result"] == "pay_unknown"


def test_the_posts_own_number_inside_the_country_is_known():
    assert find_tracking_numbers("ברקוד RS1234567890Y") == ["RS1234567890Y"] and guess_carrier("RS1234567890Y") == "Israel Post"
    assert find_tracking_numbers("RS123456789Y and XRS1234567890Y") == []


def test_an_honest_request_shows_what_to_pay_and_where():
    pid = _package("RR900000011IL")
    out = sms("דואר ישראל: דבר דואר RR900000011IL ממתין לתשלום מיסים בסך 116.98 ₪. לתשלום: https://israelpost.co.il/pay")
    assert out["result"] == "step" and out["package_id"] == pid
    pkg = tracker.get_package(pid)
    pay = pkg["payment"]
    assert (pay["state"], pay["amount"], pay["verdict"], pay["tax"], pay["source"]) == ("due", "₪116.98", "ok", True, "message")
    assert pay["payee"]["id"] == "israel_post" and pay["payee"]["pay_url"].startswith("https://israelpost.co.il/")
    assert pay["checker"]["check_url"].startswith("https://www.gov.il/")
    assert [(link["host"], link["verdict"]) for link in pay["links"]] == [("israelpost.co.il", "official")]
    assert pkg["events"][0]["kind"] == "payment" and pkg["events"][0]["phase"] == "payment"
    card = next(p for p in tracker.list_packages() if p["id"] == pid)
    assert card["payment"] == {"state": "due", "amount": "₪116.98", "verdict": "ok"} and card["last_kind"] == "payment"

    # Who it is from may be told by the sender alone. That only chooses which official site to offer.
    pid2 = _package("LP00900000000012")
    sms("פריט LP00900000000012 ממתין לתשלום מיסים בסך 20 ₪", sender="IsraelPost")
    assert tracker.get_package(pid2)["payment"]["payee"]["id"] == "israel_post"


def test_a_scam_aimed_at_a_real_package_is_called_one_and_gets_no_way_to_pay_through_it():
    pid = _package("RR900000022IL")
    sms("דואר ישראל: החבילה RR900000022IL מעוכבת במכס, יש לשלם 6 ₪ לשחרור: https://isrilpost.co/il/pay?id=77")
    pkg = tracker.get_package(pid)
    pay = pkg["payment"]
    assert (pay["state"], pay["verdict"]) == ("due", "scam")
    assert (pkg["events"][0]["kind"], pkg["events"][0]["phase"], pkg["last_kind"]) == ("scam", "problem", "scam")
    assert pkg["status"] != S.CUSTOMS      # "held at customs", said by an imitation, does not move the package
    assert pay["links"][0] == {"shown": "https://isrilpost.co/il/pay?id=77", "host": "isrilpost.co", "verdict": "fake",
                               "payee": "israel_post", "real": "israelpost.co.il"}
    # Where ParcelHub offers to go is its own list's address. Nothing of the message is in it.
    for url in (pay["payee"]["pay_url"], pay["checker"]["check_url"]):
        assert "isrilpost" not in url and "77" not in url and payments.owner_of(urlsplit(url).hostname)

    c = owner()                                                       # "Delete this message"
    gone = c.delete(f"/api/packages/{pid}/payment").json()["package"]
    assert gone["payment"] is None and gone["events"] == [] and not gone["last_event"]
    assert c.delete("/api/packages/999999/payment").status_code == 404

    # The other common scam asks for no money, only to "confirm the address". Its link gives it away.
    pid2 = _package("RR900000023IL")
    sms("דואר ישראל: החבילה RR900000023IL לא ניתנת למסירה עקב כתובת לא ברורה. נא לאשר את הכתובת: https://israelpost.paliet.top/il")
    pkg2 = tracker.get_package(pid2)
    assert (pkg2["payment"]["verdict"], pkg2["events"][0]["kind"], pkg2["payment"]["amount"]) == ("scam", "scam", None)
    assert pkg2["status"] == S.PENDING


def test_the_carriers_own_tracking_can_ask_too():
    pid = _package("RR900000301IL")
    with db.tx() as c:
        c.execute("UPDATE packages SET carrier = 'Israel Post' WHERE id = ?", (pid,))
        c.execute("INSERT INTO events(package_id, time, description, location, status, carrier) VALUES(?,?,?,?,?,?)",
                  (pid, "2026-12-01T08:00:00+00:00", "Payment of charges - Item being held, addressee being notified",
                   "Tel Aviv", S.CUSTOMS, "Israel Post"))
    pay = tracker.get_package(pid)["payment"]
    assert (pay["state"], pay["source"], pay["verdict"], pay["links"]) == ("due", "carrier", "ok", [])
    assert pay["payee"]["id"] == "israel_post"                       # told by the package's carrier
    assert next(p for p in tracker.list_packages() if p["id"] == pid)["payment"]["state"] == "due"
    with db.tx() as c:                                               # handed over: its steps ask for nothing any more
        c.execute("UPDATE packages SET status = ?, delivered_at = ? WHERE id = ?", (S.DELIVERED, "2026-11-30T08:00:00+00:00", pid))
    assert tracker.get_package(pid)["payment"] is None


def test_a_link_parcelhub_does_not_know_calls_for_care():
    pid = _package("LP00900000000033")
    sms("Customs fee of $4.20 is due for LP00900000000033. Pay: https://pay.some-courier.example/x", sender="Courier")
    pay = tracker.get_package(pid)["payment"]
    assert (pay["verdict"], pay["payee"], pay["links"][0]["verdict"]) == ("careful", None, "unknown")
    # Nobody is named, so no place to pay is guessed. The customs of the country it goes to is offered for checking.
    for where, checker in (("IL", "israel_tax"), ("GB", "gov_uk"), ("GA", None)):
        with db.tx() as cur:
            cur.execute("UPDATE packages SET dest_country = ? WHERE id = ?", (where, pid))
        assert (tracker.get_package(pid)["payment"]["checker"] or {}).get("id") == checker, where


def test_paying_closes_the_request_and_delivery_ends_it():
    c = owner()
    pid = _package("RR900000044IL")
    sms("דואר ישראל: דבר דואר RR900000044IL ממתין לתשלום מיסים בסך 40 ₪", when="2026-12-01T08:00:00+00:00")
    assert tracker.get_package(pid)["payment"]["state"] == "due"

    paid = c.post(f"/api/packages/{pid}/paid", json={"paid": True}).json()["package"]     # "I've paid"
    assert paid["payment"]["state"] == "paid" and paid["events"][0]["kind"] == "paid" and paid["last_kind"] == "paid"
    back = c.post(f"/api/packages/{pid}/paid", json={"paid": False}).json()["package"]    # taken back
    assert back["payment"]["state"] == "due" and all(e["kind"] != "paid" for e in back["events"])
    assert c.post("/api/packages/999999/paid", json={"paid": True}).status_code == 404

    sms("בוצע תשלום למשלוח שמספרו RR900000044IL הפריט שולם", when="2026-12-02T08:00:00+00:00")    # the post's own notice
    assert tracker.get_package(pid)["payment"]["state"] == "paid"
    sms("החבילה RR900000044IL נמסרה בהצלחה", when="2026-12-03T08:00:00+00:00")
    assert tracker.get_package(pid)["payment"]["state"] == "paid"                          # it stays as the record

    # Handed over with no word about paying: nothing is asked any more. ParcelHub does not call that "paid".
    pid2 = _package("RR900000055IL")
    sms("דואר ישראל: דבר דואר RR900000055IL ממתין לתשלום מיסים בסך 40 ₪", when="2026-12-01T08:00:00+00:00")
    sms("החבילה RR900000055IL נמסרה בהצלחה", when="2026-12-03T08:00:00+00:00")
    pkg2 = tracker.get_package(pid2)
    assert pkg2["payment"] is None and any(e["kind"] == "payment" for e in pkg2["events"])
    assert next(p for p in tracker.list_packages() if p["id"] == pid2)["payment"] is None


def test_a_request_that_comes_after_delivery():
    # From the post, which is always paid before it hands a parcel over: a scam.
    pid = _package("RR900000066IL")
    sms("החבילה RR900000066IL נמסרה בהצלחה", when="2026-12-01T08:00:00+00:00")
    assert db.one("SELECT status FROM packages WHERE id = ?", (pid,))["status"] == S.DELIVERED
    sms("דואר ישראל: דבר דואר RR900000066IL ממתין לתשלום מיסים בסך 12 ₪", when="2026-12-05T08:00:00+00:00")
    pay = tracker.get_package(pid)["payment"]
    assert (pay["state"], pay["verdict"], pay["after_delivery"]) == ("due", "scam", True)
    assert db.one("SELECT status FROM packages WHERE id = ?", (pid,))["status"] == S.DELIVERED   # and it stays delivered

    # From a courier ParcelHub does not know, which may bill later: it calls for care, with the reason.
    pid2 = _package("LP00900000000067")
    sms("Your parcel LP00900000000067 was delivered", when="2026-12-01T08:00:00+00:00", sender="Courier")
    sms("Import duties of $9.00 are due for LP00900000000067", when="2026-12-05T08:00:00+00:00", sender="Courier")
    pay2 = tracker.get_package(pid2)["payment"]
    assert (pay2["state"], pay2["verdict"], pay2["after_delivery"]) == ("due", "careful", True)


def test_emails_follow_the_same_rules():
    before = len(tracker.list_packages(include_archived=True))
    scam = "Your parcel RR900000099IL is held at customs. Pay the fee of $2.99 here: https://israelposta.com/pay"
    assert gmail.packages_of("Delivery problem", "Delivery problem\n" + scam, "Israel Post", "2026-12-01") == ([], [])
    asks = "Your parcel RR900000098IL is held at customs. Pay the customs fee of $2.99 here: https://some-courier.example/pay"
    assert gmail.packages_of("Delivery problem", "Delivery problem\n" + asks, "Courier", "2026-12-01") == ([], [])
    assert len(tracker.list_packages(include_archived=True)) == before             # no package was added
    # An ordinary email still brings its package, also when the shop writes about customs further down.
    shop = ("Your order has shipped\nTracking number: RR900000100IL\nOrder total: $40.00 (tax $3.20). Buy now, pay later.\n"
            "Import duties may apply. You may need to pay customs fees on delivery.")
    ids, new = gmail.packages_of("Your order has shipped", shop, "Shop", "2026-12-01")
    assert len(ids) == 1 and ids == new
    assert email_tracking.handle_email(subject="Your order has shipped", text=shop, when="2026-12-01T09:00:00+00:00",
                                       store="Shop", package_ids=ids) == 1
    assert tracker.get_package(ids[0])["payment"] is None

    # The request is in the body only; the step keeps the sentence that asks, the sum and the address.
    pid = _package("RR900000088IL")
    body = ("שלום רב,\n\nדבר דואר RR900000088IL הגיע לישראל. הפריט ממתין לתשלום מיסים בסך 55 ₪.\n"
            "לתשלום: https://israelpost.co.il/pay\n\nבברכה, דואר ישראל")
    assert email_tracking.handle_email(subject="עדכון על המשלוח שלך", text=body, when="2026-12-02T09:00:00+00:00",
                                       store="Israel Post", package_ids=[]) == 1
    pkg = tracker.get_package(pid)
    assert pkg["events"][0]["kind"] == "payment" and pkg["events"][0]["description"].startswith("✉ עדכון על המשלוח שלך · ")
    pay = pkg["payment"]
    assert (pay["state"], pay["amount"], pay["verdict"], pay["payee"]["id"]) == ("due", "₪55", "ok", "israel_post")
    assert [link["verdict"] for link in pay["links"]] == ["official"]

    # The post's "transaction confirmed" email closes it. On a package that was asked for nothing it is no step at all.
    receipt = "אישור עסקה - הזמנה\nמספר הזמנה: 1234567\nסה\"כ הזמנה: ₪55.00\nברקוד RR900000088IL\nבברכה, דואר ישראל"
    assert email_tracking.handle_email(subject="אישור עסקה", text=receipt, when="2026-12-03T09:00:00+00:00",
                                       store="Israel Post", package_ids=[]) == 1
    assert tracker.get_package(pid)["payment"]["state"] == "paid"
    pid3 = _package("RR900000087IL")
    assert email_tracking.handle_email(subject="אישור עסקה", text=receipt.replace("RR900000088IL", "RR900000087IL"),
                                       when="2026-12-03T09:00:00+00:00", store="Israel Post", package_ids=[]) == 0
    assert tracker.get_package(pid3)["events"] == []

    # An imitation by email is kept and named, and does not move the package.
    pid2 = _package("RR900000089IL")
    email_tracking.handle_email(subject="החבילה שלך מעוכבת במכס", when="2026-12-02T09:00:00+00:00", store="Israel Post", package_ids=[],
                                text="החבילה RR900000089IL מעוכבת במכס. יש לשלם 6 ₪: https://isrilpost.co/pay")
    pkg2 = tracker.get_package(pid2)
    assert (pkg2["payment"]["verdict"], pkg2["events"][0]["kind"]) == ("scam", "scam") and pkg2["status"] != S.CUSTOMS


def test_packages_that_were_never_asked_for_money_have_no_payment():
    pid = _package("RR900000077IL")
    sms("החבילה RR900000077IL יצאה למסירה והשליח בדרך אליך")
    assert tracker.get_package(pid)["payment"] is None
    assert next(p for p in tracker.list_packages() if p["id"] == pid)["payment"] is None
