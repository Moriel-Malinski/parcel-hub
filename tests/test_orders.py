"""An order starts a package before the parcel has a number (server/orders.py).

Every shop, number, name and address below is made up.
"""
import os
import tempfile
from datetime import datetime, timedelta, timezone

os.environ.setdefault("PARCELHUB_DATA", tempfile.mkdtemp())

from server import db, email_tracking, gmail, inbox, orders, phases, photos, settings, tracker  # noqa: E402
from server import statuses as S  # noqa: E402

START = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=3)
_minute = [0]


def _now() -> str:
    """Each email and message a minute after the one before."""
    _minute[0] += 1
    return (START + timedelta(minutes=_minute[0])).isoformat()


def mail(subject: str, body: str, store: str, *, days_ago: int = 0, sender: str | None = None) -> tuple[list[int], bool]:
    """What gmail.scan does with one email. Returns (the packages it brought, did it start an order)."""
    when = _now() if not days_ago else (START - timedelta(days=days_ago)).isoformat()
    text = subject + "\n" + body
    ids, _new = gmail.packages_of(subject, text, store, when[:10])
    started = None
    if not ids:
        started = gmail.order_of(subject, text, store, when, when[:10], sender)
        ids = [started] if started else []
    email_tracking.handle_email(subject=subject, text=text, when=when, store=store, package_ids=ids,
                                country=gmail.shop_country(sender))
    return ids, bool(started)


def sms(sender: str, text: str) -> dict:
    return inbox.handle(source="sms", app=None, sender=sender, text=text, when=_now())


def count() -> int:
    return len(tracker.list_packages(include_archived=True))


# Confirmations in each language ParcelHub reads. The sentences were written for these tests: they say what shops say
# ("we got your order", "thank you for ordering", "order confirmation") in words of our own, with made-up shops and numbers.
SAID = {
    "en": ["Order #7391 is confirmed", "Your order has been received", "Thank you for your purchase, Dana", "Thanks for your order, Dana",
           "We've received your order 73910001", "MyShop order confirmation no. 739100", "Receipt for your order 739100",
           "Your order of $31.90 at MyShop is confirmed. We'll let you know when it has shipped.",
           "MyShop: thanks for your purchase, Dana. Your desk lamp is being packed."],
    "he": ["התשלום עבר והזמנתך 73910002 התקבלה.", "שלחנו קבלה עבור הזמנתך מס' 73910002", "אישור הזמנה מספר 739100", "ההזמנה שלך התקבלה",
           "תודה על הזמנתך מהחנות שלי", "תודה שקנית אצלנו!", "הזמנתך מספר 7391 אושרה", "קיבלנו את הזמנתך"],
    "de": ["Bestellbestätigung Nr. 7391000123", "Danke für deine Bestellung, Dana!", "Deine Bestellung 7391000123 ist bei uns eingegangen",
           "Wir haben Ihre Bestellung erhalten"],
    "fr": ["Confirmation de commande n° 73910", "Merci pour ta commande, Dana", "Votre commande 739100 a bien été enregistrée",
           "Nous avons bien reçu votre commande"],
    "es": ["Confirmación del pedido 73910", "Gracias por su compra, Dana", "Hemos recibido su pedido", "Tu pedido 739100 ha sido confirmado"],
    "it": ["Conferma dell'ordine 73910", "Grazie per l'acquisto, Dana", "Abbiamo ricevuto il suo ordine", "Il tuo ordine 739100 è stato confermato"],
    "pt": ["Confirmação da sua encomenda 73910", "Obrigada pela sua compra", "Recebemos a sua encomenda", "Seu pedido 739100 foi confirmado"],
    "ru": ["Подтверждение вашего заказа № 73910", "Спасибо за заказ, Дана!", "Заказ 739100 оформлен", "Мы получили ваш заказ и уже собираем его"],
    "uk": ["Підтвердження вашого замовлення № 73910", "Дякуємо за замовлення, Дано!", "Замовлення 739100 прийнято",
           "Ми отримали ваше замовлення і вже пакуємо його"],
    "tr": ["Sipariş onayı: 73910", "Siparişiniz için teşekkürler", "Siparişiniz 739100 başarıyla alındı", "Siparişinizi aldık"],
    "ar": ["تأكيد الطلب رقم 73910", "شكرا لك على طلبك", "تم تأكيد طلبك", "استلمنا طلبك وسنجهزه قريبا"],
    "hi": ["ऑर्डर की पुष्टि: 73910", "आपके ऑर्डर के लिए धन्यवाद", "आपका ऑर्डर 739100 प्राप्त हो गया है"],
    "zh": ["订单已确认：73910", "感谢您的订购", "已收到您的订单", "訂單已確認"],
    "ja": ["ご注文を受け付けました", "ご注文いただきありがとうございます", "注文内容の確認（73910）", "ご購入いただきありがとうございました"],
    "ko": ["주문이 접수되었습니다", "주문 확인 안내 (73910)", "구매해 주셔서 감사합니다"],
    "nl": ["Orderbevestiging 73910", "Bedankt voor je bestelling, Dana", "Uw bestelling 739100 is ontvangen", "We hebben je bestelling goed ontvangen"],
    "pl": ["Potwierdzenie złożenia zamówienia 73910", "Dziękujemy za zakupy w naszym sklepie", "Otrzymaliśmy Twoje zamówienie",
           "Zamówienie nr 739100 zostało przyjęte"],
    "sv": ["Orderbekräftelse 73910", "Tack för din order, Dana", "Vi har mottagit din beställning", "Din beställning 739100 är bekräftad"],
}
# About an order, and not its confirmation.
NOT_SAID = ["Your order is on its way", "Your order has shipped", "Your order will be delivered once payment is received",
            "ההזמנה שלך יצאה למסירה", "החבילה שלך ממתינה לאיסוף", "Complete your order - items in your cart", "הזמנה לאירוע יום הולדת",
            "Order now and get 20% off", "Ihre Bestellung wurde versendet", "Votre commande a été expédiée", "Ваш заказ отправлен",
            "订单已发货", "ご注文の商品を発送しました", "Your verification code is 739100", "מוזמנים להזמין שולחן", "Please confirm your order",
            "הזמנה חדשה מס' 73910"]


def test_a_confirmation_is_known_in_every_language():
    assert set(SAID) == set(orders.LANGUAGES)
    for lang, texts in SAID.items():
        for text in texts:
            assert orders.is_confirmation("", text), f"{lang}: {text}"
            assert email_tracking.classify("", text) == S.PENDING, f"{lang}: {text}"
    for text in NOT_SAID:
        assert not orders.is_confirmation("", text), text
    # The confirmation is what an email opens with. Thanks near the end of a long email are about something else.
    assert orders.is_confirmation("News from MyShop", "News from MyShop\nThank you for your order!")
    assert not orders.is_confirmation("News from MyShop", "News from MyShop\n" + "word " * 200 + "Thank you for your order!")


def test_the_confirmation_is_the_news_not_the_promise_after_it():
    assert email_tracking.classify("", "Your order of $31.90 at MyShop is confirmed. We'll let you know when it has shipped.") == S.PENDING
    assert email_tracking.classify("", "הזמנתך 73910003 התקבלה. נעדכן אותך כשהיא נשלחה") == S.PENDING
    assert email_tracking.classify("", "Thanks for your order! It has shipped and is on its way.") == S.IN_TRANSIT
    # In Hebrew "sent" and "shipped" are one word. A confirmation that was sent by email is not a parcel on its way.
    assert email_tracking.classify("", "הזמנתך 73910003 התקבלה. אישור הזמנה נשלח למייל שלך") == S.PENDING
    assert email_tracking.classify("", "הזמנתך 73910003 התקבלה. פרטי ההזמנה נשלחו אליך במייל") == S.PENDING
    assert email_tracking.classify("", "ההזמנה נשלחה אליך, פרטים במייל") == S.IN_TRANSIT
    assert email_tracking.classify("", "החבילה נשלחה ונמצאת בדרך אליך") == S.IN_TRANSIT
    assert email_tracking.classify("Your order has shipped", "Thank you for your order. We will notify you when it is delivered") == S.IN_TRANSIT


def test_the_orders_number_is_found():
    for text, want in (
            ("Order #1001 confirmed", ["1001"]), ("your order 73910004 was received", ["73910004"]), ("order 2 items today", []),
            ("הזמנתך 73910005 התקבלה", ["73910005"]), ("קבלה על הזמנה מס' 73910005", ["73910005"]), ("הזמנה מספר\n73910005.", ["73910005"]),
            ("מספר ההזמנה שלך: 7391", ["7391"]), ("מס' הזמנה: 73910", ["73910"]), ("מספר ההזמנה שלך הוא 739100", ["739100"]),
            ("Your order number is 73910", ["73910"]), ("order ID: A7B3C9", ["A7B3C9"]), ("order #ES73910", ["ES73910"]),
            ("Bestellnummer: 7391000123", ["7391000123"]), ("Bestellung Nr. 000073910", ["000073910"]), ("Deine Bestellnummer lautet 7391000123", ["7391000123"]),
            ("Numéro de commande : 73910", ["73910"]), ("Commande numéro 739100123", ["739100123"]), ("Número de pedido: 73910", ["73910"]),
            ("Su número de pedido es 73910", ["73910"]), ("Ordine numero 73910", ["73910"]), ("Numero d'ordine: 73910", ["73910"]),
            ("Número do pedido: 73910", ["73910"]), ("Заказ № 73910", ["73910"]), ("Номер заказа: 73910", ["73910"]), ("Замовлення № 73910", ["73910"]),
            ("Sipariş no: 73910", ["73910"]), ("رقم الطلب: 73910", ["73910"]), ("ऑर्डर नंबर: 73910", ["73910"]), ("订单号：739100123", ["739100123"]),
            ("注文番号：73910", ["73910"]), ("ご注文番号は73910です", ["73910"]), ("주문번호: 73910", ["73910"]), ("Bestelnummer: 73910", ["73910"]),
            ("Zamówienie nr 73910", ["73910"]), ("Ordernummer: 73910", ["73910"]),
            ("Order confirmation for your recent purchase", []), ("order no. 12", []),
            ("PO-097-01234567890123456", ["PO-097-01234567890123456"]), ("Amazon order 123-7391000-1234567", ["123-7391000-1234567"])):
        assert orders.refs(text) == want, text
    # The long ones are the ones that count everywhere; a short one is every shop's.
    assert email_tracking.find_order_refs("Order #1001 confirmed. Your order 73910004 was received") == ["73910004"]
    assert orders.belongs("73910004", "Shop A", ["73910004"], "Shop B")
    assert not orders.belongs("1001", "Shop A", ["1001"], "Shop B")
    assert orders.belongs("1001", "SHOP-A", ["1001"], "Shop A")


def test_an_emails_confirmation_starts_the_order_and_its_parcel_number_joins_it():
    before = count()
    ids, started = mail("קבלה על הזמנה מספר 73910010", "שלום דנה,\nתודה שקנית אצלנו. הקבלה על הזמנה מספר\n73910010 מצורפת למייל הזה.\n\nבית הגאדג'טים",
                        "GadgetHouse")
    assert started and count() == before + 1
    pkg = tracker.get_package(ids[0])
    assert pkg["handle_only"] and pkg["order_ref"] == "73910010" and pkg["source"] == "gmail" and pkg["store"] == "GadgetHouse"
    assert pkg["status"] == S.PENDING and pkg["stage"] == phases.ORDERED and pkg["told_by_messages"]
    assert [e["kind"] for e in pkg["events"]] == [phases.ORDER]
    listed = next(p for p in tracker.list_packages() if p["id"] == pkg["id"])
    assert listed["stage"] == phases.ORDERED and listed["last_kind"] == phases.ORDER

    # The same order told again, by email and by a message from the phone: a step, not a second package.
    assert mail("אישור הזמנה 73910010", "תודה על הזמנתך. הזמנה מספר 73910010 בטיפול.", "GadgetHouse") == ([], False)
    assert sms("0501230000", "הזמנתך 73910010 התקבלה ותישלח בימים הקרובים")["result"] == "step"
    assert count() == before + 1 and len(tracker.get_package(pkg["id"])["events"]) == 3

    # The email that brings the parcel number: the order gets it, and no other package is added.
    ids, started = mail("ההזמנה שלך בדרך אליך", "הזמנה מספר 73910010 נשלחה. מספר מעקב: LP00739100000017", "GadgetHouse")
    assert ids == [pkg["id"]] and not started and count() == before + 1
    pkg = tracker.get_package(pkg["id"])
    assert not pkg["handle_only"] and pkg["tracking_number"] == "LP00739100000017" and pkg["order_ref"] == "73910010"
    assert pkg["status"] == S.IN_TRANSIT and not pkg["told_by_messages"]
    assert [e["stage"] for e in pkg["events"]][-1] == phases.ORDERED            # the confirmation stays the first chapter


def test_a_message_that_confirms_an_order_starts_it():
    before = count()
    told = sms("GADGETS", "התשלום עבר והזמנתך 73910020 התקבלה. פרטי ההזמנה נשלחו אליך במייל (dana@example.com). "
                          "מעקב אחרי ההזמנה: https://gadgets.example/o/Ab12Cd")
    assert told["result"] == "added" and told["package"] == "GADGETS" and count() == before + 1
    pkg = tracker.get_package(told["package_id"])
    assert pkg["handle_only"] and pkg["order_ref"] == "73910020" and pkg["source"] == "sms"
    assert pkg["status"] == S.PENDING and pkg["stage"] == phases.ORDERED

    # The shop's email about the same order, then the shop's next message with no number in it.
    assert mail("קבלה על הזמנה מספר 73910020", "הקבלה על הזמנה מספר 73910020 מצורפת.", "Gadgets") == ([], False)
    assert sms("GADGETS", "ההזמנה נשלחה והיא בדרך אליך")["result"] == "step"
    assert count() == before + 1 and tracker.get_package(pkg["id"])["status"] == S.IN_TRANSIT

    # Another confirmation from the same shop is another order, not news of the first.
    second = sms("GADGETS", "הזמנתך 73910021 התקבלה. תודה שקנית אצלנו")
    assert second["result"] == "added" and second["package_id"] != pkg["id"] and count() == before + 2

    # A message that names the first order and gives its parcel number: the order gets the number.
    assert sms("GADGETS", "הזמנה 73910020 נשלחה. מספר המעקב שלך: LP00739100000024")["result"] == "step"
    pkg = tracker.get_package(pkg["id"])
    assert not pkg["handle_only"] and pkg["tracking_number"] == "LP00739100000024" and count() == before + 2


def test_an_order_with_no_number_needs_a_named_sender():
    before = count()
    assert sms("LAMPLIGHT", "Lamplight: thanks for your purchase, Dana. We are packing your desk lamp now.")["result"] == "added"
    assert sms("+15550100", "Lamplight: thanks for your purchase, Dana. We are packing your desk lamp now!")["result"] == "ignored"
    assert count() == before + 1


def test_a_short_order_number_counts_only_with_its_shop():
    first = sms("SHOPALPHA", "ShopAlpha: order #7391 is confirmed, Dana. A text will follow once it leaves our shop.")
    assert first["result"] == "added" and tracker.get_package(first["package_id"])["order_ref"] == "7391"
    assert sms("SHOPBETA", "ShopBeta: your order #7391 has shipped and is on its way")["result"] == "ignored"
    assert sms("SHOPALPHA", "ShopAlpha: your order #7391 has shipped and is on its way")["result"] == "step"
    assert tracker.get_package(first["package_id"])["status"] == S.IN_TRANSIT


def test_an_order_the_reader_deleted_is_not_started_again():
    ids, started = mail("Order #73910030 is confirmed", "Thank you for your purchase, Dana. Your lamp will be packed today.", "Lamp Shop")
    assert started
    tracker.delete_package(ids[0])
    before = count()
    assert mail("Lamp Shop order confirmation", "Thanks for your order at Lamp Shop. Order number: 73910030.", "Lamp Shop") == ([], False)
    assert sms("LAMPSHOP", "Lamp Shop: your order 73910030 has been received")["result"] == "ignored"
    assert count() == before


def test_an_old_order_starts_nothing_and_waits_as_before():
    before = count()
    assert mail("Order #73910040 is confirmed", "Thank you for your purchase, Dana.", "Old Shop", days_ago=orders.FRESH_DAYS + 3) == ([], False)
    assert count() == before and "73910040" in db.kv_get("email_orders_waiting", {})
    assert orders.is_fresh(None) and orders.is_fresh("not a time")


def test_a_meal_a_ticket_and_a_plan_are_orders_but_not_parcels():
    before = count()
    for subject, body, store, sender in (
            ("קבלת רכישה ב-Wolt", "תודה על ההזמנה, דנה! הנה הקבלה שלך: פלאפל הפינה. מס' הזמנה: 7391a0050", "Wolt", "Wolt <info@wolt.example>"),
            ("תודה על ההזמנה", "הנה הקבלה שלך. מס' הזמנה: 73910056", "Wolt", "Wolt <info@wolt.example>"),       # only the sender says it
            ("אישור הזמנה", "שלום דנה, הזמנתך נקלטה באתר ההטבות. מספר הזמנה: 73910051. כרטיס הכניסה שלכם למופע יישלח במייל, עם קוד השובר.",
             "Benefits", None),
            ("Your order is confirmed", "Thank you for your order 73910052! Your VPS hosting plan is now active.", "HostCo", None),
            ("Order confirmation 73910053", "Thank you for your order. Your flight booking reference is ABC123.", "FlyAway", None),
            ("Thank you for your order #73910054", "Your pizza will arrive in 35 minutes.", "Corner Kitchen", None),
            ("הקבלה שלך", "תודה על הרכישה! המינוי שלך ב-Google Play ממשיך וחשבונך חויב. מספר הזמנה: 73910055", "Google Play", None),
            ("Order #73910057 is confirmed", "Thank you for your purchase, Dana. Tell us what you think and review your order.", "MyShop", None),
            ("Your order 73910058 was cancelled", "Thank you for your order. It has been cancelled and refunded.", "MyShop", None)):
        assert mail(subject, body, store, sender=sender) == ([], False), subject
    assert sms("CORNERKTCHN", "תודה על הזמנתך 73910059! המשלוח יגיע תוך 40 דקות")["result"] == "ignored"
    assert sms("MYSHOP", "קוד האימות שלך להזמנה 73910060 התקבלה: 482913")["result"] == "ignored"       # a sign-in code
    assert count() == before
    # An ordinary shop's confirmation with the same shapes does start an order.
    assert mail("Thank you for your order #73910061", "Your parcel will be packed today.", "MyShop")[1]


def chat(app: str, sender: str, text: str) -> dict:
    """A message of a chat app, or a notification of any app, as the phone passes it on."""
    return inbox.handle(source="notification", app=app, sender=sender, text=text, when=_now())


def here(pid: int) -> bool:
    return bool(db.one("SELECT 1 AS x FROM packages WHERE id = ?", (pid,)))


def test_a_chat_starts_an_order_only_by_the_orders_number():
    """A chat goes by the name that the reader or the other side gave it. "Your order was approved" is said there
    of a booking, a table and a ride as well, and a phone that passes every message on sends them all."""
    before = count()
    assert chat("com.whatsapp", "מועדון הדאייה", "הזמנתך אושרה, נתראה ביום חמישי בבוקר")["result"] == "ignored"
    assert chat("org.telegram.messenger", "Glider Club", "Your order is confirmed. See you on Thursday!")["result"] == "ignored"
    # The messages app's notification carries a name too: a contact's, as often as a company's.
    assert chat("com.samsung.android.messaging", "READLAMP",
                "ReadLamp: thanks for your purchase, Dana. We are packing your reading lamp now.")["result"] == "ignored"
    assert count() == before
    # With the order's number a chat starts the order, as before. And a company's own SMS needs none
    # (test_an_order_with_no_number_needs_a_named_sender).
    told = chat("com.whatsapp", "Lamp House", "הזמנתך 73910201 התקבלה. תודה שקנית אצלנו")
    assert told["result"] == "added" and tracker.get_package(told["package_id"])["order_ref"] == "73910201" and count() == before + 1


def test_a_name_that_says_what_is_served():
    for name in ("Wolt", "Wolt <info@wolt.example>", "Maya's Burgers", "mayasburgers", "mayasburgers@shop-platform.example", "Burger Barn",
                 "PIZZAROMA", "Roma Pizzeria", "פיצה רומא", "מסעדת הגן", "הבורגר של מאיה", "Sushi Corner", "Corner Bistro", "שווארמה הכיכר"):
        assert orders.serves_meals(name), name
    # Names that only look like food, and names that say nothing.
    for name in ("Hamburger Sparkasse", "Freiburger Verkehr", "Pizzazz Boutique", "Sushil Kumar <sushil@mail.example>", 'חברה מפיצה בע"מ',
                 "Lamp House", "GADGETS", "MAYAS", "0501234567", "", None):
        assert not orders.serves_meals(name), name
    assert orders.names_of("mayasburgers@shop-platform.co.il") == ["mayasburgers", "shop-platform"]     # the box is the shop
    assert orders.names_of("Lamp House <orders@mail.lamp-house.co.uk>") == ["Lamp House", "lamp-house"]  # a box every shop has
    assert orders.names_of("LAMPHOUSE") == ["LAMPHOUSE"] and orders.names_of(None) == []


def test_a_meal_is_taken_away_when_its_sender_says_what_it_serves():
    """A restaurant's own text message says "order 1234 received" and no more, so it starts an order. The email of the
    same order, or the phone's notification of it, comes from a name that says what is served."""
    before = count()
    first = sms("MAYAS", "Maya's: order #8203 is confirmed, Dana. We are on it.")
    assert first["result"] == "added" and count() == before + 1
    # The email app's notification: the same number, and nothing about food in its words. Its sender says it.
    note = chat("com.google.android.gm", "mayasburgers", "New order no. 8203. Maya's, 12 Garden Street. For delivery today, 19:00 - 19:30.")
    assert note["result"] == "ignored" and not here(first["package_id"]) and count() == before
    # What comes later about that order starts nothing.
    assert sms("MAYAS", "Maya's: we got your order #8203, Dana. Thank you!")["result"] == "ignored" and count() == before

    # The other way round: the email is read first, and the text message comes after it.
    when = _now()
    assert gmail.take("New order no. 8204", "New order no. 8204\nMaya's, 12 Garden Street. For delivery today, 19:00 - 19:30.",
                      "mayasburgers@shop-platform.example", when, when[:10], "dana@mail-example.com") == ([], False, 0)
    assert sms("MAYAS", "Maya's: order #8204 is confirmed, Dana. We are on it.")["result"] == "ignored" and count() == before

    # And the email takes away what the text message started, when the phone passed no notification on.
    third = sms("MAYAS", "Maya's: order #8205 is confirmed, Dana. We are on it.")
    assert third["result"] == "added"
    when = _now()
    gmail.take("New order no. 8205", "New order no. 8205\nMaya's, 12 Garden Street.", "mayasburgers@shop-platform.example", when, when[:10],
               "dana@mail-example.com")
    assert not here(third["package_id"]) and count() == before


def test_only_an_order_that_is_still_as_it_began_is_taken_away():
    # Another shop's order with the same short number is not the restaurant's.
    other = sms("LAMPSHOP", "Lamp Shop: order #8206 is confirmed, Dana. A text will follow once it leaves our shop.")
    # An order that has gone on: news came, so it is no meal that was ordered a moment ago.
    moved = sms("MAYASDELI", "Maya's Deli: order #8206 is confirmed, Dana. A text will follow.")
    assert sms("MAYASDELI", "Maya's Deli: your order #8206 has shipped and is on its way")["result"] == "step"
    # An order the reader put a photo into: it is his.
    kept = sms("MAYASDELI", "Maya's Deli: order #8207 is confirmed, Dana. A text will follow.")
    photos.add(kept["package_id"], b"\xff\xd8\xff\xe0" + b"a made-up picture " * 40)
    assert chat("com.google.android.gm", "mayasdeli-burgers", "New order no. 8206 and no. 8207. Order #8206, order #8207.")["result"] != "added"
    assert here(other["package_id"]) and here(moved["package_id"]) and here(kept["package_id"])
    assert tracker.get_package(moved["package_id"])["status"] == S.IN_TRANSIT

    # A word about food in a text takes nothing away: "your burger press" is a parcel.
    press = sms("GRILLGEAR", "GrillGear: order #8208 is confirmed, Dana. A text will follow.")
    assert sms("GRILLGEAR", "GrillGear: order #8208, your burger press, is being packed")["result"] in ("step", "double")
    assert here(press["package_id"])
    # A chat goes by any name, a person's too ("Dan Burger"): its name takes nothing away.
    long_one = sms("QUICKBITE", "QuickBite: order 73910202 is confirmed, Dana. We are on it.")
    assert long_one["result"] == "added"
    assert chat("com.whatsapp", "Sushi Corner", "Is order 73910202 yours? It was left at my door")["result"] != "added"
    assert here(long_one["package_id"])
    # A long number is one order's alone: when a company that serves meals names it by SMS, it is that meal.
    assert sms("SUSHICORNER", "Sushi Corner: order 73910202 is being prepared")["result"] == "ignored"
    assert not here(long_one["package_id"])


def test_what_the_older_rules_started_is_put_right_after_an_update():
    def left_behind(store, label, text, order_ref=None, also=None):
        """An order as version 0.17 started it, with the step of the message that started it."""
        when = _now()
        pkg = tracker.add_unnumbered(store, when, order_ref=order_ref)
        inbox._add_event(pkg["id"], when, text, S.PENDING, label)
        if also:
            inbox._add_event(pkg["id"], _now(), also[1], None, also[0])
        return pkg["id"]

    booking = left_behind("מועדון הדאייה", "WhatsApp · מועדון הדאייה", "הזמנתך אושרה, נתראה ביום שישי בבוקר")
    meal = left_behind("MAYAS", "SMS · MAYAS", "Maya's: order #8209 is confirmed, Dana.", order_ref="8209",
                       also=("Gmail · mayasburgers", "New order no. 8209. Maya's, 12 Garden Street."))
    # These stay: a company's own SMS, an order with its number from a chat, one that news came for, and one with a photo.
    company = left_behind("LAMPLIGHT", "SMS · LAMPLIGHT", "Lamplight: thanks for your purchase, Dana.")
    numbered = left_behind("Lamp House", "WhatsApp · Lamp House", "הזמנתך 73910203 התקבלה", order_ref="73910203")
    moved = left_behind("Garden Shop", "WhatsApp · Garden Shop", "הזמנתך אושרה ותישלח מחר")
    with db.tx() as c:
        c.execute("UPDATE packages SET status = ? WHERE id = ?", (S.IN_TRANSIT, moved))
    pictured = left_behind("Bike Barn", "WhatsApp · Bike Barn", "הזמנתך אושרה, תודה")
    photos.add(pictured, b"\xff\xd8\xff\xe0" + b"a made-up picture " * 40)

    assert tracker.forget_non_parcels() >= 2
    assert not here(booking) and not here(meal)
    assert here(company) and here(numbered) and here(moved) and here(pictured)
    assert tracker.order_dismissed(["8209"], "MAYAS")          # the meal's number is remembered, like a deleted order's
    assert tracker.forget_non_parcels() == 0


def test_an_email_the_reader_sent_to_himself_is_not_a_shops():
    assert gmail.is_own("Dana Levi <dana@example.com>", " Dana@Example.com ")
    assert not gmail.is_own("MyShop <orders@myshop.example>", "dana@example.com")
    assert not gmail.is_own("Dana Levi <dana@example.com>", None)


def test_gmail_is_asked_for_the_word_for_an_order_in_every_language():
    # An order's email often has no word about a delivery at all: "Receipt for your order no. 1234".
    for word in ("order", "הזמנתך", "הזמנה", "bestellung", "commande", "pedido", "ordine", "заказ", "замовлення", "sipariş", "订单", "注文", "주문"):
        assert word in gmail.SEARCH_WORDS, word
    assert len(gmail.SEARCH_WORDS) == len(set(gmail.SEARCH_WORDS)) + 1      # one old double, kept as it was
    assert len(f'newer_than:30d -category:social ({" OR ".join(gmail.SEARCH_WORDS)})') < 900    # Gmail takes a query of this length


def test_reading_gmail_goes_on_if_the_long_question_is_refused():
    import imaplib

    class Gmail:
        """Answers a search the way imaplib does. `refuse` says how a question longer than the old one is turned down."""
        def __init__(self, refuse=None):
            self.refuse, self.literal, self.asked = refuse, None, []

        def uid(self, *args):
            question, self.literal = self.literal.decode("utf-8"), None
            self.asked.append(question)
            if self.refuse and "הזמנתך" in question:
                if self.refuse == "BAD":
                    raise imaplib.IMAP4.error("UID command error: BAD [b'Could not parse command']")
                return "NO", [b"too long"]
            return "OK", [b"11 12 13"]

    fine = Gmail()
    assert gmail.find_emails(fine, 30) == [b"11", b"12", b"13"] and len(fine.asked) == 1 and "הזמנתך" in fine.asked[0]
    for how in ("BAD", "NO"):
        g = Gmail(refuse=how)
        assert gmail.find_emails(g, 30) == [b"11", b"12", b"13"], how
        assert len(g.asked) == 2 and "הזמנתך" not in g.asked[1] and "tracking" in g.asked[1]
    assert set(gmail.BASIC_WORDS) < set(gmail.SEARCH_WORDS)


def test_the_shops_confirmation_is_the_first_chapter_and_never_a_step_back():
    steps = [{"description": "✉ Your order has been received", "status": S.PENDING},
             {"description": "Label created", "status": S.INFO_RECEIVED},
             {"description": "💬 Thank you for your order", "status": S.PENDING}]
    assert phases.kind_of(steps[0]["description"], S.PENDING) == phases.ORDER
    assert phases.phase_of_kind(phases.ORDER) in phases.ALL and phases.ORDER in phases.KINDS
    assert phases.stages(steps) == [phases.ORDERED, phases.SHIPPED, phases.SHIPPED]
    # A carrier's own step with the same words is not a shop's confirmation: it has no email or message mark.
    assert phases.kind_of("Order received", S.PENDING) != phases.ORDER


def test_a_delivery_inside_one_country_has_no_customs_stage():
    # The shop's address tells: its own ending is the reader's country's. A buyer's own email address in a message does not.
    assert orders.country_of(("IL",), sender="Lamp House <orders@lamp-house-example.co.il>") == "IL"
    assert orders.country_of(("IL",), sender="Far Shop <orders@far-shop-example.com>") is None
    assert orders.country_of(("IL",), text="הזמנתך התקבלה. מייל: dana@mail-example.co.il למעקב: https://www.lamp-house-example.co.il/o/Ab12") == "IL"
    assert orders.country_of(("IL",), text="הזמנתך התקבלה. מייל: dana@mail-example.co.il למעקב: https://far-shop-example.com/o/Ab12") is None
    assert orders.country_of(("GB",), text="Track it: lamp-house-example.co.uk/t/1") == "GB"
    assert orders.country_of((), sender="Lamp House <orders@lamp-house-example.co.il>") is None

    settings.update({"country": "IL"})
    try:
        # An order confirmed from an address inside the country, by email.
        ids, started = mail("קבלה על הזמנה מספר 73910070", "הקבלה על הזמנה מספר 73910070 מצורפת.", "Lamp House",
                            sender="Lamp House <orders@lamp-house-example.co.il>")
        assert started
        local = tracker.get_package(ids[0])
        assert local["domestic"] and local["origin_country"] == "IL" and local["dest_country"] == "IL"
        assert next(p for p in tracker.list_packages() if p["id"] == ids[0])["domestic"]
        # The same from a text message: the link to the shop's own site tells.
        told = sms("LAMPHOUSE", "הזמנתך 73910071 התקבלה. למעקב: https://www.lamp-house-example.co.il/o/Cd34")
        assert tracker.get_package(told["package_id"])["domestic"]
        # A shop whose address says nothing: the line keeps its customs stage.
        ids, started = mail("Order #73910072 is confirmed", "Thank you for your purchase, Dana.", "Far Shop", sender="Far Shop <orders@far-shop-example.com>")
        assert started and not tracker.get_package(ids[0])["domestic"]
        # A message-born order from a plain name, with no link: nothing is known.
        assert not tracker.get_package(sms("FARSHOP", "FarShop: your order 73910073 has been received")["package_id"])["domestic"]
    finally:
        settings.update({"country": ""})

    # A courier inside the country that tells of a parcel by message: the parcel is in the country now.
    courier = sms("SWIFTLY", "שלום, משלוח מספר 739100741 בדרכו אליך וצפוי להגיע תוך 3 ימי עסקים")
    assert courier["result"] == "added" and tracker.get_package(courier["package_id"])["domestic"]
    # What a carrier tells counts for more: two countries, or a step at customs.
    pkg, _ = tracker.add_package("LP00739100000758", store="Far Shop", source="manual")
    assert not tracker.get_package(pkg["id"])["domestic"]
    with db.tx() as c:
        c.execute("UPDATE packages SET origin_country = 'IL', dest_country = 'IL' WHERE id = ?", (pkg["id"],))
    assert tracker.get_package(pkg["id"])["domestic"]
    with db.tx() as c:
        c.execute("INSERT INTO events(package_id, time, description, location, status, carrier) VALUES(?,?,?,?,?,?)",
                  (pkg["id"], _now(), "Held at customs", None, S.CUSTOMS, "Post"))
    assert not tracker.get_package(pkg["id"])["domestic"]
    with db.tx() as c:
        c.execute("UPDATE packages SET origin_country = 'CN', dest_country = 'IL' WHERE id = ?", (pkg["id"],))
    assert not tracker.get_package(pkg["id"])["domestic"]


def test_the_app_draws_five_stages_for_a_delivery_inside_one_country():
    from pathlib import Path
    web = Path(__file__).resolve().parent.parent / "web"
    js, css = (web / "app.js").read_text(encoding="utf-8"), (web / "style.css").read_text(encoding="utf-8")
    assert "p.domestic && stageOf(p) !== 3 ? [0, 1, 2, 4, 5] : [0, 1, 2, 3, 4, 5]" in js      # customs is stage 3 (phases.AT_CUSTOMS)
    assert phases.AT_CUSTOMS == 3
    assert ".track.five::before" in css and ".steps.five" in css
