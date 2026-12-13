<p align="center"><img src="web/icon.svg" width="96" alt="ParcelHub icon"></p>

<h1 align="center">ParcelHub</h1>
<p align="center"><b>All your packages in one place.</b> A self-hosted package tracker that runs on your own computer,<br>finds tracking numbers in your Gmail, and works on Android and iPhone through the browser.</p>

---

## Why

If you shop online a lot (AliExpress, Temu, Shein, Amazon, iHerb…), you end up with tracking numbers scattered across emails, SMS messages and five different carrier websites. One parcel can pass through three carriers before it reaches your locker.

ParcelHub puts them together:

- **One list, grouped by what matters**: needs you (ready for pickup / problem), arriving today, on the way, waiting for info, delivered.
- **Full journey for each package**: every scan, place and time, from every carrier along the way. Each step has an icon for its phase (warehouse, plane, customs, courier, home) and a name in your language.
- **Estimated arrival** and days since you ordered.
- **"Stuck" warning** when a package hasn't moved for a week.
- **Gmail import**: reads shipping emails and adds the tracking numbers by itself.
- **Orders from the moment you place them**: the shop's confirmation ("your order 1234 was received", "thank you for your order") adds the order at once, marked "Ordered", before any tracking number exists. The number joins the same package when it comes. From Gmail and from text messages, read in 18 languages; a meal, a ticket and a subscription are left out. See [docs/ORDERS.md](docs/ORDERS.md).
- **Tracking from email**: "shipped", "arrived", "out for delivery", "ready for pickup" and "delivered" emails from shops and couriers become steps in the package's journey, linked by tracking number or order number. Works even for carriers no tracking service knows.
- **Ask your AI assistant**: a built-in plugin (MCP server) lets Claude, Cursor and other assistants answer "when is my AliExpress order coming?" from your ParcelHub. See [docs/AI_AGENTS.md](docs/AI_AGENTS.md).
- **Paste anything**: paste an SMS or email and it picks out the tracking numbers.
- **15 languages** (English, Hebrew, Arabic, Russian, Ukrainian, Spanish, French, German, Italian, Portuguese, Turkish, Hindi, Chinese, Japanese, Korean), right-to-left aware.
- **Delivery text messages from your phone** (Android): the small [ParcelHub Helper](docs/HELPER.md) app passes courier texts to ParcelHub, and they become steps in the package's journey. Few messages are kept: the last 200 the helper caught stay on the phone, ParcelHub lists the last 30 that arrived, and a message about one of your packages stays as a step in its journey ([how long messages are kept](docs/HELPER.md#how-long-messages-are-kept)).
- **Tax and fees to pay, with scams kept out**: when the post office or a courier asks for tax, customs or a fee, the package shows the sum and a button to the official site where it is paid. ParcelHub opens only official sites from its own list, never a link from a message: the post offices of 29 countries, the customs of 16, and DHL, UPS and FedEx, each address opened and read before it went in. A link that imitates an official site is marked as a suspected scam, and a message that asks for money for a parcel you do not have adds nothing. See [docs/PAYMENTS.md](docs/PAYMENTS.md).
- **Photos with a package**: keep the courier's photo of the delivery, a receipt or the label with the package it belongs to. You add them from your phone; they are made smaller first, lose the camera's notes (such as where the photo was taken), and stay on your own server. If you turn it on, ParcelHub also takes the delivery photo that a shop puts in its "delivered" email.
- **Five looks to choose from**: Glass + Neon, Neon, Glass, Mission control and Classic. **Day and night by the clock**: a light look by day and a dark one at night, by the clock of each phone or computer, with the looks and the hours yours to choose. Cards with a journey line, swipe to archive or refresh, pull an open order down to close it, and motion you can turn off.
- **Step-by-step Getting started guide** and Help page built into the app.
- **On your screen**: install it as an app on your computer (own window and icon), a Desktop icon on Windows, and a QR code to open it on your phone. No app store needed.
- **Private by design**: your data stays in one SQLite file on your computer. No account, no cloud, no tracking.

## How it works

```
 phone / laptop browser ──Wi-Fi or Tailscale──▶  ParcelHub on your computer
                                                  ├─ SQLite file (your packages)
                                                  ├─ Gmail (IMAP, read-only)   ──▶ finds tracking numbers
                                                  └─ 17TRACK / Ship24 API      ──▶ tracking events
```

Tracking data comes from a tracking aggregator, using **your own free API key**, so there's no shared quota and nobody else sees your packages:

| Provider | Free tier | Notes |
|---|---|---|
| **17TRACK** (recommended) | One-time free trial quota (about 100 numbers), then paid | One unit per new tracking number; follow-up checks are free. 3,000+ carriers. |
| **Ship24** | About 10 shipments every month | Used automatically when 17TRACK fails or runs out. |
| **Demo** | No key | Simulated journeys so you can try the app. Used until you add a key. |

Plus **direct carriers**: small plug-in files that ask a carrier's own API for free (DHL included; add your own, see [docs/CARRIERS.md](docs/CARRIERS.md)).

See [docs/FREE_TIER.md](docs/FREE_TIER.md) for step-by-step sign-up, or let Claude Code do it with you (see [CLAUDE.md](CLAUDE.md)).

## Quick start

You need **Python 3.10+**.

**Windows**: double-click `start.bat` in File Explorer. Or, in PowerShell inside the `parcel-hub` folder:
```powershell
.\start.ps1
```
(`start.sh` is for macOS/Linux only; its lines don't work in PowerShell.)

**macOS / Linux**:
```bash
./start.sh
```

**Always-on server (Docker)**: one line on a Linux server with Tailscale. See [docs/SERVER.md](docs/SERVER.md).
```bash
curl -fsSL https://raw.githubusercontent.com/Moriel-Malinski/parcel-hub/main/install-server.sh | bash
```

The window shows something like:

```
  ParcelHub 0.1.0
  This computer:  http://localhost:8787
  Phone on Wi-Fi: http://192.168.1.20:8787

  FIRST RUN - setup code: 482913
```

1. Open the address in your browser and type the **setup code** to create your password (only someone who can see the server window can do this).
2. Go to **Settings** → paste your 17TRACK key → Save.
3. Optional: connect **Gmail** with an app password → Scan now.
4. On your phone (same Wi-Fi), open the "Phone on Wi-Fi" address and choose **Add to Home screen**.

> On Windows, the first run may show a firewall prompt. Allow **Private networks** so your phone can connect.

## Updating

Your settings, keys and packages live in the `data` folder, and updates never touch it.

**Windows**: download the new `parcel-hub.zip`, then in the `parcel-hub` folder run:
```powershell
.\update.ps1
```
It backs up `data` to `%USERPROFILE%\parcel-hub-backups\` first, then replaces only the code (never `data`, `.env` or `.venv`). Restart ParcelHub afterwards.

**With git**: `git pull`, then restart.

## Use it away from home (Tailscale)

ParcelHub is never opened to the public internet. To reach it from anywhere, e.g. from a hotel Wi-Fi abroad, use a private [Tailscale](https://tailscale.com) network: install Tailscale on the computer and on your phone, sign in to the same account, and open `http://<your-computer-name>:8787`.

Full guide, including free HTTPS with `tailscale serve`: [docs/TAILSCALE.md](docs/TAILSCALE.md).

## Gmail

ParcelHub uses Gmail's IMAP with an **app password** (Google Account → Security → 2-Step Verification → App passwords). No Google Cloud project is needed. It opens your mail **read-only**, searches the last 30 days (configurable) for shipping emails and order confirmations, and checks again every hour. It never changes, moves, or sends anything.

**The delivery photo from a shop's email** (off until you turn it on in Settings, under Gmail). Some shops show a photo of the delivered parcel in their "delivered" email. The photo is not inside the email: the email holds its address on the shop's file server, and whatever shows the email loads it from there. With this on, ParcelHub does the same and keeps the photo with the package, under "Photos". Its limits:

- Only an email that reads "delivered", about a parcel that ParcelHub already followed before that email came. A made-up delivery notice about a parcel nobody followed loads nothing.
- Only a photo (a JPEG), only from an address under the sender's own domain, over https and without cookies. Not another site's picture, not a tracking dot, and never an address that leads to your own computer, your home network or a VPN.
- ParcelHub cannot see what a picture shows. It takes the first photos that such an email shows from the shop's own server, two at most; in some shops' emails that may be a picture of the goods. A photo is taken once: delete it, and it stays deleted.
- Loading the photo tells the shop's server that the email was read, and the address of your server. Gmail hides that from senders by loading pictures through Google; ParcelHub loads it straight from your server. That is why it is your choice.
- When you turn it on, the emails of the last days are read again, so a parcel that was delivered already gets its photo too, if the shop still serves it.

## Configuration

Everything can be set from the Settings page. You can also use a `.env` file (see [.env.example](.env.example)); values there win over the Settings page.

| Variable | Meaning |
|---|---|
| `SEVENTEENTRACK_API_KEY` | 17TRACK key |
| `SHIP24_API_KEY` | Ship24 key |
| `PARCELHUB_PROVIDER` | `auto`, `17track`, `ship24` or `demo` |
| `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD` | Gmail import |
| `PARCELHUB_REFRESH_HOURS` | How often to refresh (default 6) |
| `PARCELHUB_DATA` | Data folder (default `./data`) |

Run options: `python run.py --port 8787 --host 0.0.0.0` (use `--host 127.0.0.1` to allow this computer only).

## Security notes

- A password is required for everything; the first one can only be created with the one-time code shown in the server window.
- API keys and the Gmail app password are **write-only** in the web app: you can set or remove them, but the page never shows them again.
- `data/` (database, settings, keys) is in `.gitignore`. Back it up; don't commit it.
- Don't expose port 8787 to the internet with port forwarding or `tailscale funnel`. Use Tailscale's private network instead.
- A picture is added by you, never fetched from a link in a text message. The one thing ParcelHub can load by itself, and only if you turn it on, is the photo in a shop's "delivered" email, from the sender's own domain (`server/mailphotos.py`). Only JPEG, PNG and WebP are kept, told by the file's own first bytes, and a picture is shown only to you, signed in.
- Text from a message or an email is never made into a link. The only addresses ParcelHub opens for a payment are the official sites listed in `server/payees.py` ([docs/PAYMENTS.md](docs/PAYMENTS.md)).

## Project layout

```
server/            FastAPI backend
  main.py          HTTP API, login, static files
  tracker.py       add / refresh packages, background schedule
  gmail.py         Gmail IMAP scanner
  detect.py        tracking-number detection (UPU S10 check digits, UPS, Cainiao, Temu/Gaash, …)
  orders.py        a shop's confirmation of an order: the wording of each language, and what is not a parcel
  payments.py      requests to pay tax or fees: how they are read, and how scams are told apart
  payees.py        who is paid, country by country: the only addresses ParcelHub opens for a payment
  photos.py        the pictures you keep with a package (files in data/photos)
  mailphotos.py    the delivery photo in a shop's "delivered" email, taken when you turn it on
  paywords.py      the words a request to pay is made of, language by language
parcelhub_mcp.py   plugin for AI assistants (MCP server)
  providers/       17TRACK, Ship24, Demo
  carriers/        direct carrier connectors (one file each) + _template.py
custom_carriers/   your private carriers (kept on update, not in git)
web/               the app (plain HTML/CSS/JS, no build step)
tests/             pytest
docs/              guides
```

## Roadmap

- [ ] Push notifications (Web Push over Tailscale HTTPS) and/or Telegram alerts
- [ ] Israel Post direct lookup (no quota)
- [ ] Map of the route
- [ ] Share a tracking link from another app straight into ParcelHub (Web Share Target)
- [ ] Multiple users / family members
- [ ] Windows service / tray icon so it starts with the computer

Ideas and pull requests are welcome.

## License

MIT
