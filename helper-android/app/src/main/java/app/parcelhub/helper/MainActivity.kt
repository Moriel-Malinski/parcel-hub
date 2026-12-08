package app.parcelhub.helper

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.BroadcastReceiver
import android.content.ClipData
import android.content.ClipboardManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.View
import android.widget.Button
import android.widget.CheckBox
import android.widget.LinearLayout
import android.widget.Switch
import android.widget.TextView
import android.widget.Toast
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * The only screen. It shows the connection to ParcelHub, switches the two ways of reading
 * messages on and off, helps with Android's permission screens, and lists what was caught
 * and what happened to each message.
 */
class MainActivity : Activity() {

    private lateinit var prefs: Prefs
    private lateinit var connStatus: TextView
    private lateinit var connButtons: LinearLayout
    private lateinit var connNote: TextView
    private lateinit var forwardAll: CheckBox
    private lateinit var smsSwitch: Switch
    private lateinit var smsStatus: TextView
    private lateinit var smsAllow: Button
    private lateinit var notifSwitch: Switch
    private lateinit var notifStatus: TextView
    private lateinit var notifOpen: Button
    private lateinit var notifApps: LinearLayout
    private lateinit var fromMessages: CheckBox
    private lateinit var fromWhatsApp: CheckBox
    private lateinit var fromAll: CheckBox
    private lateinit var restrictedBox: LinearLayout
    private lateinit var captureList: LinearLayout
    private lateinit var emptyText: TextView

    /** True while the code itself moves the switches, so that is not mistaken for a tap. */
    private var updatingScreen = false
    private var dialog: AlertDialog? = null
    private val timeFormat = SimpleDateFormat("dd/MM HH:mm:ss", Locale.getDefault())

    private val capturesChanged = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            showState()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        prefs = Prefs(this)

        connStatus = findViewById(R.id.conn_status)
        connButtons = findViewById(R.id.conn_buttons)
        connNote = findViewById(R.id.conn_note)
        forwardAll = findViewById(R.id.forward_all)
        smsSwitch = findViewById(R.id.sms_switch)
        smsStatus = findViewById(R.id.sms_status)
        smsAllow = findViewById(R.id.sms_allow)
        notifSwitch = findViewById(R.id.notif_switch)
        notifStatus = findViewById(R.id.notif_status)
        notifOpen = findViewById(R.id.notif_open)
        notifApps = findViewById(R.id.notif_apps)
        fromMessages = findViewById(R.id.from_messages)
        fromWhatsApp = findViewById(R.id.from_whatsapp)
        fromAll = findViewById(R.id.from_all)
        restrictedBox = findViewById(R.id.restricted_box)
        captureList = findViewById(R.id.capture_list)
        emptyText = findViewById(R.id.empty_text)

        findViewById<Button>(R.id.conn_test).setOnClickListener { testConnection() }
        findViewById<Button>(R.id.conn_disconnect).setOnClickListener { askDisconnect() }
        forwardAll.setOnCheckedChangeListener { _, on ->
            if (!updatingScreen) prefs.forwardAll = on
        }

        smsSwitch.setOnCheckedChangeListener { _, on ->
            if (!updatingScreen) {
                prefs.smsOn = on
                if (on && !hasSmsPermission()) askSmsPermission()
                showState()
            }
        }
        smsAllow.setOnClickListener { askSmsPermission() }

        notifSwitch.setOnCheckedChangeListener { _, on ->
            if (!updatingScreen) {
                prefs.notificationsOn = on
                if (on && !hasNotificationAccess()) openNotificationAccess()
                showState()
            }
        }
        notifOpen.setOnClickListener { openNotificationAccess() }

        fromMessages.setOnCheckedChangeListener { _, on ->
            if (!updatingScreen) prefs.fromMessagesApp = on
        }
        fromWhatsApp.setOnCheckedChangeListener { _, on ->
            if (!updatingScreen) prefs.fromWhatsApp = on
        }
        fromAll.setOnCheckedChangeListener { _, on ->
            if (!updatingScreen) prefs.fromAllApps = on
        }

        findViewById<Button>(R.id.app_info).setOnClickListener { openAppInfo() }
        findViewById<Button>(R.id.battery_open).setOnClickListener { openAppInfo() }
        findViewById<TextView>(R.id.version_text).text = getString(R.string.version, versionName())
        findViewById<Button>(R.id.clear).setOnClickListener { CaptureStore.clear(this) }
        findViewById<Button>(R.id.copy).setOnClickListener { copyAll() }

        // Opened by the connect button in ParcelHub? (Not again when the screen is only redrawn.)
        if (savedInstanceState == null) handleLink(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleLink(intent)
    }

    override fun onResume() {
        super.onResume()
        val filter = IntentFilter(CaptureStore.ACTION_CHANGED)
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(capturesChanged, filter, Context.RECEIVER_NOT_EXPORTED)
        } else {
            registerReceiver(capturesChanged, filter)
        }
        showState()  // permissions may have changed while the Settings screens were open

        // Messages that could not be sent earlier get another try whenever the app is opened.
        if (prefs.connected && CaptureStore.waiting(this).isNotEmpty()) {
            val app = applicationContext
            Thread { Sender.sendNow(app) }.start()
        }
    }

    override fun onPause() {
        super.onPause()
        unregisterReceiver(capturesChanged)
    }

    override fun onDestroy() {
        dialog?.dismiss()
        dialog = null
        super.onDestroy()
    }

    // ---- Connection to ParcelHub -----------------------------------------------------------

    /**
     * The connect button in ParcelHub opens this app with a link that carries ParcelHub's
     * address and a key. Nothing is saved before you confirm it here.
     */
    private fun handleLink(intent: Intent?) {
        if (intent == null || intent.action != Intent.ACTION_VIEW) return
        // Reopened from the recent-apps list: Android replays the old link. That is not a new request.
        if ((intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0) return
        val data = intent.data ?: return
        if (data.scheme != LINK_SCHEME || data.host != LINK_HOST) return
        var url: String? = null
        var key = ""
        try {
            url = cleanAddress(data.getQueryParameter("url"))
            key = (data.getQueryParameter("key") ?: "").trim()
        } catch (e: Exception) {
            // not a link this app understands
        }
        if (url == null || !KEY_SHAPE.matches(key)) {
            Toast.makeText(this, R.string.link_bad, Toast.LENGTH_LONG).show()
            return
        }
        askConnect(url, key)
    }

    /** Returns a plain address such as https://my-computer.example.ts.net, or null for anything else. */
    private fun cleanAddress(raw: String?): String? {
        val uri = Uri.parse((raw ?: "").trim())
        val scheme = (uri.scheme ?: "").lowercase(Locale.ROOT)
        val host = uri.host ?: ""
        if ((scheme != "http" && scheme != "https") || host.isEmpty() || uri.userInfo != null) return null
        val path = uri.path ?: ""
        if ((path.isNotEmpty() && path != "/") || uri.query != null || uri.fragment != null) return null
        val port = if (uri.port > 0) ":" + uri.port else ""
        return "$scheme://$host$port"
    }

    private fun askConnect(url: String, key: String) {
        val text = StringBuilder(getString(R.string.link_text, url))
        if (prefs.connected && prefs.serverUrl != url) {
            text.append("\n\n").append(getString(R.string.link_replaces, prefs.serverUrl))
        }
        if (url.startsWith("http://")) text.append("\n\n").append(getString(R.string.link_http))
        show(
            AlertDialog.Builder(this)
                .setTitle(R.string.link_title)
                .setMessage(text.toString())
                .setPositiveButton(R.string.link_connect) { _, _ -> connect(url, key) }
                .setNegativeButton(R.string.cancel, null)
        )
    }

    /** Checks that the ParcelHub at this address answers and accepts the key, and only then saves them. */
    private fun connect(url: String, key: String) {
        Toast.makeText(this, R.string.link_checking, Toast.LENGTH_SHORT).show()
        val app = applicationContext
        Thread {
            val problem = Sender.ping(url, key)
            if (problem.isEmpty()) {
                val saved = Prefs(app)
                saved.serverUrl = url
                saved.serverKey = key
                saved.lastProblem = ""
            }
            runOnUiThread {
                if (!isFinishing && !isDestroyed) {
                    if (problem.isEmpty()) {
                        Toast.makeText(this, R.string.link_done, Toast.LENGTH_LONG).show()
                        showState()
                    } else {
                        val message =
                            if (problem == Sender.REFUSED) getString(R.string.link_failed_refused)
                            else getString(R.string.link_failed_unreachable, url)
                        show(
                            AlertDialog.Builder(this)
                                .setTitle(R.string.link_failed_title)
                                .setMessage(message)
                                .setPositiveButton(R.string.ok, null)
                        )
                    }
                }
            }
            if (problem.isEmpty()) Sender.sendNow(app)  // messages that were waiting for a working connection
        }.start()
    }

    private fun testConnection() {
        if (!prefs.connected) return
        val app = applicationContext
        val url = prefs.serverUrl
        val key = prefs.serverKey
        Toast.makeText(this, R.string.link_checking, Toast.LENGTH_SHORT).show()
        Thread {
            val problem = Sender.ping(url, key)
            val saved = Prefs(app)
            if (saved.serverKey == key) saved.lastProblem = problem
            runOnUiThread {
                if (!isFinishing && !isDestroyed) {
                    val message = when (problem) {
                        "" -> R.string.test_ok
                        Sender.REFUSED -> R.string.test_refused
                        else -> R.string.test_unreachable
                    }
                    Toast.makeText(this, message, Toast.LENGTH_LONG).show()
                    showState()
                }
            }
            if (problem.isEmpty()) Sender.sendNow(app)
        }.start()
    }

    private fun askDisconnect() {
        show(
            AlertDialog.Builder(this)
                .setTitle(R.string.disconnect_title)
                .setMessage(R.string.disconnect_text)
                .setPositiveButton(R.string.conn_disconnect) { _, _ ->
                    prefs.disconnect()
                    CaptureStore.releaseWaiting(this)
                    showState()
                }
                .setNegativeButton(R.string.cancel, null)
        )
    }

    /** The "Send to ParcelHub" button next to one message. */
    private fun sendOne(id: String) {
        CaptureStore.queue(this, id)
        val app = applicationContext
        Thread {
            val problem = Sender.sendNow(app)
            runOnUiThread {
                if (!isFinishing && !isDestroyed) {
                    if (problem.isNotEmpty()) {
                        val message =
                            if (problem == Sender.REFUSED) R.string.test_refused else R.string.test_unreachable
                        Toast.makeText(this, message, Toast.LENGTH_LONG).show()
                    }
                    showState()
                }
            }
        }.start()
    }

    private fun show(builder: AlertDialog.Builder) {
        dialog?.dismiss()
        dialog = builder.show()
    }

    private fun hostOf(url: String): String = Uri.parse(url).host ?: url

    // ---- SMS -------------------------------------------------------------------------------

    private fun hasSmsPermission(): Boolean =
        checkSelfPermission(Manifest.permission.RECEIVE_SMS) == PackageManager.PERMISSION_GRANTED

    private fun askSmsPermission() {
        requestPermissions(arrayOf(Manifest.permission.RECEIVE_SMS), REQUEST_SMS)
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == REQUEST_SMS) showState()
    }

    // ---- Notifications ---------------------------------------------------------------------

    private fun watcher() = ComponentName(this, NotificationWatcher::class.java)

    private fun hasNotificationAccess(): Boolean {
        val enabled = Settings.Secure.getString(contentResolver, "enabled_notification_listeners") ?: return false
        return enabled.split(":").any { ComponentName.unflattenFromString(it) == watcher() }
    }

    /** Opens Android's own screen where notification access is switched on and off. */
    private fun openNotificationAccess() {
        if (Build.VERSION.SDK_INT >= 30) {
            try {
                startActivity(
                    Intent(Settings.ACTION_NOTIFICATION_LISTENER_DETAIL_SETTINGS)
                        .putExtra(Settings.EXTRA_NOTIFICATION_LISTENER_COMPONENT_NAME, watcher().flattenToString())
                )
                return
            } catch (e: Exception) {
                // this phone has no such screen: open the full list instead
            }
        }
        open(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
    }

    // ---- Shared ----------------------------------------------------------------------------

    private fun openAppInfo() {
        open(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$packageName")))
    }

    private fun versionName(): String =
        try {
            packageManager.getPackageInfo(packageName, 0).versionName ?: ""
        } catch (e: Exception) {
            ""
        }

    private fun open(intent: Intent) {
        try {
            startActivity(intent)
        } catch (e: Exception) {
            Toast.makeText(this, R.string.cannot_open, Toast.LENGTH_LONG).show()
        }
    }

    private fun showState() {
        val sms = hasSmsPermission()
        val access = hasNotificationAccess()
        val connected = prefs.connected
        val host = hostOf(prefs.serverUrl)

        updatingScreen = true
        smsSwitch.isChecked = prefs.smsOn
        notifSwitch.isChecked = prefs.notificationsOn
        fromMessages.isChecked = prefs.fromMessagesApp
        fromWhatsApp.isChecked = prefs.fromWhatsApp
        fromAll.isChecked = prefs.fromAllApps
        forwardAll.isChecked = prefs.forwardAll
        updatingScreen = false

        var status = when {
            !connected -> getString(R.string.conn_none)
            prefs.lastProblem == Sender.REFUSED -> getString(R.string.conn_refused, host)
            prefs.lastProblem == Sender.UNREACHABLE -> getString(R.string.conn_unreachable, host)
            else -> getString(R.string.conn_ok, host)
        }
        if (connected && !prefs.smsOn && !prefs.notificationsOn) {
            status += "\n\n" + getString(R.string.conn_nothing_on)
        }
        connStatus.text = status
        val whenConnected = if (connected) View.VISIBLE else View.GONE
        connButtons.visibility = whenConnected
        connNote.visibility = whenConnected
        forwardAll.visibility = whenConnected

        smsStatus.setText(
            when {
                !prefs.smsOn -> R.string.status_off
                sms -> R.string.sms_ready
                else -> R.string.sms_blocked
            }
        )
        smsAllow.visibility = if (prefs.smsOn && !sms) View.VISIBLE else View.GONE

        notifStatus.setText(
            when {
                !prefs.notificationsOn -> R.string.status_off
                access -> R.string.notif_ready
                else -> R.string.notif_blocked
            }
        )
        notifOpen.visibility = if (prefs.notificationsOn && !access) View.VISIBLE else View.GONE
        notifApps.visibility = if (prefs.notificationsOn) View.VISIBLE else View.GONE

        // Android blocks both permissions for an app installed from a file until it is unblocked once.
        val waiting = (prefs.smsOn && !sms) || (prefs.notificationsOn && !access)
        restrictedBox.visibility = if (waiting) View.VISIBLE else View.GONE

        showCaptures(connected)
    }

    private fun showCaptures(connected: Boolean) {
        val list = CaptureStore.all(this)
        emptyText.visibility = if (list.isEmpty()) View.VISIBLE else View.GONE
        captureList.removeAllViews()
        for (capture in list) {
            val row = layoutInflater.inflate(R.layout.item_capture, captureList, false)
            row.findViewById<TextView>(R.id.capture_head).text =
                "${timeFormat.format(Date(capture.time))} · ${sourceLabel(capture)}"
            row.findViewById<TextView>(R.id.capture_from).text = capture.from
            row.findViewById<TextView>(R.id.capture_text).text = capture.text
            row.findViewById<TextView>(R.id.capture_state).text = stateLabel(capture)

            // A message that stayed on the phone can still be sent by hand.
            val send = row.findViewById<Button>(R.id.capture_send)
            val stayedHere = capture.state == CaptureStore.KEPT || capture.state == CaptureStore.SKIPPED
            send.visibility = if (connected && stayedHere) View.VISIBLE else View.GONE
            val id = capture.id
            send.setOnClickListener { sendOne(id) }
            captureList.addView(row)
        }
    }

    private fun sourceLabel(capture: Capture): String =
        if (capture.source == CaptureStore.SMS) getString(R.string.source_sms)
        else getString(R.string.source_notification, appName(capture.app))

    /** What happened to a message, in words. */
    private fun stateLabel(capture: Capture): String {
        if (capture.state == CaptureStore.WAITING) return getString(R.string.state_waiting)
        if (capture.state == CaptureStore.SKIPPED) return getString(R.string.state_skipped)
        if (capture.state != CaptureStore.SENT) return getString(R.string.state_kept)
        // ParcelHub's answer was stored as "result|package name"
        val result = capture.reply.substringBefore('|')
        val title = capture.reply.substringAfter('|', "")
        return when (result) {
            "step" -> getString(R.string.state_sent_step, title)
            "added" -> getString(R.string.state_sent_added, title)
            "ignored" -> getString(R.string.state_sent_ignored)
            "double" -> getString(R.string.state_sent_double)
            "rejected" -> getString(R.string.state_rejected)
            else -> getString(R.string.state_sent)
        }
    }

    private fun appName(packageName: String): String =
        try {
            packageManager.getApplicationLabel(packageManager.getApplicationInfo(packageName, 0)).toString()
        } catch (e: Exception) {
            packageName
        }

    /** Puts everything that was caught on the clipboard, so you can paste it wherever you choose. */
    private fun copyAll() {
        val list = CaptureStore.all(this)
        if (list.isEmpty()) {
            Toast.makeText(this, R.string.nothing_to_copy, Toast.LENGTH_SHORT).show()
            return
        }
        val text = list.joinToString("\n\n") {
            "${timeFormat.format(Date(it.time))} | ${sourceLabel(it)} | ${it.from}\n${it.text}"
        }
        val clipboard = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        clipboard.setPrimaryClip(ClipData.newPlainText(getString(R.string.app_name), text))
        Toast.makeText(this, R.string.copied, Toast.LENGTH_SHORT).show()
    }

    private companion object {
        const val REQUEST_SMS = 1
        const val LINK_SCHEME = "parcelhub-helper"
        const val LINK_HOST = "connect"

        /** The shape of the key ParcelHub hands out for this app. */
        val KEY_SHAPE = Regex("phh_[A-Za-z0-9_-]{20,100}")
    }
}
