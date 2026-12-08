package app.parcelhub.helper

import android.app.job.JobInfo
import android.app.job.JobScheduler
import android.content.ComponentName
import android.content.Context
import android.util.Log
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/**
 * Sends waiting messages to your ParcelHub, and nowhere else: the only address this app ever
 * talks to is the one you connected it to. Everything here must run on a background thread.
 */
object Sender {
    const val REFUSED = "refused"          // ParcelHub does not accept this app's key (disconnected there)
    const val UNREACHABLE = "unreachable"  // no answer: away from home, VPN off, computer asleep

    private const val JOB_ID = 4171
    private const val TAG = "ParcelHubHelper"
    private val lock = Any()

    private enum class Outcome { OK, REFUSED, REJECTED, UNREACHABLE }

    /**
     * Sends what is waiting, and makes sure Android tries again later for what could not be sent.
     * Returns "" when nothing is left waiting, otherwise REFUSED or UNREACHABLE.
     */
    fun sendNow(context: Context, quick: Boolean = false): String {
        val app = context.applicationContext
        retryLater(app)  // the safety net comes first: it stays in place if Android stops the app half-way
        val problem = flush(app, quick)
        if (problem != UNREACHABLE) cancelRetry(app)  // all sent, or refused: trying again would not help
        return problem
    }

    /** Sends everything that is waiting, oldest first. One at a time, also when called from two places. */
    fun flush(context: Context, quick: Boolean = false): String {
        val app = context.applicationContext
        val problem = synchronized(lock) { flushLocked(app, quick) }
        CaptureStore.tellScreen(app)
        return problem
    }

    private fun flushLocked(app: Context, quick: Boolean): String {
        val prefs = Prefs(app)
        if (!prefs.connected) return ""
        val url = prefs.serverUrl
        val key = prefs.serverKey
        var sent = false
        for (capture in CaptureStore.waiting(app)) {
            if (prefs.serverKey != key) return ""  // disconnected or connected anew in the meantime
            val (outcome, reply) = post(url, key, capture, quick)
            when (outcome) {
                Outcome.OK -> {
                    CaptureStore.mark(app, capture.id, CaptureStore.SENT, reply)
                    sent = true
                }
                // ParcelHub could not read this one message: don't let it hold up the others.
                Outcome.REJECTED -> CaptureStore.mark(app, capture.id, CaptureStore.SENT, "rejected|")
                Outcome.REFUSED -> {
                    prefs.lastProblem = REFUSED
                    return REFUSED
                }
                Outcome.UNREACHABLE -> {
                    prefs.lastProblem = UNREACHABLE
                    return UNREACHABLE
                }
            }
        }
        if (sent) prefs.lastProblem = ""
        return ""
    }

    /** Asks Android to run the sending again when there is a network, waiting longer after each failure. */
    fun retryLater(context: Context) {
        try {
            val app = context.applicationContext
            val scheduler = app.getSystemService(Context.JOB_SCHEDULER_SERVICE) as JobScheduler
            val job = JobInfo.Builder(JOB_ID, ComponentName(app, SendJob::class.java))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setMinimumLatency(20_000L)
                .setBackoffCriteria(60_000L, JobInfo.BACKOFF_POLICY_EXPONENTIAL)
                .build()
            scheduler.schedule(job)
        } catch (e: Exception) {
            Log.w(TAG, "Could not plan another attempt", e)
        }
    }

    private fun cancelRetry(context: Context) {
        try {
            val scheduler = context.getSystemService(Context.JOB_SCHEDULER_SERVICE) as JobScheduler
            scheduler.cancel(JOB_ID)
        } catch (e: Exception) {
            Log.w(TAG, "Could not cancel the planned attempt", e)
        }
    }

    /** Asks the ParcelHub at this address whether it accepts this key. "" = yes; else REFUSED or UNREACHABLE. */
    fun ping(url: String, key: String): String {
        return try {
            val connection = open(url, key, "/api/inbox/ping", false)
            try {
                val code = connection.responseCode
                when {
                    code in 200..299 -> {
                        val answer = JSONObject(connection.inputStream.bufferedReader().use { it.readText() })
                        if (answer.optString("name") == "ParcelHub") "" else UNREACHABLE
                    }
                    code == 401 || code == 403 -> REFUSED
                    else -> UNREACHABLE
                }
            } finally {
                connection.disconnect()
            }
        } catch (e: Exception) {
            UNREACHABLE
        }
    }

    private fun open(url: String, key: String, path: String, quick: Boolean): HttpURLConnection {
        val connection = URL(url.trimEnd('/') + path).openConnection() as HttpURLConnection
        connection.connectTimeout = if (quick) 4000 else 8000
        connection.readTimeout = if (quick) 5000 else 10000
        connection.instanceFollowRedirects = false  // the key is for this address only
        connection.useCaches = false
        connection.setRequestProperty("Authorization", "Bearer $key")
        connection.setRequestProperty("Accept", "application/json")
        return connection
    }

    private fun post(url: String, key: String, capture: Capture, quick: Boolean): Pair<Outcome, String> {
        return try {
            val connection = open(url, key, "/api/inbox", quick)
            try {
                connection.requestMethod = "POST"
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", "application/json; charset=utf-8")
                val body = JSONObject()
                    .put("source", capture.source)
                    .put("app", capture.app)
                    .put("sender", capture.from)
                    .put("text", capture.text)
                    .put("time", capture.time)
                    .toString()
                    .toByteArray(Charsets.UTF_8)
                connection.setFixedLengthStreamingMode(body.size)
                connection.outputStream.use { it.write(body) }

                val code = connection.responseCode
                when {
                    code in 200..299 -> {
                        val answer = JSONObject(connection.inputStream.bufferedReader().use { it.readText() })
                        val title = if (answer.isNull("package")) "" else answer.optString("package")
                        Pair(Outcome.OK, answer.optString("result") + "|" + title)
                    }
                    code == 401 || code == 403 -> Pair(Outcome.REFUSED, "")
                    code in 400..499 && code != 408 && code != 429 -> Pair(Outcome.REJECTED, "")
                    else -> Pair(Outcome.UNREACHABLE, "")
                }
            } finally {
                connection.disconnect()
            }
        } catch (e: Exception) {
            Pair(Outcome.UNREACHABLE, "")
        }
    }
}
