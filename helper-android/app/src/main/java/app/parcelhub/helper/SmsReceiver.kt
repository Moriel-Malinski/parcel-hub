package app.parcelhub.helper

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Handler
import android.os.Looper
import android.provider.Telephony
import android.util.Log
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Android calls this for every incoming SMS, but only after you allowed "SMS" for this app.
 * It keeps the sender and the text. It does not reply, delete or change anything.
 */
class SmsReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Telephony.Sms.Intents.SMS_RECEIVED_ACTION) return
        try {
            if (!Prefs(context).smsOn) return
            // A long SMS arrives in several parts: join them.
            val parts = Telephony.Sms.Intents.getMessagesFromIntent(intent) ?: return
            if (parts.isEmpty()) return
            val from = parts[0].displayOriginatingAddress ?: ""
            val text = parts.joinToString("") { it.displayMessageBody ?: "" }
            if (text.isBlank()) return

            val capture = CaptureStore.add(context, System.currentTimeMillis(), CaptureStore.SMS, "", from, text)
            if (capture != null && capture.state == CaptureStore.WAITING) sendInBackground(context.applicationContext)
        } catch (e: Exception) {
            Log.w("ParcelHubHelper", "Could not read an SMS", e)
        }
    }

    /**
     * Sends right away. Android gives a receiver about ten seconds, so after eight it is let go;
     * whatever was not sent by then waits, and Android tries again later (see Sender.retryLater).
     */
    private fun sendInBackground(app: Context) {
        val pending = goAsync()
        val released = AtomicBoolean(false)
        val release = Runnable {
            if (released.compareAndSet(false, true)) pending.finish()
        }
        Thread {
            try {
                Sender.sendNow(app, true)
            } catch (e: Exception) {
                Log.w("ParcelHubHelper", "Could not send", e)
            } finally {
                release.run()
            }
        }.start()
        Handler(Looper.getMainLooper()).postDelayed(release, 8000L)
    }
}
