# ParcelHub Helper (Android)

A small companion app for ParcelHub. ParcelHub itself is a web page, and Android does not let a web page read text messages. An installed app can, if you allow it.

**This is a test version.** It only shows on its own screen what it catches:

- incoming SMS (needs Android's *SMS* permission), and/or
- notifications from the apps you tick, such as the messages app or WhatsApp (needs Android's *Notification access*).

It has **no internet permission**, so it cannot send anything anywhere. Both switches start off. What it catches is kept in the app's private storage and is deleted when you uninstall the app.

The next version will send the messages you choose to your own ParcelHub, and nowhere else.

## Files

| File | What it does |
|---|---|
| `MainActivity.kt` | The one screen: two switches, help with Android's permission screens, the list of what was caught |
| `SmsReceiver.kt` | Called by Android for each incoming SMS |
| `NotificationWatcher.kt` | Called by Android for each new notification; ignores apps you did not tick |
| `CaptureStore.kt` | Keeps the last 200 caught messages on the phone |
| `Prefs.kt` | The switches |

No libraries are used beyond Kotlin itself.

## Build

GitHub builds the install file on every push to the `android-helper` branch (`.github/workflows/helper-android.yml`) and puts it on the `helper-builds` branch together with the build log.

On your own computer, with the Android SDK installed:

```bash
cd helper-android
gradle assembleDebug        # Gradle 8.9 or newer, Java 17
# result: app/build/outputs/apk/debug/app-debug.apk
```

## Installing a test build

Test builds are installed from a file, not from a store, so Android adds two hurdles:

1. The phone asks whether to allow installing from this source. On Samsung phones, *Auto Blocker* may have to be switched off first.
2. Android blocks the SMS permission and notification access for apps installed from a file. The app explains how to unblock it once (app page → three dots → *Allow restricted settings*).
