package app.parcelhub.helper

import android.content.Context
import android.content.Intent
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/** One caught message. */
data class Capture(
    val time: Long,      // when it arrived (milliseconds)
    val source: String,  // CaptureStore.SMS or CaptureStore.NOTIFICATION
    val app: String,     // for a notification: the app that showed it
    val from: String,    // sender (SMS) or the notification's title
    val text: String,
)

/**
 * What the app caught, newest first.
 * Kept in the app's private storage on the phone and nowhere else; uninstalling the app deletes it.
 */
object CaptureStore {
    const val ACTION_CHANGED = "app.parcelhub.helper.CAPTURES_CHANGED"
    const val SMS = "sms"
    const val NOTIFICATION = "notification"

    private const val FILE = "captures.json"
    private const val MAX = 200
    private val lock = Any()

    fun all(context: Context): List<Capture> = synchronized(lock) { read(context) }

    fun add(context: Context, capture: Capture) {
        synchronized(lock) {
            val list = read(context).toMutableList()
            // Apps often post the same notification again when it updates: keep one copy.
            val latest = list.firstOrNull { it.source == capture.source && it.app == capture.app }
            if (latest != null && latest.from == capture.from && latest.text == capture.text &&
                capture.time - latest.time < 60_000
            ) {
                return
            }
            list.add(0, capture)
            write(context, list.take(MAX))
        }
        tellScreen(context)
    }

    fun clear(context: Context) {
        synchronized(lock) { File(context.filesDir, FILE).delete() }
        tellScreen(context)
    }

    /** Lets the open screen redraw itself. The message stays inside this app. */
    private fun tellScreen(context: Context) {
        context.sendBroadcast(Intent(ACTION_CHANGED).setPackage(context.packageName))
    }

    private fun read(context: Context): List<Capture> {
        val file = File(context.filesDir, FILE)
        if (!file.exists()) return emptyList()
        return try {
            val array = JSONArray(file.readText())
            (0 until array.length()).map { i ->
                val o = array.getJSONObject(i)
                Capture(o.optLong("time"), o.optString("source"), o.optString("app"), o.optString("from"), o.optString("text"))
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
                    .put("time", c.time)
                    .put("source", c.source)
                    .put("app", c.app)
                    .put("from", c.from)
                    .put("text", c.text)
            )
        }
        File(context.filesDir, FILE).writeText(array.toString())
    }
}
