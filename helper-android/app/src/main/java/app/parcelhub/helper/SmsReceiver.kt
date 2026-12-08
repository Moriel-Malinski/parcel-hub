package app.parcelhub.helper

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.provider.Telephony
import android.util.Log

/**
 * Android calls this for every incoming SMS, but only after you allowed "SMS" for this app.
 * It keeps the sender and the text for the screen. It does not reply, delete or change anything.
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
            CaptureStore.add(context, Capture(System.currentTimeMillis(), CaptureStore.SMS, "", from, text))
        } catch (e: Exception) {
            Log.w("ParcelHubHelper", "Could not read an SMS", e)
        }
    }
}
