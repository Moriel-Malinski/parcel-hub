package app.parcelhub.helper

import android.app.Notification
import android.app.Person
import android.os.Build
import android.os.Bundle
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log

/**
 * Android calls this for every new notification, but only after you switched on
 * "Notification access" for this app. Notifications from apps you did not pick are ignored
 * right here and never stored. It never dismisses or answers a notification.
 */
class NotificationWatcher : NotificationListenerService() {

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        try {
            if (sbn == null || sbn.packageName == packageName) return
            val prefs = Prefs(this)
            if (!prefs.notificationsOn || !prefs.wants(sbn.packageName)) return

            val notification = sbn.notification ?: return
            // Skip "3 new messages" group headers and permanent notifications (calls, music...).
            val isGroupHeader = (notification.flags and Notification.FLAG_GROUP_SUMMARY) != 0
            if (isGroupHeader || sbn.isOngoing) return
            val extras = notification.extras ?: return

            var title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString() ?: ""
            var text = (extras.getCharSequence(Notification.EXTRA_BIG_TEXT)
                ?: extras.getCharSequence(Notification.EXTRA_TEXT))?.toString() ?: ""

            // Chat-style notifications list their messages one by one: take the newest.
            @Suppress("DEPRECATION")
            val newest = extras.getParcelableArray(Notification.EXTRA_MESSAGES)?.lastOrNull() as? Bundle
            if (newest != null) {
                newest.getCharSequence("text")?.toString()?.takeIf { it.isNotBlank() }?.let { text = it }
                senderOf(newest)?.takeIf { it.isNotBlank() }?.let { title = it }
            }

            if (text.isBlank()) return
            val capture = CaptureStore.add(this, sbn.postTime, CaptureStore.NOTIFICATION, sbn.packageName, title, text)
            if (capture != null && capture.state == CaptureStore.WAITING) {
                val app = applicationContext
                Thread {
                    try {
                        Sender.sendNow(app)
                    } catch (e: Exception) {
                        Log.w("ParcelHubHelper", "Could not send", e)
                    }
                }.start()
            }
        } catch (e: Exception) {
            Log.w("ParcelHubHelper", "Could not read a notification", e)
        }
    }

    @Suppress("DEPRECATION")
    private fun senderOf(message: Bundle): String? {
        val plain = message.getCharSequence("sender")?.toString()
        if (plain != null) return plain
        if (Build.VERSION.SDK_INT >= 28) {
            val person: Person? = message.getParcelable("sender_person")
            return person?.name?.toString()
        }
        return null
    }
}
