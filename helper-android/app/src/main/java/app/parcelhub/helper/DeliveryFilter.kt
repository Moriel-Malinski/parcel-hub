package app.parcelhub.helper

/**
 * Decides, on the phone, whether a message looks like a delivery notice.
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
        return WORDS.containsMatchIn(text) && !AD.containsMatchIn(text)
    }
}
