# Delivery text messages from your phone (ParcelHub Helper)

Couriers and shops send text messages: "your parcel arrived in Israel", "the courier is on the way", "waiting for you at the pickup point". **ParcelHub Helper** is a small Android app that passes those messages to your own ParcelHub, where they become steps in the package's journey.

ParcelHub itself is a web page, and Android does not let a web page read text messages. An installed app can, if you allow it. That is the helper's only job.

Android only. An iPhone does not let any app read text messages.

> **Test version.** The helper is not in an app store yet. Installing it takes a computer and a USB cable (step 1).

## What the helper does, and what it does not

- It reads incoming SMS, and/or notifications from the apps you tick (the messages app, WhatsApp). Both switches start off, and you can turn them off again at any time.
- It sends a message only when it looks like a delivery notice: it has a tracking number, or words such as *parcel*, *courier*, *חבילה*, *שליח*. Sign-in codes and advertisements are never sent. Every other message stays on the phone.
- It talks to one address only: your ParcelHub. Not to GitHub, not to the developer, not to anyone else.
- Its key can do one thing: hand a message to ParcelHub. It cannot read your packages, your settings or anything else.
- It never replies to, deletes or changes a message.
- Its screen lists the last 200 messages it caught and what happened to each one. See [how long messages are kept](#how-long-messages-are-kept).

The source code is in [`helper-android/`](../helper-android) and is short enough to read.

## 1. Install the helper

Download the install file: [ParcelHub-Helper-test.apk](https://github.com/Moriel-Malinski/parcel-hub/raw/helper-builds/ParcelHub-Helper-test.apk). GitHub builds it from the source code in this repository.

Google Play Protect refuses to install, **from the phone itself**, an app from a file that asks to read SMS or notifications. Installing from a computer works:

1. On the phone, turn on USB debugging: *Settings → About phone → Software information*, tap *Build number* seven times, then *Settings → Developer options → USB debugging*.
2. On the computer, get Android's [platform-tools](https://developer.android.com/tools/releases/platform-tools) (they contain the `adb` program).
3. Connect the phone with a USB cable and approve *Allow USB debugging?* on the phone.
4. Run:

   ```
   adb install -r ParcelHub-Helper-test.apk
   ```

You can turn USB debugging off again afterwards.

## 2. Let it read messages

Open **ParcelHub Helper** on the phone. There are two switches, and one of them is enough:

- **Read incoming SMS**: Android asks you to allow *SMS*. This is all you need for messages from couriers.
- **Read message notifications**: Android opens its *Notification access* screen. Use this for WhatsApp. Tick the apps the helper should listen to; it ignores all the others.

If Android says **"Restricted setting"**: open the helper's page in Android's settings (the helper has a button for it), tap the three dots at the top and choose *Allow restricted settings*. Then try again.

On Samsung phones, also keep the helper awake: *Settings → Battery → Background usage limits → Never sleeping apps*, and add ParcelHub Helper. Otherwise the phone may put an app you rarely open to sleep, and it stops catching messages. (The names of these screens differ a little between Android versions.)

## 3. Connect it to ParcelHub

ParcelHub must be version 0.8.0 or newer.

1. On the phone, open ParcelHub and go to *Settings → Messages from the phone*.
2. Press **Connect the helper on this phone**.
3. The helper opens, shows ParcelHub's address and asks you to confirm. Press **Connect**.

That's it. There is no key to copy or type. The phone now appears under *Messages from the phone*.

The helper uses the same address your phone used to open ParcelHub. If you want messages to arrive when you are away from home too, open ParcelHub through its [Tailscale address](TAILSCALE.md) before you press the button.

## 4. What happens to a message

| The message | What ParcelHub does |
|---|---|
| mentions the tracking number or order number of one of your packages | adds it as a step in that package's journey, marked 💬 |
| is about a delivery and has a tracking number ParcelHub doesn't know | adds that package |
| asks for money (tax, customs, a fee) for a parcel that is not in ParcelHub | no package is added; it is listed under *Latest messages* with an "Add package" button, in case the parcel is yours |
| carries a link that imitates an official site, such as the post office's | nothing, or a red "suspected scam" note if it names one of your packages |
| anything else, for example "the courier is on the way" with no number | nothing; it is listed under *Latest messages* as "Not linked to a package" |

A request to pay on one of your packages is shown there with a button to the official site. ParcelHub never opens the link from the message: see [Tax and fees to pay](PAYMENTS.md).

While ParcelHub cannot be reached (you are away without Tailscale, or the computer is asleep), messages wait on the phone and are sent later.

*Settings → Messages from the phone* shows the latest messages that arrived and what was done with each.

## How long messages are kept

| Where | What is kept | Until |
|---|---|---|
| On the phone, in the helper | The last **200** messages it caught, with what happened to each. That includes messages that were never sent to ParcelHub | A newer message pushes the oldest one out. **Clear** empties the list, and uninstalling the helper deletes it |
| In ParcelHub, under *Settings → Messages from the phone → Latest messages* | The last **30** messages that arrived: the time, the sender, the first 140 characters, and what was done with it | A newer message pushes the oldest one out. **Clear list** empties it |
| In ParcelHub, in a package's journey | A message that mentions one of your packages, as a step marked 💬. Up to 300 characters of it | It stays as long as the package does. Deleting the package deletes its steps |

- A message that isn't linked to a package is kept in ParcelHub only in the list of 30.
- To tell a message that arrives twice from a new one, ParcelHub keeps a fingerprint of each message for 15 minutes. A fingerprint is not the text.
- ParcelHub doesn't write the text of messages to its log.
- The copy of your data that is made before each update holds all of the above as it was at that moment.

## Disconnecting

- In ParcelHub: *Settings → Messages from the phone → Disconnect*. The phone's key stops working at once.
- In the helper: **Disconnect**. It goes on showing what it catches, on the phone only, until you turn the switches off.
- Uninstalling the helper deletes everything it kept.

## Good to know

- Android hides notifications that contain sign-in codes from apps like this one. That is fine: the helper never sends such codes anyway.
- The test version is signed with a test key. A later test version may ask you to uninstall the old one first.
