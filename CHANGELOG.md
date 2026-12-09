# Changelog

ParcelHub reads this file to show "What's new" before you update. Newest first.
Format: `## <version> — <title>` followed by `- ` bullet lines.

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
