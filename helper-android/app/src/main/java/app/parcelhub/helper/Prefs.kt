package app.parcelhub.helper

import android.content.Context
import android.provider.Telephony

/** The app's few switches and its link to ParcelHub. Everything that reads messages starts switched off. */
class Prefs(context: Context) {
    private val app = context.applicationContext
    private val sp = app.getSharedPreferences("settings", Context.MODE_PRIVATE)

    /** Catch incoming SMS (also needs Android's SMS permission). */
    var smsOn: Boolean
        get() = sp.getBoolean("sms_on", false)
        set(value) = sp.edit().putBoolean("sms_on", value).apply()

    /** Catch notifications (also needs Android's "Notification access"). */
    var notificationsOn: Boolean
        get() = sp.getBoolean("notifications_on", false)
        set(value) = sp.edit().putBoolean("notifications_on", value).apply()

    var fromMessagesApp: Boolean
        get() = sp.getBoolean("from_messages", true)
        set(value) = sp.edit().putBoolean("from_messages", value).apply()

    var fromWhatsApp: Boolean
        get() = sp.getBoolean("from_whatsapp", false)
        set(value) = sp.edit().putBoolean("from_whatsapp", value).apply()

    var fromAllApps: Boolean
        get() = sp.getBoolean("from_all", false)
        set(value) = sp.edit().putBoolean("from_all", value).apply()

    // ---- the link to your ParcelHub ----

    /** Address of your ParcelHub, for example https://my-computer.tailnet.ts.net. Empty = not connected. */
    var serverUrl: String
        get() = sp.getString("server_url", "") ?: ""
        set(value) = sp.edit().putString("server_url", value).apply()

    /** The key ParcelHub gave this app. It only lets the app hand in messages. */
    var serverKey: String
        get() = sp.getString("server_key", "") ?: ""
        set(value) = sp.edit().putString("server_key", value).apply()

    val connected: Boolean
        get() = serverUrl.isNotEmpty() && serverKey.isNotEmpty()

    /** Send every caught message, even one that does not look like a delivery notice. For testing. */
    var forwardAll: Boolean
        get() = sp.getBoolean("forward_all", false)
        set(value) = sp.edit().putBoolean("forward_all", value).apply()

    /** "" = the last attempt worked; otherwise Sender.REFUSED or Sender.UNREACHABLE. */
    var lastProblem: String
        get() = sp.getString("last_problem", "") ?: ""
        set(value) = sp.edit().putString("last_problem", value).apply()

    fun disconnect() {
        sp.edit().remove("server_url").remove("server_key").remove("last_problem").remove("forward_all").apply()
    }

    /** Should a notification that came from this app be caught? */
    fun wants(packageName: String): Boolean {
        if (fromAllApps) return true
        if (fromWhatsApp && packageName in WHATSAPP) return true
        if (fromMessagesApp && packageName in messagesApps()) return true
        return false
    }

    /** The phone's SMS apps: the one set as default, plus Samsung's and Google's. */
    private fun messagesApps(): Set<String> {
        val apps = HashSet(KNOWN_MESSAGES_APPS)
        try {
            Telephony.Sms.getDefaultSmsPackage(app)?.let { apps.add(it) }
        } catch (e: Exception) {
            // a tablet without SMS: keep the known names
        }
        return apps
    }

    companion object {
        private val WHATSAPP = setOf("com.whatsapp", "com.whatsapp.w4b")
        private val KNOWN_MESSAGES_APPS = setOf("com.samsung.android.messaging", "com.google.android.apps.messaging")
    }
}
