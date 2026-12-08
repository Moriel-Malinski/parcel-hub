# ParcelHub Helper (Android)

A small companion app for ParcelHub. ParcelHub itself is a web page, and Android does not let a web page read text messages. An installed app can, if you allow it.

The helper catches delivery text messages on the phone and passes them to **your own ParcelHub**, where they become steps in a package's journey. How to install and connect it: [docs/HELPER.md](../docs/HELPER.md).

**This is a test version.**

## What it does, and what it does not

- It reads incoming SMS (needs Android's *SMS* permission) and/or notifications from the apps you tick, such as the messages app or WhatsApp (needs Android's *Notification access*). Both switches start off.
- It sends a message only when it looks like a delivery notice: it has a tracking number, or words such as *parcel*, *courier*, *חבילה*, *שליח*. Sign-in codes and advertisements are never sent. Every other message stays on the phone.
- It talks to one address only: the ParcelHub you connected it to. There is no other address in the code (see `Sender.kt`).
- The key it holds can do one thing: hand a message to ParcelHub. It cannot read your packages or settings.
- While ParcelHub cannot be reached (away from home, Tailscale off, computer asleep) messages wait on the phone and are sent later.
- The screen lists every caught message and what happened to it. A message that stayed on the phone can be sent by hand.
- What it catches is kept in the app's private storage and is deleted when you uninstall the app. It never replies to, deletes or changes a message.

## Files

| File | What it does |
|---|---|
| `MainActivity.kt` | The one screen: the connection, two switches, help with Android's permission screens, the list of what was caught |
| `SmsReceiver.kt` | Called by Android for each incoming SMS |
| `NotificationWatcher.kt` | Called by Android for each new notification; ignores apps you did not tick |
| `DeliveryFilter.kt` | Decides on the phone whether a message looks like a delivery notice |
| `CaptureStore.kt` | Keeps the last 200 caught messages on the phone, and what happened to each |
| `Sender.kt` | Sends waiting messages to your ParcelHub |
| `SendJob.kt` | Lets Android try again later when ParcelHub could not be reached |
| `Prefs.kt` | The switches and the connection |

No libraries are used beyond Kotlin itself.

## How the connection is made

In ParcelHub, *Settings → Messages from the phone → Connect the helper on this phone* makes a key and opens the helper through a link (`parcelhub-helper://connect?url=…&key=…`). The helper shows the address and asks you to confirm. Nobody has to copy or type the key.

The helper then sends each delivery message as `POST /api/inbox` with the key in the `Authorization` header. ParcelHub answers with what it did: added a step to a package, added a new package, or found no package for it.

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

1. Google Play Protect refuses to install, from the phone itself, an app that asks to read SMS or notifications. Installing from a computer works: connect the phone with a USB cable and run `adb install -r ParcelHub-Helper-test.apk`.
2. Android blocks the SMS permission and notification access for apps installed from a file. The app explains how to unblock it once (app page → three dots → *Allow restricted settings*).
