package app.parcelhub.helper

/**
 * Decides, on the phone, whether a message looks like a delivery notice, or like a shop's word that it
 * got an order (where a delivery starts).
 * Only such messages are sent to ParcelHub. Everything else (bank codes, chats, ads) stays here.
 */
object DeliveryFilter {

    /** Words couriers and shops use, in English and Hebrew. */
    private val WORDS = Regex(
        "\\b(?:parcel|package|shipment|delivery|delivered|courier|tracking|pick ?up|customs|post office)\\b" +
            "|חביל|משלוח|שליח|מסירה|נמסר|איסוף|מכס\\b|דואר(?! אלקטרוני)",
        RegexOption.IGNORE_CASE
    )

    /** Shapes of tracking numbers: RR123456785IL, TMU123456789, LP00123456789012, 1Z..., and similar. */
    private val NUMBER = Regex(
        "\\b(?:[A-Z]{2}\\d{9}[A-Z]{2}|TMU\\d{9,12}|LP\\d{12,16}|1Z[0-9A-Z]{16}|[A-Z]{2,4}\\d{10,20})\\b"
    )

    /**
     * A shop's word that it got an order: "your order 1234 was received", "thank you for your order",
     * "order confirmation". Many shops tell of a new order by text message, before any parcel number
     * exists. ParcelHub reads the message more carefully (server/orders.py, where the wording of each
     * language is kept) and leaves out a meal, a ticket and a subscription.
     */
    private val ORDER = Regex(
        "\\b(?:order|purchase)\\b(?:[^.!?\\n]|\\.(?=\\d)){0,60}\\b(?:confirmed|received|placed)\\b" +
            "|\\border confirmation\\b|\\bthank(?:s| you)\\b[^.!?\\n]{0,24}\\b(?:order|purchase)\\b" +
            "|הזמנ(?:ה|תך|תכם)[^.!?\\n]{0,30}(?:התקבלה|אושרה|נקלטה|בוצעה)|אישור (?:ה)?הזמנ|קבלה (?:עבור|על) (?:ה)?הזמנ" +
            "|תודה[^.!?\\n]{0,12}(?:הזמנ|רכיש|שקנית)" +
            "|bestellbestätigung|auftragsbestätigung|vielen dank für (?:ihre|deine) bestellung" +
            "|confirmation de (?:votre |ta )?commande|merci pour (?:votre|ta) commande" +
            "|confirmaci[oó]n de(?:l| tu| su)? pedido|gracias por (?:tu|su) (?:pedido|compra)" +
            "|conferma (?:del tuo |dell['’]|d['’])ordine|grazie per il tuo (?:ordine|acquisto)" +
            "|confirma[cç][aã]o d[oe] (?:seu |sua )?(?:pedido|encomenda)|obrigad[oa] (?:pelo|pela) (?:seu |sua )?(?:pedido|compra|encomenda)" +
            "|подтверждение заказа|спасибо за (?:заказ|покупку)|заказ[^.!?\\n]{0,30}(?:принят|оформлен|подтвержд[её]н)" +
            "|підтвердження замовлення|дякуємо за (?:замовлення|покупку)|замовлення[^.!?\\n]{0,30}(?:прийнято|оформлено|підтверджено)" +
            "|sipariş onay|siparişiniz[^.!?\\n]{0,30}(?:alındı|alınmıştır|onaylandı)" +
            "|ت[أا]كيد (?:ال)?طلب|تم (?:استلام|ت[أا]كيد) (?:ال)?طلب" +
            "|ऑर्डर[^।.!?\\n]{0,30}(?:कन्फर्म|कंफर्म|पुष्टि|प्राप्त)" +
            "|订单已?(?:确认|提交)|下单成功|訂單已?(?:確認|成立)|ご注文[^。\\n]{0,20}(?:ありがとう|承りました|確認)|주문[^.\\n]{0,10}(?:완료|확인|접수)" +
            "|bestelbevestiging|orderbevestiging|bedankt voor (?:je|uw) bestelling" +
            "|potwierdzenie zamówienia|dziękujemy za (?:złożenie )?zamówieni[ea]" +
            "|orderbekräftelse|beställningsbekräftelse|tack för din (?:beställning|order)",
        RegexOption.IGNORE_CASE
    )

    /** A code for signing in somewhere. Never sent, even when the sender is a courier or the post. */
    private val LOGIN_CODE = Regex(
        "קוד (?:ה)?אימות|קוד חד|סיסמה חד|\\b(?:verification code|one[- ]time|OTP|passcode)\\b",
        RegexOption.IGNORE_CASE
    )

    /** Marks of an advertisement: the opt-out line, coupons, sales. */
    private val AD = Regex(
        "להסרה|הסר\\b|קופון|מבצע|הנחה|\\b(?:unsubscribe|coupon|sale|% ?off)\\b",
        RegexOption.IGNORE_CASE
    )

    fun looksLikeDelivery(text: String): Boolean {
        if (NUMBER.containsMatchIn(text)) return true
        if (LOGIN_CODE.containsMatchIn(text)) return false
        if (AD.containsMatchIn(text)) return false
        return WORDS.containsMatchIn(text) || ORDER.containsMatchIn(text)
    }
}
