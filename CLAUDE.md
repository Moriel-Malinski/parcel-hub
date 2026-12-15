# Notes for Claude Code

ParcelHub is a self-hosted package tracker: FastAPI + SQLite backend in `server/`, plain HTML/CSS/JS app in `web/` (no build step), tests in `tests/`.

## Run and test

```bash
pip install -r requirements.txt
python run.py            # http://localhost:8787, prints a first-run setup code
python -m pytest -q
python -m server.carriers <tracking number>   # test direct carriers
```

Updating a user's install: `update.ps1` (Windows) replaces code only; `data/`, `.env`, `.venv/` and `custom_carriers/` are never touched. The in-app update (`server/updater.py`) also never touches `backups/`, where it keeps its copies of `data/` in Docker.

## Rules

- **Never read, print, log or commit secrets.** API keys and the Gmail app password live in `data/settings.json` or `.env`, both git-ignored. Don't `cat` those files. When a user needs a key configured, have them paste it into the ParcelHub Settings page (or into `.env` themselves).
- Keep `web/` dependency-free (no bundler, no CDN). Every string shown in the UI goes in `web/locales/*.json` in **all 15 languages** (English is the base; `tests/test_locales.py` checks that none is missing).
- Escape all data before putting it in HTML (`esc()` in `app.js`); email subjects and carrier text are untrusted.
- Nothing that follows the scroll position may change the page's height. The top bar shrinks once the page is scrolled, and the gap under it (`.top-gap`) grows by the same amount at the same pace. Without that, a page a few pixels taller than the screen sprang back as the bar shrank and the bar flickered without end (`tests/test_looks.py` keeps the numbers equal).
- What tilts or moves under the mouse must not listen on itself. A card tilts toward the mouse and listens on its wrapper (`.card-wrap`), which stays put. A card that listened on itself lost the mouse at its far edge, straightened and tilted again at every small movement.
- **Every screen has to hold in all 15 languages, on a 320px phone and on a computer, with normal and with large letters.** A word in German or Russian is often twice as long as in English or Hebrew, and people enlarge their letters. Text gives way before it is cut: a row wraps (`.card-head`, `.row`, the banners), a column takes what is left and no more (`minmax(0, 1fr)` or `fit-content()`, never `auto 1fr` beside free text), other people's words break (`.own-dir`), and the station names are fitted (`fitSteps()` in `app.js`). After a change to a layout, open it in the long languages (de, ru, uk, fr, it) at 320, 360 and 412 wide.
- **Right to left (Hebrew, Arabic).** Use `inline-start`/`inline-end`, not `left`/`right`. A `[dir="rtl"]` rule has to be as strong as the rule it corrects (one that starts with `html:not(.no-motion)` beats a plain `[dir="rtl"] .x`). A number or a code is marked with `<span class="mono">` and its line is left alone: a line that is itself left to right lands on the left of the screen. A sentence that is not ours (a carrier's note, a message) takes the class `own-dir`. An arrow between two words in Latin letters needs `\u200f` on both sides in `he.json` and `ar.json` (`tests/test_locales.py`).
- Times such as "2 hours ago" are the browser's own words, repaired in `rel()` (`app.js`): its Hebrew says the count again in brackets, and a time is rounded once so that it never reads "60 minutes ago". `tests/test_web.py` runs that code with Node.js.
- What the server is asked after a screen is drawn must not push the screen down when the answer comes: show what it said the last time at once (the update and quota banners on the list do).
- Statuses: use only the ones in `server/statuses.py`. A new provider maps its statuses onto those.
- The server must stay private: never add code that opens ports on the router, and never suggest `tailscale funnel`.
- A package's journey is shown in chapters, one for each of the six stages of the progress line. `phases.stages()` says which stage each step belongs to and `phases.progress()` how far the package is. The card and the page must agree (`tests/test_phases.py`). `tracker.list_packages` reads the steps of every package whose card depends on them (on the way, a problem, or a delivery that looks as if it stays in one country), with the same rules as `get_package`. A new kind of step that says where a parcel is goes into `_MOVING`; one that does not stays out of it, so the step keeps the chapter it came in.

## Helping a user get a free tracking key

When the user asks to set up a tracking provider:

1. Recommend 17TRACK (see `docs/FREE_TIER.md`).
2. If you can drive a browser, open <https://api.17track.net> and help with sign-up. For the email, if the user wants it, use a plus-address such as `name+17track@gmail.com`. Let the user type passwords and solve CAPTCHAs themselves.
3. Don't copy the key yourself. Ask the user to copy it from **Settings → Security → Access Key** and paste it into ParcelHub → Settings → Tracking data → Save.
4. Confirm it works by checking that **Active now** says `17track` in ParcelHub Settings, or by calling `GET /api/provider` (it returns the provider name and quota, never the key).

## Adding a carrier (direct connection)

When the user asks to add a carrier, follow docs/CARRIERS.md:

1. Find the carrier's tracking API: official developer docs first; otherwise the request its public tracking page makes. Don't bypass CAPTCHAs or logins.
2. Copy `server/carriers/_template.py` to `custom_carriers/<id>.py` (personal) or `server/carriers/<id>.py` (to share). Ask the user which, if unclear.
3. Use specific `patterns`, so other carriers' numbers aren't captured. Return `None` for unknown numbers.
4. Test with a real number from the user: `python -m server.carriers <number>`. Run `python -m pytest -q`.
5. If the API needs a key, the user enters it in Settings → Carriers. Never read, print or commit it.
6. For shared carriers, add a row to the table in docs/CARRIERS.md, and ask before opening a pull request.

## Requests to pay (tax, fees) and scams

A message that asks for money for a parcel is also the most common parcel scam. The rules are in docs/PAYMENTS.md. The code is `server/payments.py`, the list of who is paid is `server/payees.py`, and the words of each language are `server/paywords.py`. Keep them:

- ParcelHub opens only the addresses in `PAYEES`. Never turn text from a message or an email into a link, and never put anything from a message into an address. A link in a message is shown as text, with a verdict: official, listed by the UPU and not checked, unknown, or an imitation.
- An address goes into `PAYEES` only after it was opened and read that day, the organisation's own site reached from a source you trust (the UPU's page for the country, a government portal). Never guess an address, and never take one from a list without opening it: lists go stale. Write the date in a comment. `https`, its own domain, no query string (`tests/test_payments.py` checks every payee). `pay_url` is only for a page that takes the payment itself.
- Another domain is a payee's own only when its own site sends people there. A site that sends people to the official one proves nothing. If a site cannot be read (a robot check, no answer), leave it out.
- How a name counts in an address that is not the payee's own: `brands` anywhere, `marks` as a whole word, `generic` only beside the payee's own ending. When in doubt choose the weaker: a false alarm calls an honest message a scam.
- Only the payees of the country a parcel is received in, and the couriers, can be imitated. The country comes from `settings.homes()`. Pass it on wherever a message or a step is judged (`phases.kind_of`, `payments.is_imitation`, `payments.summary`).
- A message that asks for money adds no package, unless every link in it leads to an official site. A message whose link imitates an official site is a scam whatever it says: it adds nothing and moves no status.
- A sender's name proves nothing. Use it only to choose which official site to offer.
- A new language needs sample sentences in the tests: one that asks, one that says "paid", one that says nothing is owed, one that only might be.
- Test texts use made-up numbers. Never copy a user's real message, number or receipt into the repository.

## Photos of a package

The reader keeps pictures with a package: the courier's photo of the delivery, a receipt, the label (`server/photos.py`, `drawPhotos()` in `web/app.js`). Keep these:

- The reader adds them. Nothing is fetched from what a text message says: no link in it is opened and no page behind a link is read. It is the same rule as for payments: a link in a message is how scams reach people, and a server that opens whatever address a message holds can be sent anywhere. A courier's page may also forbid robots to read it.
- One exception, off until the reader turns it on (`gmail_photos`): the photo that a shop's "delivered" email shows (`server/mailphotos.py`). An email's pictures are meant to be loaded by whatever reads the email, and ParcelHub reads the mailbox. Keep every one of its limits:
  - A JPEG only, by its address and by its first bytes, and not a few bytes (a tracking dot, an icon). Two from one email at most.
  - Only for an email that reads "delivered" and is a step of a package that was followed here before that email came (`followed_before`). A made-up delivery notice is one email about a parcel nobody followed.
  - Only from an address under the sender's own domain (`site_of`), over https, without cookies, never another site's server. A redirect only inside that site.
  - Never to an address that is not public: this computer, a home network, a VPN. The name is looked up once and the connection goes to the very address that was checked (`_addresses`, `_load`), with the certificate still judged by the name. Never through a proxy, and never with the library's own way of following a name: its owner can answer differently the second time.
  - To the package of that very email (`where_it_stands(subject, when)`: two orders get emails with the same subject), and once (`mail_photos_taken`): a photo the reader deleted does not come back. Never for the reader's own emails.
  - The log names the server, never the picture's address: the address is signed, and whoever holds it can load the photo.
  - Loading a picture tells the sender's server that the email was read and where the server is, which is why it is the reader's choice. Say so wherever the option is described.
- What a file is, is told by its first bytes (`photos.kind_of`), never by the name or the type its sender gives. JPEG, PNG and WebP are kept. An SVG is not: it can run a script when it is opened.
- A picture is a file in `data/photos` under a name made up here. Nothing of the name it came with is used, and a name of another shape is never opened (`photos._NAME`).
- Only the signed-in reader reaches a picture, and only through its own package. The helper's key does not. A picture is served with `nosniff`, a sandbox policy and `private, no-cache`: the browser may keep it, but asks each time whether it may still show it.
- The app makes a picture smaller before it sends it (`shrink()`): a canvas draws it and saves it as a JPEG. That also leaves out the camera's notes, such as where the photo was taken. The server's limit (`photos.MAX_BYTES`) is for any other sender.
- A picture's square has its size before the picture comes (`aspect-ratio`), so the page does not move when it loads (`tests/test_looks.py`).
- Test pictures are a few made-up bytes or a drawing. Never put a user's photo into the repository.

## Adding a provider

Create `server/providers/<name>.py` with a `TrackingProvider` subclass (`fetch()`, and `register()` if the API needs numbers registered first), add it to `get_providers()` in `server/providers/__init__.py` (the order there is the fallback order), add a settings key in `server/settings.py`, and add the field to the Settings page.

## The Android helper app

`helper-android/` is a small Kotlin app (no libraries) that passes delivery text messages from the phone to `POST /api/inbox` (`server/inbox.py`). User guide: docs/HELPER.md.

- It is built by GitHub, not on this machine: a push to the `android-helper` branch runs `.github/workflows/helper-android.yml`, and the install file and the build log land on the `helper-builds` branch.
- Its key (`phh_…`, made in Settings → Messages from the phone) opens `/api/inbox*` and nothing else. Keep it that way.
- Only messages that look like delivery notices may leave the phone (`DeliveryFilter.kt`), and the app talks to one address only: the ParcelHub it was connected to. Never add another address.
- Never commit a signing key (`*.keystore`, `*.jks`).

## Packages that start from a message

`server/inbox.py` decides what a message from the phone becomes; docs/HELPER.md has the table. Keep these:

- A number is taken from a message in two ways (`detect.find_numbers`): a tracking number (a known shape, or after words such as "tracking number"), and a courier's own number, only right after a word for a parcel. An email is never read the second way.
- A package is matched by its number as a whole (`detect.mentions`), never as a piece of a longer run of letters and digits.
- A message with no number joins a package only when its sender has exactly one open package. Two candidates: leave it alone. Never join by a shop's name in the text: a wrong guess hides a parcel, and a second entry does not.
- A package with no number is started only by an SMS from a company's own sender name that says "parcel" plainly ("delivery" alone is also a meal), or by a shop's confirmation of an order (next section).
- Tracking providers are not asked about a package for which `tracker.told_by_messages()` is true.
- An advertisement, a sign-in code and a request to pay never start a package (for requests see the section on scams).
- Who is speaking decides what a message may do (`server/talk.py`, `inbox.handle`). An email, and an SMS that a company sent under its own name, are taken at their word. A chat and a plain phone number are anybody: a courier's system, a shop's owner, a friend, a family group, and the helper can be set to pass every message on. With the marks of talk (laughter, a question, the words of a chat, a parcel of one's own, a guess) it is a person talking, and what a person says is shown and not believed: no status, no order, no parcel under a courier's own number, and it does not become "the sender's next message" (`_same_sender(anybody=True)` counts only what the sender told as a notice). It is still a step of a package that it names by its number, and a number in a shape that only tracking numbers have (`detect.is_strong`) still adds its package, with no status. Keep the marks plain. A notice taken for talk loses little: its step is shown and the next notice moves the package. Talk taken for a notice marks a parcel "delivered" on a joke. And "I" is no mark: a courier writes "the parcel is with me, I am on my way" from his own phone, and that is news. A new mark needs sentences in `tests/test_talk.py`: talk that has it, and a notice that must not.
- A notification of the phone's email app (`inbox.MAIL_APPS`), when ParcelHub reads that mailbox itself, only stands in for its email: the email is the one that counts. It joins a package only by a number in it, it starts none while "Check Gmail every hour" is on (it makes the mailbox be read at once: `gmail.scan_soon`, a light reading of the last days), and it is no step where its email is one already (`email_tracking.stands`). When the email is read, the step of its notification goes (`drop_copies`). All of it is judged package by package, by the email's own step, never by a subject alone: two shops write "Your order has shipped". The reader's own emails are a step nowhere (`remember_own`, `own_read`).

## Orders that start a package

A shop's confirmation of an order adds the order as a package before any tracking number exists (`packages.handle_only`, status `pending`, shown as "Ordered"). The rules for people are in docs/ORDERS.md, the wording of each language in `server/orders.py`. Keep these:

- `orders.py` only reads text and imports nothing from the server. What starts an order is decided in `gmail.order_of` (emails) and `inbox.handle` (messages).
- A confirmation is what a text opens with (`orders.is_confirmation`). Its status is `pending` even when it goes on to promise "we'll tell you when it has shipped" (`email_tracking.classify`).
- Not every order is a parcel: a meal, a ticket, a subscription, a booking (`orders.NOT_A_PARCEL`, which also reads the sender's name). When unsure whether a word belongs there, ask what is worse: a food order shown as a parcel, or a shop left out. A wrong entry can be deleted, and a deleted order is not started again (`tracker.order_dismissed`).
- An email needs the order's number to start an order, and must be at most `orders.FRESH_DAYS` old. A message needs the number too. The one exception is an SMS that a company sent under its own name (`inbox.COMPANY_SENDER_RE`, the same test as for a parcel with no number). A chat's name is whatever the reader or the other side typed, and the helper can be set to pass every message on: "your order was approved" in a chat is a booking, a table or a ride as often as a purchase.
- A sender whose own name says that it serves meals has no order here (`orders.serves_meals`: a food app, "Maya's Burgers", `mayasburgers@…`, "פיצה רומא"; a word inside a name counts, as an address and an SMS sender have no spaces). Its own confirmation starts none. And when it names an order's number, the order that a plain "order 1234 received" started is taken away and the number remembered, whichever comes first (`tracker.not_a_parcel`): a restaurant's SMS says nothing of food, and the email of the same order comes from a name that does. Keep it narrow. Only an order that is still as it began: "Ordered", no parcel number, no photo of the reader's. Only by the sender's own name, in an SMS, an email or the email app's notification: never by a word in a text ("your burger press has shipped" only keeps an order from starting), and never by a chat's name, which can be a person's.
- A long order number joins from any sender. A short one ("#1001") only with its own shop (`orders.belongs`). An order's number is never a tracking number and is never sent to a provider.
- A tracking number is given to an order only by the order's number (`tracker.order_awaiting_number`), never because the shop is the same.
- An email the reader sent to himself starts nothing and is no step (`gmail.is_own`).
- A delivery inside one country has five stages, without "Customs" (`tracker.is_domestic`, drawn by `lineOf` in `web/app.js`). It is known from the carrier's two countries, from a courier's own message, or from the shop's address ending with the reader's country's ending (`orders.country_of`, set once by `tracker.set_local`). Only the shop that confirms an order counts for that, never a post office or a courier that writes from a local address about a parcel from abroad. A step at customs wins over all of it. Unknown keeps six stages.
- A promise is not news, and a way of getting an order is not where the parcel is: "an update will be sent to you", "by delivery or pickup" leave an order "Ordered" (`email_tracking._PROMISED`, `_A_WAY`). And "handed to the delivery company" is on the way, not delivered (`_TO_A_CARRIER`). One word says both in Hebrew, so the words around it decide (`_says`).
- Hebrew tells news in the past and in the present tense ("יצאה למסירה", "יוצאת למסירה"), and to a buyer with "שלך" between the noun and the verb ("החבילה שלך נמסרה"). A new wording gets all of them, and the present tense after "when" stays a promise. "Delivered" ends the tracking, so it is the reading to be most careful with: handed to a carrier is on the way, and left at a locker, a pickup point or a branch is ready for pickup (`_TO_A_CARRIER`, `_TO_A_PICKUP`). A line in a list of updates is read with the same care (`_update_status` uses `_says`).
- A courier company's own system speaks of the job, not of the parcel: "השליח דיווח על ביצוע המסירה", "השליחות בוצעה" are "delivered", and "לא בוצעה" is a problem. The number in such a message is the courier's own job number: it is never taken for a parcel number, and the message joins a package only by its sender (`inbox._same_sender`).
- A tracking site that knows nothing is not news (`statuses.NOTHING_KNOWN`: pending, not found). `tracker._apply` keeps what the package says, and `email_tracking.recompute` takes the newest step that has a status when the package itself says nothing. Most sites know nothing of a shop's own parcel numbers, while the shop's emails tell the whole journey; without this a package fell back to "No information yet" as soon as its newest step had no status.
- A rule that reads words differently has to put right what the old rule left behind. Emails are read again (`DETECTOR_VERSION`), the steps that messages made are read again from their kept words (`email_tracking.reread_messages`: one that was misread as "on the way", and one of the last 30 days that said nothing and is news now; a step that is news now is what its package says when no other news came after it), and a package that only messages and emails tell of says again what its steps say (`_restate`): `recompute` alone never goes back to "Ordered". And a rule that starts fewer orders takes away the ones that the old rule started and it would not, while they are still as they began (`tracker.forget_non_parcels`, run once after the update with `reread_messages`).
- A new wording needs sample sentences in `tests/test_orders.py`: ones that confirm (`SAID`) and one that is about an order without confirming it (`NOT_SAID`). A change to how emails are read bumps `detect.DETECTOR_VERSION`, so that they are read again.
- Test texts use made-up shops and numbers. Never copy a user's real message, order number, name or address into the repository.
