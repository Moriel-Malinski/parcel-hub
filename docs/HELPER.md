# Delivery text messages from your phone (ParcelHub Helper)

Couriers and shops send text messages: "your parcel arrived in Israel", "the courier is on the way", "waiting for you at the pickup point". **ParcelHub Helper** is a small Android app that passes those messages to your own ParcelHub, where they become steps in the package's journey.

ParcelHub itself is a web page, and Android does not let a web page read text messages. An installed app can, if you allow it. That is the helper's only job.

Android only. An iPhone does not let any app read text messages.

> **Test version.** The helper is not in an app store yet. Installing it takes a computer and a USB cable (step 1).

## What the helper does, and what it does not

- It reads incoming SMS, and/or notifications from the apps you tick (the messages app, WhatsApp). Both switches start off, and you can turn them off again at any time.
- It sends a message only when it looks like a delivery notice: it has a tracking number, or words such as *parcel*, *courier*, *חבילה*, *שליח*. From version 0.3 it also sends a shop's word that it got your order ("your order 1234 was received", "thank you for your order"), which is where a delivery starts. Sign-in codes and advertisements are never sent. Every other message stays on the phone.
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
| names a parcel and gives the courier's own number, in the courier's words: "משלוח מספר 123456789", "חבילתך מס' 87654321", "parcel no. 4455667788" | adds that package. Its journey is told by the messages: see [Deliveries inside your country](#deliveries-inside-your-country) |
| is a shop's confirmation of an order and gives the order's number, or is an SMS a company sent under its name: "הזמנתך 1234 התקבלה", "your order #1234 is confirmed", "thank you for your purchase" | adds the order as a package marked "Ordered", with no tracking number yet. The shop's emails and later messages about that order join it, and so does the tracking number when it comes: see [Orders](ORDERS.md). A meal, a ticket and a subscription add nothing |
| has no number, and comes from a sender that has been telling about one open package | adds it as a step in that package's journey |
| has no number, is an SMS a company sent under its name, and says "parcel" plainly: "החבילה שלך נאספה ותגיע בימים הקרובים" | adds a package with no number yet, named after the sender. When that sender tells the number, the package gets it |
| is a notification of the phone's Gmail app, and Gmail is connected to ParcelHub | makes ParcelHub read the mailbox right away. The email itself is what counts: see [Gmail on the phone](#gmail-on-the-phone) |
| asks for money (tax, customs, a fee) for a parcel that is not in ParcelHub | no package is added; it is listed under *Latest messages* with an "Add package" button, in case the parcel is yours |
| carries a link that imitates an official site, such as the post office's | nothing, or a red "suspected scam" note if it names one of your packages |
| anything else: "the courier is on the way" from a number ParcelHub has not heard from, a meal on its way, an advertisement, a sign-in code | nothing; it is listed under *Latest messages* as "Not linked to a package" |

A request to pay on one of your packages is shown there with a button to the official site. ParcelHub never opens the link from the message: see [Tax and fees to pay](PAYMENTS.md).

While ParcelHub cannot be reached (you are away without Tailscale, or the computer is asleep), messages wait on the phone and are sent later.

*Settings → Messages from the phone* shows the latest messages that arrived and what was done with each.

## Who is speaking

An email is written by a shop's system. So is an SMS that a company sends under its own name ("CHEETAH"). ParcelHub takes both at their word.

A chat is written by anybody: a courier's system, a shop's owner, a friend, a family group. So is an SMS from a plain phone number. People ask about a parcel, joke about it, guess where it is, and tell of their own parcels. So such a message is read twice: for what it says, and for how it says it. It is **a person talking** when it has one of these marks:

- laughter ("חחח", "lol", "haha", a laughing face). A parcel, a lorry or a waving hand is no such mark: shops send those;
- a question, in a short message that does not go on to say where to turn (a link, a phone number);
- the words of a chat between people ("אחי", "וואלה", "bro");
- a parcel of the writer's own, or having received or ordered something ("my order came", "קיבלתי");
- a guess ("maybe", "I think", "נראה לי").

What a person says about a parcel is shown, and it is not believed:

| A person's message that… | What ParcelHub does |
|---|---|
| names one of your packages by its number | adds it as a step, marked 💬. The package's status does not move |
| gives a tracking number in a shape that only tracking numbers have (`RR123456785IL`, `LP…`, `1Z…`) | adds that package, with no status. The tracking site says where it is |
| gives a courier's own number, or confirms an order | nothing: those are digits and words that anybody types |
| has no number | nothing. Having once talked about a parcel does not make the sender its courier |

A courier who writes from his own phone is a person too, and his message is news: "the parcel is with me, I am on my way to you" has none of the marks. So "I" alone is no mark.

This has a limit that no rule can lift: a plain sentence that is simply wrong ("your parcel was delivered", with the right number, and nothing else) reads exactly like a true one. The marks catch talk, jokes and questions. Other languages than Hebrew and English are read by laughter and questions only.

## Gmail on the phone

If Gmail is connected to ParcelHub (*Settings → Gmail*), you do not need to tick the Gmail app in the helper: ParcelHub reads the emails themselves, whole, and knows who sent each one.

If you tick it anyway (or listen to all apps), an email reaches ParcelHub twice: as the phone's notification, at once, and from the mailbox. This is what ParcelHub does with the two:

- The notification makes ParcelHub read the mailbox right away instead of at the next full hour. This needs *Check Gmail every hour* to be on.
- Until the email is read, the notification can add a step to a package it names by its number. It starts no package of its own: the email does that.
- Once the email is a step in a package's journey, its notification is not shown beside it. The email is the one that stays, marked ✉.
- An email you send to yourself is no step. A daily digest of your mail, which quotes a shop's subject and its order number, is such an email.
- When *Check Gmail every hour* is off, nobody reads the mailbox by itself, so a notification of the Gmail app is treated like any other message until you press *Scan Gmail now*.

Without Gmail connected to ParcelHub, a notification of the Gmail app is a message like any other, marked "Gmail".

## Deliveries inside your country

A courier that delivers inside one country often tells of a parcel by text message only, and numbers it for itself: a plain run of digits that tracking sites do not know. ParcelHub follows such a parcel by its messages:

- The first message that names the parcel's number adds the package. The sender's name becomes the package's name.
- Later messages with that number become steps of its journey. So do messages without a number from the same sender, as long as that sender is telling about one open package only. With two open packages of one courier, nobody can tell which of them "the courier is on his way" is about, and the message is left under *Latest messages*.
- A number is matched as a whole. `87654321` inside a phone number, or inside another parcel's longer number, is not this parcel.
- Tracking sites are not asked about a courier's own short number (fewer than 12 digits). They mostly do not know it, and a site that guesses a carrier from nine digits can answer with a stranger's parcel. The package's page says that its journey is told by messages.
- A parcel that a courier inside the country tells of meets no customs any more, so its progress line has five stages, without "Customs".
- An order's number ("הזמנה מספר 12345") is not a parcel's number and is never used as one. A shop's confirmation of an order does add the order, with no tracking number yet: see [Orders](ORDERS.md).

What still slips through:

- The helper decides on the phone which messages leave it. A message with an opt-out line ("להסרה") and no tracking number in a shape the helper knows stays on the phone, even when it names a courier's number.
- A helper older than 0.3 keeps a shop's "your order was received" on the phone, because it has no word about a delivery. Open the helper, find the message and press **Send to ParcelHub**, or install the newer helper.
- The same parcel can appear twice: once under the number from the shop's email, and once under the number the local courier gives it in a text message. ParcelHub does not join them, because a wrong guess would hide a parcel. Delete the one you do not need.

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
