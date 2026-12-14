# Changelog

ParcelHub reads this file to show "What's new" before you update. Newest first.
Format: `## <version> — <title>` followed by `- ` bullet lines.

## 0.18.0 — Who is speaking: a notice, or a person talking
- An email and a company's own SMS are written by a system. A chat (WhatsApp, Telegram) and an SMS from a plain phone number are written by anybody: a courier, a shop's owner, a friend, a family group. People joke about a parcel, ask about it and guess where it is. Until now such a message was believed like any other when it named a package
- A message from a chat or a plain phone number is now also read for how it speaks. Laughter, a question, the words of a chat, a parcel of the writer's own and a guess are the marks of a person talking
- What a person says is shown and not believed. Naming one of your packages by its number, it is a step in that journey, and the status does not move. It starts no order and no package under a courier's own number. With no number it does nothing, and having talked about a parcel does not make the sender its courier
- A tracking number in a shape that only tracking numbers have still adds its package, even from a friend. The tracking site says where it is, not the message
- A courier who writes from his own phone is believed as before: "I" is no mark of talk
- After the update, a step of the last 30 days in which a person was talking, and which was believed, says nothing any more. A package that it marked as delivered stays delivered
- What no rule can tell: a plain sentence that is simply wrong reads like a true one

## 0.17.1 — Orders that are not parcels
- A message in a chat (WhatsApp, Telegram) adds an order only when it gives the order's number. "Your order was approved" with no number added an order from any chat that has a name, and in a chat that is said of a booking, a table and a ride as well. With the helper set to pass every message on, each of them reached ParcelHub. An SMS that a company sent under its own name still needs no number
- A meal is no longer left as an order. A restaurant's own text message says only "order 1234 received", so it still adds the order. When the email of that order, or the phone's notification of it, comes from a name that says what is served (a food app, "Maya's Burgers", `mayasburgers@…`, "פיצה רומא"), the order is taken away again and its number is remembered, whichever of the two comes first
- Only an order that is still as it began is taken away: "Ordered", no tracking number, no photo of yours. A word about food in a text takes nothing away, and neither does a chat's name
- After the update, the orders that the older rules added and these would not are taken away by themselves, on the same condition. Emails and kept messages are read again once
- A restaurant whose name says nothing of food still looks like a shop. Delete its order, and that order is not added again

## 0.17.0 — The delivery photo from a shop's email
- Some shops show a photo of the delivered parcel in their "delivered" email. ParcelHub can now take that photo and keep it with the package, under "Photos". Turn it on in Settings, under Gmail: "Keep the delivery photo from a shop's email"
- The photo is not inside the email. The email holds its address on the shop's file server, and whatever shows the email loads it from there. ParcelHub now does the same
- It is off until you turn it on: loading the photo tells the shop's server that the email was read, and the address of your server
- When you turn it on, the emails of the last days are read again, so a parcel that was delivered already gets its photo too, if the shop still serves it
- One kind of picture is loaded and no other: a photo (JPEG) in an email that reads "delivered", about a parcel that ParcelHub already followed before that email came, from an address under the sender's own domain. Not another site's picture, not a tracking dot, never a link from a text message, and never an address that leads to your own computer, your home network or a VPN
- ParcelHub cannot see what a picture shows. It takes the first photos that such an email shows from the shop's own server, two at most; in some shops' emails that may be a picture of the goods. A photo is taken once: delete it, and it stays deleted

## 0.16.0 — Photos with a package
- A package's page has a new part, "Photos". Keep the courier's photo of the delivery, a receipt or the label with the package it belongs to: tap "Add photo" and choose one or several pictures from the phone (a screenshot works too)
- Tap a photo to see it large. "Back" closes it and stays on the package. A photo can be deleted there
- Before a photo is sent it is made smaller (its longer side at most 2000 pixels) and saved again, so it takes a few hundred kilobytes instead of several megabytes, and the camera's notes in it, such as where it was taken, do not come along
- Photos are files in your own data folder, next to the database, and go into the same backups. Deleting a package deletes its photos
- ParcelHub does not fetch a picture from a link in a message by itself: a link in a message is how scams reach people, and it is never opened for you. Open the courier's page yourself, save the picture, and add it
- Only you, signed in, see the photos. The phone helper's key does not open them. Only JPEG, PNG and WebP are kept, up to 12 for a package

## 0.15.4 — A courier's "delivery done" is understood
- A courier company's own system reports the end of a delivery in words of its own: "the courier reported the delivery as done" ("השליח דיווח על ביצוע המסירה", "השליחות בוצעה"). ParcelHub did not know them, so a package stayed "Out for delivery" after it had been handed over. They now read "Delivered", and "the delivery was not done" ("המסירה לא בוצעה") reads as a problem
- Such a message gives the courier's own job number, which is not the parcel's number and is not taken for one. The message belongs to its package by its sender, as before: the sender has been telling about exactly one open package, or that package carries the sender's name as its shop or its carrier
- After the update the messages of the last 30 days are read again. A message that said nothing and is news now is what its package says when no other news came after it, even if messages that say nothing did

## 0.15.3 — "Going out for delivery" is understood, and a tracking site that knows nothing changes nothing
- A package fell back to "No information yet", with its progress line at the start, on the very day it went out for delivery. Two things came together. The shop wrote "your order is going out for delivery" in the present tense ("יוצאת למסירה"), and ParcelHub knew only the past ("יצאה למסירה"), so the message became a step that said nothing. Then a tracking site was asked about the number and knew nothing about it. Until then the newest email had always put the status right again; a newest step that says nothing did not
- "Is going out for delivery" ("יוצאת למסירה", "יוצאת לחלוקה") now reads "Out for delivery", and "is going out for shipping" ("יוצאת למשלוח") reads "On the way". After "when" it stays a promise: "we will update you when the parcel goes out for delivery" moves nothing
- A tracking site that has no information about a number no longer undoes what emails and messages have told, and it no longer marks the card "New" each time it is asked. Many sites know nothing of a shop's own parcel numbers, while the shop's emails tell the whole journey
- "Your parcel was delivered", as shops write it to a buyer ("החבילה שלך נמסרה"), reads "Delivered". A parcel that was left at a locker, a pickup point or a post-office branch ("נמסרה ללוקר", "נמסרה לנקודת האיסוף") reads "Ready for pickup": it waits there, and its tracking must not end
- After the update the emails of the last 30 days are read again, and so are the messages of the last 30 days that said nothing. A package that got stuck this way is put right by itself

## 0.15.2 — An order stays "Ordered" until it is sent; Hebrew and Arabic line up; every language fits a small phone
- An order went to "On the way" when its shop had only promised news ("an update will be sent to you") or named the ways of getting an order ("by delivery or pickup"). Both are now read as what they are, and the order stays "Ordered" until the shop says it was sent. An order that such a message had moved on goes back to "Ordered" by itself after the update
- With Gmail connected, and the phone helper listening to the Gmail app too, an email stood twice in a package's journey: once read from the mailbox and once as the phone's notification of it. And an email that you send to yourself, such as a daily digest of your mail that quotes a shop's subject, stood there as a message "from me". Now the email is the one that counts: where it is a step, its notification is none; your own emails are no step; and a notification starts no package of its own. What it does is make ParcelHub read the mailbox right away instead of at the next full hour (when "Check Gmail every hour" is on). Doubles that are in a journey already go away when the emails are read again after the update
- "The order was handed to the delivery company" ("ההזמנה נמסרה לחברת המשלוחים", "החבילה נמסרה לשליח", "collected by the courier") was read as "Delivered". It is "On the way"
- A message from an app that ParcelHub has no name for was marked with the English word "Message" in every language. It is now marked with a speech bubble
- Hebrew: "לפני שעתיים (2)" is now "לפני שעתיים". The browser's own Hebrew wording says the count again in brackets after "an hour ago" and "two hours ago"; ParcelHub takes it out
- The last half minute before the hour read "60 minutes ago", and the last half hour before a full day "24 hours ago". They now read "1 hour ago" and "yesterday"
- Hebrew and Arabic: the parcel number stood on the left of its card and of the package's page, away from the title above it. It now stands under the title with the other lines (the number itself is still written left to right)
- Hebrew and Arabic, small things that were mirrored wrongly: the line under the top bar fills from the right as you scroll; the line beside a group's title starts at the title; an English note inside a Hebrew screen keeps its full stop at its end; "Settings ← Security" in the guide reads in that order; the hint in an empty number or key field reads in the right order
- A card and its package page could tell two stories about one parcel. When a carrier never said "in customs" and only "released from customs", and the parcel then moved on, the page said "Nearby" and the card "On the way". The card now reads the steps the way the page does
- The names of the stations on a package's page were cut off at the edge where they did not fit side by side: in Ukrainian on a 360px-wide phone, in Russian too on a 320px one, and in nine languages (German, English, Spanish, French, Italian, Portuguese, Russian, Turkish, Ukrainian) on a smaller screen or with enlarged letters. The names now get smaller letters when they do not fit, only as much as they need; on a very small screen long names break
- Help: the explanations of the statuses were cut off at the edge in Russian and Ukrainian on a 360px-wide phone, and in up to ten languages on a smaller screen or with enlarged letters. On a narrow phone each explanation now stands under its status
- On a small phone, or with large letters, a card's name was squeezed to one letter a line beside a long status word. The status now goes to a line of its own when the two do not fit side by side. The same was true of the details of a package (names of the rows left the values no room)
- A long link inside a message was cut off at the edge on a 320px-wide phone, and with enlarged letters on a wider one. It now breaks onto the next line
- Settings: the field for a carrier's key was squeezed to a sliver beside its buttons in the languages whose buttons are long (Italian, French, Turkish, Spanish, Portuguese), and its hint was cut in most languages, Hebrew among them. The buttons now go to the next line when the field has no room, and a hint that is still too long ends with "…"
- On a small phone the three buttons of the top bar were squeezed, down to half their width. Now the name and the gaps get a little smaller first, the buttons stay wide enough to press, and only then is the name cut short
- On a computer: a card no longer twitches when the mouse is at its left or right edge. It tilts toward the mouse, the tilt moved its edge from under the mouse, and it straightened and tilted again at every small movement
- When an update is waiting (or the tracking quota runs low), its banner came a moment after the list and pushed the whole list down each time you came back to it. It is now drawn together with the list
- All of this was looked for in the app's 15 languages at phone, tablet and computer sizes, with normal and with enlarged letters: 2,730 screens were measured before the changes and again after them. Before, text was cut off or out of its box on 234 of them (none at 412px wide with normal letters); after, on none

## 0.15.1 — The top bar no longer flickers
- When the list was only a little taller than the screen (two packages, on some phones), the top bar and the line under it flickered without end once the page was scrolled to its end. The bar shrinks as you scroll, and that made the page shorter: the page sprang back, the bar grew, the page could scroll again, and so on. The page now keeps its height when the bar shrinks
- The bar grows back only near the very top of the page, so it does not switch back and forth while a finger rests at the edge

## 0.15.0 — An order shows up as soon as you place it
- A new order used to stay out of ParcelHub until the parcel had a tracking number. Many shops send that number days later, and some never do. Now the shop's confirmation ("your order 1234 was received", "thank you for your order", "receipt for your order") adds the order at once, marked "Ordered", with the shop's name and the order number, and "no number yet" where the tracking number will be
- It works from Gmail and from text messages. An email and a message about the same order make one package, whichever comes first
- When the tracking number comes, in an email or a message that names the order, the same package gets it and goes on from there. No second package is added
- Gmail is now also asked for emails that have the word for an order and no word about a delivery. Such an email ("Receipt for your order no. 1234", with nothing else in it) was not read at all
- Confirmations are read in the app's 15 languages, and in Dutch, Polish and Swedish. The wording was checked against what large shop platforms send by default. Hebrew and English were tried on real emails and messages; the others on sample sentences only
- Not every order is a parcel. A meal, a food app's receipt, a flight, a hotel, a ticket, a subscription, an app store's receipt and a hosting plan add nothing. Neither does an order that is more than a week old, an email that asks what you thought of an old order, or one that says an order was cancelled
- A short order number such as "#1001" counts only together with its shop, because every shop has an order 1001
- If an order that is not a parcel still gets in, delete it. ParcelHub remembers, and that order's next email does not add it again
- A delivery inside one country has no "Customs" stage any more: its line goes Ordered, Shipped, On the way, Nearby, Delivered. ParcelHub knows such a delivery when the shop that confirmed the order has its address in your own country (its address ends with your country's ending, such as .co.il), when a courier inside the country told of the parcel by text message, or when the carrier names the same country at both ends. A parcel from abroad, and one ParcelHub knows nothing about, keeps all six stages
- An email you sent to yourself (a note, a digest of your other emails) no longer becomes a step of a journey and starts no order. Tracking numbers in it are still taken
- The phone helper's rule knows an order's confirmation too, so such a text message can leave the phone. That needs the helper's next build (0.3); until it is installed, press "Send to ParcelHub" on the message in the helper
- After this update ParcelHub reads the last 30 days of email once more. See docs/ORDERS.md for what starts an order, what does not, and what still slips through

## 0.14.0 — Parcels that start from a text message, and deliveries inside your country
- A text message that names a parcel and gives the courier's own number now adds the package: "משלוח מספר 123456789", "חבילתך מס' 87654321", "DHL: משלוח 1234567890", "parcel no. 4455667788". Until now a message added a package only for a number in a shape tracking sites know, or right after the words "tracking number"
- A message without a number joins the package its sender has been telling about, when that sender has one open package: "the courier is on his way" becomes a step of that parcel's journey
- A company's SMS that tells of a parcel and gives no number adds a package with no number yet, named after the sender. It gets its number when the sender tells it
- Such a package is followed by its messages. Tracking sites are not asked about a courier's own short number, so no quota is used on it and nobody else's parcel is shown under it. Its page says so
- A number is matched as a whole: a short number inside a phone number or inside another parcel's number no longer makes a message a step of the wrong package
- A package that a message added is marked "Message" on its card and in its details
- Meals on their way, advertisements, sign-in codes and a person's own chat still add nothing. See docs/HELPER.md, "Deliveries inside your country", for what is taken and what still slips through

## 0.13.0 — A journey you can read at a glance
- A package's journey is now told in chapters, one for each stage of the line at the top: Ordered, Shipped, On the way, Customs, Nearby, Delivered. A stage is named once, and what happened in it is listed under it with its time. "Now" marks the chapter the parcel is in
- A step shows the words that told it, without a second title above it that says the same, without the order's long number, and without its source on every line: who told the journey is named once. When the words are in another language, the step's name in your language still stands above them
- A parcel that has left the customs of the country it is going to is "Nearby" on the progress line, and its page says "On the way · Released from customs". It used to stay on "Customs"
- Customs of the country a parcel leaves are part of the way, not the "Customs" stage

## 0.12.0 — Tax and fees to pay, with scams kept out
- New: when the post office or a courier asks for tax, customs or a fee on a parcel, the package shows it: the sum the message names, and a button to the official site where it is paid. Your tracking number is copied as you go, to paste there. The card in the list gets a "To pay" tag
- The button always leads to an official site from ParcelHub's own list, never to the link in the message. The list holds the post offices of 29 countries, the customs or tax authority of 16 of them, and DHL, UPS and FedEx. Every address on it was opened and read before it went in
- For Israel, the United Kingdom, Ireland and France the button leads to the page that takes the payment itself. For the other countries it leads to the post office's own site, or to its page about parcels from abroad. A second button leads to the country's customs, for checking
- Requests are read in the app's 15 languages, and in Dutch, Polish and Swedish. English and Hebrew were tried on real wording. The others were tested on sample sentences only, so a message that is misread is worth reporting
- New in Settings → Language: "My country". It tells ParcelHub whose post office and customs are yours. Until you choose, it goes by each package's destination and by the app's language
- A link in a message is only described, never opened: it leads to the official site, it is not on the list, or it imitates an official site. An imitation (isrilpost.co in place of israelpost.co.il) turns the request red, "This looks like a scam", with no button to pay and a "Delete this message" button
- Only your own country's post office and customs, and the couriers, can be imitated. An address that carries another country's post office name is "not on the list", not a scam. With no country known, ParcelHub suspects every name on its list
- A message that asks for money for a parcel that is not in ParcelHub adds no package. It is listed in Settings → Messages from the phone, and the main screen says once that it came. If the parcel is yours, "Add package" there brings the request with it
- "I've paid" closes a request. So does a message that says the payment went through, and so does delivery
- A request that comes after the post office has already handed the parcel over is marked as a scam, where the post office is always paid first (Israel, the United Kingdom, Ireland, France)
- The number Israel Post gives a parcel inside the country (RS…Y) is now recognised in messages and emails
- Temu's "the shipping status of your order was updated" emails are now read line by line: each update in the email becomes a step with its own name and its own time. Each such email used to become one line that only said the status was updated, and the parcel could stay "In customs" after it had left. After the update, once the app has been opened, the emails of the last 30 days are read again within a minute and the old lines are replaced
- A parcel that has left customs is "On the way" again, and its progress line no longer goes back for that. An email that says a parcel has passed customs, or that the courier collected it, is no longer called "Customs". A step that an earlier version called "Customs" by mistake is put right when its email is read again
- The app tells the server your time zone, for emails that give a time without one
- When the app cannot reach your server, it now says so in your language, with what to check (Tailscale, the home Wi-Fi, the internet) and the address it is trying. It keeps trying and opens by itself when the server answers. It used to show an empty screen and "Failed to fetch"
- The phone helper needs no update for this. In languages other than English and Hebrew it passes a text message on only when the message carries a tracking number
- "Check for updates" now finds a new version the moment it is published. It could take up to five minutes, because GitHub keeps a file that is fetched by branch name in a cache. "Update now" installs exactly the version that the check showed
- See docs/PAYMENTS.md for the rules, the list country by country, and how to add a country

## 0.11.0 — Pull an order down to close it
- On a phone, an open order closes with one hand: at the top of its page, pull down and let go. The page follows your finger and goes back into its card on the list. A quick flick down does the same
- Pull only a little and it springs back. Anywhere else on the page the same drag scrolls as before, and the Back button is still there
- A small handle at the top of an open order shows that it can be pulled

## 0.10.0 — Day and night, by your own clock
- New: a light look by day and a dark one at night. Each phone or computer goes by its own clock, so it is right wherever you are. Day starts at 07:00 and night at 19:00, until you change the hours
- Choose the look for each half of the day in Settings → Appearance: tap Day or Night, then a look. The half you tap is shown on the screen while you choose
- A look you chose before stays, for the half of the day it suits: a light one for the day, a dark one for the night. To keep one look all the time, switch "Day and night, by the clock" off
- Fixed: in the two light looks (Glass and Classic) the stops along a package's journey line did not show. Neither did the part of the line still ahead, or the steps not reached yet on a package's page
- Fixed: the circle that marks the current step on a package's page slid below the line each time it pulsed. It now stays on the line
- "Days since order" is counted from the first email about the order (usually the confirmation), not from the later email that brought the tracking number
- On a server (Docker): the copy of your data that is made before every update is now kept in a `backups` folder beside ParcelHub. It used to be made inside the container, where it was lost when the container was rebuilt

## 0.9.1 — The top bar reaches the edges of the screen
- The dark tint behind the top row now spans the whole width of the screen. On a phone where the app is drawn under the status bar, it used to show as a box with lighter strips at its sides

## 0.9.0 — Every step of the journey gets an icon and a name in your language
- New: each step in a package's journey has an icon for its phase: label, picked up, warehouse, plane, ship, customs, courier's van, pickup point, home. A text message or an email gets the icon of what it says
- New: steps are named in your language, in all 15: "Arrived in the destination country", "Released from customs", "Out for delivery". The carrier's own words stay under the name. Wording ParcelHub doesn't recognise is shown as it is
- Shorter cards in the list. A package that came from an email is called "Order from <shop>" instead of the whole email subject, until you give it a name of your own. The latest step is one short line, without the parcel's number and order numbers
- A message that says a parcel is waiting for you keeps its own words on the card, with the place and the pickup code
- Settings starts with just the version and a "Check for updates" button. The update box appears only when there is an update
- Fixed: when you changed the style, or opened Settings, the big gear jumped in front of the page for a moment and then dropped back behind it. It now stays behind the panels the whole time
- The gear spins a little faster, and gives one fast turn when you change the style. Opening Settings, it grows out of the gear button

## 0.8.0 — Delivery text messages from your phone
- New: the ParcelHub Helper app for Android (test version) passes delivery text messages to ParcelHub. A message that mentions the tracking or order number of one of your packages becomes a step in that package's journey, marked 💬
- A delivery message with a tracking number ParcelHub doesn't know yet adds that package. Any other message is only listed in Settings, and nothing else is done with it
- Connect the phone with one button: Settings → Messages from the phone. The helper gets a key of its own that can only hand in messages, and you can disconnect it there
- Text in another language than the screen (Hebrew inside English, or the other way round) now keeps its word order
- See docs/HELPER.md for installing the helper

## 0.7.1 — Updates reach every device at once
- After an update, a phone or another computer could keep showing the old screens for up to an hour (for example, no "Appearance" section in Settings). Now every device loads the new version right away
- An app that was left open loads the new version by itself when you come back to it

## 0.7.0 — New look and motion
- New "glass + neon" design, and four more styles to choose from in Settings → Appearance (Neon, Glass, Mission control, Classic)
- Package cards show a journey line, a moving status icon and an arrow that opens the last steps
- Swipe a card left to archive it (with Undo) or right to refresh it; confetti when a package is delivered
- Motion while you scroll and between screens: a card grows into its page, the gear grows into Settings, and the list comes back where you left it
- Animations can be turned off in Settings → Appearance; new app icon

## 0.6.1 — Always-on server with Docker
- One-line install on a Linux server: Docker, starts on boot, reachable only through Tailscale
- One-click updates work inside Docker too
- update.ps1 now downloads the newest version from GitHub

## 0.6.0 — One-click updates
- ParcelHub checks GitHub for new versions every 12 hours
- "Update now" button: backs up your data, updates the code and restarts by itself
- Your settings, keys, packages and private carriers are never touched

## 0.5.1 — Install banner
- An "Install app" banner appears on the main screen when the app can be installed
- iPhone shows how to add ParcelHub to the Home Screen

## 0.5.0 — Tracking from emails
- Shipped, arrived, customs, out for delivery, pickup and delivered emails become steps in the journey
- Emails are matched by tracking number or order number, ads are ignored

## 0.4.0 — Carriers
- Plug-in direct carriers (one file each), with a private custom_carriers folder
- DHL carrier (beta), automatic fallback from 17TRACK to Ship24
- Honest quota texts and a low-quota warning

## 0.3.0 — AI assistant plugin
- MCP server so Claude, Cursor and others can answer "when is my order coming?"
- Better tracking-number detection in emails (Temu / Gaash)

## 0.2.0 — Languages and guide
- 15 languages, English by default
- Getting started guide, Help page, menu, install as app, QR code for the phone

## 0.1.0 — First version
- Package list, journey, Gmail import, 17TRACK / Ship24 / demo providers
