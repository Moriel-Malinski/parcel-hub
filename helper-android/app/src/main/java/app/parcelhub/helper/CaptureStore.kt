package app.parcelhub.helper

import android.content.Context
import android.content.Intent
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.UUID

/** One caught message. */
data class Capture(
    val id: String,
    val time: Long,      // when it arrived (milliseconds)
    val source: String,  // CaptureStore.SMS or CaptureStore.NOTIFICATION
    val app: String,     // for a notification: the app that showed it
    val from: String,    // sender (SMS) or the notification's title
    val text: String,
    val state: String,   // KEPT, SKIPPED, WAITING or SENT
    val reply: String,   // after sending: what ParcelHub did with it, as "result|package name"
)

/**
 * What the app caught, newest first, and what happened to each message.
 * Kept in the app's private storage on the phone; uninstalling the app deletes it.
 */
object CaptureStore {
    const val ACTION_CHANGED = "app.parcelhub.helper.CAPTURES_CHANGED"
    const val SMS = "sms"
    const val NOTIFICATION = "notification"

    const val KEPT = "kept"        // caught while not connected to ParcelHub: only shown here
    const val SKIPPED = "skipped"  // does not look like a delivery notice: stays on the phone
    const val WAITING = "waiting"  // on its way to ParcelHub
    const val SENT = "sent"

    private const val FILE = "captures.json"
    private const val MAX = 200
    private const val REPEAT_WINDOW = 120_000L
    private val SPACES = Regex("\\s+")
    private val lock = Any()

    fun all(context: Context): List<Capture> = synchronized(lock) { read(context) }

    /** Messages still to be sent, oldest first. */
    fun waiting(context: Context): List<Capture> =
        synchronized(lock) { read(context).filter { it.state == WAITING }.reversed() }

    /**
     * Stores a new message and decides what happens to it.
     * Returns the stored message, or null when it was a repeat of one that is already here.
     */
    fun add(context: Context, time: Long, source: String, app: String, from: String, text: String): Capture? {
        val prefs = Prefs(context)
        val state = when {
            !prefs.connected -> KEPT
            prefs.forwardAll || DeliveryFilter.looksLikeDelivery(text) -> WAITING
            else -> SKIPPED
        }
        val capture = Capture(UUID.randomUUID().toString(), time, source, app, from, text, state, "")
        val stored = synchronized(lock) {
            val list = read(context).toMutableList()
            if (list.any { isRepeat(it, capture) }) {
                false
            } else {
                list.add(0, capture)
                write(context, list.take(MAX))
                true
            }
        }
        if (!stored) return null
        tellScreen(context)
        return capture
    }

    /** Notes the outcome of sending one message. */
    fun mark(context: Context, id: String, state: String, reply: String) {
        synchronized(lock) {
            write(context, read(context).map { if (it.id == id) it.copy(state = state, reply = reply) else it })
        }
        tellScreen(context)
    }

    /** The "Send to ParcelHub" button: puts one message that was only kept here in the line for sending. */
    fun queue(context: Context, id: String) = mark(context, id, WAITING, "")

    /** After disconnecting, nothing is on its way any more. */
    fun releaseWaiting(context: Context) {
        synchronized(lock) {
            write(context, read(context).map { if (it.state == WAITING) it.copy(state = KEPT) else it })
        }
        tellScreen(context)
    }

    fun clear(context: Context) {
        synchronized(lock) { File(context.filesDir, FILE).delete() }
        tellScreen(context)
    }

    /** Lets the open screen redraw itself. The signal stays inside this app. */
    fun tellScreen(context: Context) {
        context.sendBroadcast(Intent(ACTION_CHANGED).setPackage(context.packageName))
    }

    /**
     * The same message again: an app that posts its notification a second time,
     * or an SMS and the messages app's notification about that SMS.
     */
    private fun isRepeat(old: Capture, new: Capture): Boolean {
        if (kotlin.math.abs(new.time - old.time) > REPEAT_WINDOW) return false
        val a = squeeze(old.text)
        val b = squeeze(new.text)
        if (old.source == new.source && old.app == new.app) return old.from == new.from && a == b
        if (a == b) return true
        // By two routes the text can differ a little: a notification may be cut short.
        val shorter = (if (a.length <= b.length) a else b).trimEnd('…', '.', ' ')
        val longer = if (a.length <= b.length) b else a
        return shorter.length >= 20 && longer.startsWith(shorter)
    }

    private fun squeeze(text: String): String = text.trim().replace(SPACES, " ")

    private fun read(context: Context): List<Capture> {
        val file = File(context.filesDir, FILE)
        if (!file.exists()) return emptyList()
        return try {
            val array = JSONArray(file.readText())
            (0 until array.length()).map { i ->
                val o = array.getJSONObject(i)
                val time = o.optLong("time")
                val text = o.optString("text")
                Capture(
                    // messages stored by the first test version have no id and no state
                    o.optString("id").ifEmpty { "old-" + time + "-" + text.hashCode() },
                    time, o.optString("source"), o.optString("app"), o.optString("from"), text,
                    o.optString("state").ifEmpty { KEPT }, o.optString("reply")
                )
            }
        } catch (e: Exception) {
            emptyList()
        }
    }

    private fun write(context: Context, list: List<Capture>) {
        val array = JSONArray()
        for (c in list) {
            array.put(
                JSONObject()
                    .put("id", c.id)
                    .put("time", c.time)
                    .put("source", c.source)
                    .put("app", c.app)
                    .put("from", c.from)
                    .put("text", c.text)
                    .put("state", c.state)
                    .put("reply", c.reply)
            )
        }
        File(context.filesDir, FILE).writeText(array.toString())
    }
}
