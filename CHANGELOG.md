# Changelog

ParcelHub reads this file to show "What's new" before you update. Newest first.
Format: `## <version> — <title>` followed by `- ` bullet lines.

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
