package app.parcelhub.helper

import android.Manifest
import android.app.Activity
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
 * The only screen. It switches the two ways of reading messages on and off,
 * helps with Android's permission screens, and lists what was caught.
 */
class MainActivity : Activity() {

    private lateinit var prefs: Prefs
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
    private val timeFormat = SimpleDateFormat("dd/MM HH:mm:ss", Locale.getDefault())

    private val capturesChanged = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            showCaptures()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        prefs = Prefs(this)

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
        findViewById<Button>(R.id.clear).setOnClickListener { CaptureStore.clear(this) }
        findViewById<Button>(R.id.copy).setOnClickListener { copyAll() }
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
    }

    override fun onPause() {
        super.onPause()
        unregisterReceiver(capturesChanged)
    }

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

        updatingScreen = true
        smsSwitch.isChecked = prefs.smsOn
        notifSwitch.isChecked = prefs.notificationsOn
        fromMessages.isChecked = prefs.fromMessagesApp
        fromWhatsApp.isChecked = prefs.fromWhatsApp
        fromAll.isChecked = prefs.fromAllApps
        updatingScreen = false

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

        showCaptures()
    }

    private fun showCaptures() {
        val list = CaptureStore.all(this)
        emptyText.visibility = if (list.isEmpty()) View.VISIBLE else View.GONE
        captureList.removeAllViews()
        for (capture in list) {
            val row = layoutInflater.inflate(R.layout.item_capture, captureList, false)
            row.findViewById<TextView>(R.id.capture_head).text =
                "${timeFormat.format(Date(capture.time))} · ${sourceLabel(capture)}"
            row.findViewById<TextView>(R.id.capture_from).text = capture.from
            row.findViewById<TextView>(R.id.capture_text).text = capture.text
            captureList.addView(row)
        }
    }

    private fun sourceLabel(capture: Capture): String =
        if (capture.source == CaptureStore.SMS) getString(R.string.source_sms)
        else getString(R.string.source_notification, appName(capture.app))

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
    }
}
