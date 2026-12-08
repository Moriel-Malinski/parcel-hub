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
- Statuses: use only the ones in `server/statuses.py`. A new provider maps its statuses onto those.
- The server must stay private: never add code that opens ports on the router, and never suggest `tailscale funnel`.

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

## Adding a provider

Create `server/providers/<name>.py` with a `TrackingProvider` subclass (`fetch()`, and `register()` if the API needs numbers registered first), add it to `get_providers()` in `server/providers/__init__.py` (the order there is the fallback order), add a settings key in `server/settings.py`, and add the field to the Settings page.

## The Android helper app

`helper-android/` is a small Kotlin app (no libraries) that passes delivery text messages from the phone to `POST /api/inbox` (`server/inbox.py`). User guide: docs/HELPER.md.

- It is built by GitHub, not on this machine: a push to the `android-helper` branch runs `.github/workflows/helper-android.yml`, and the install file and the build log land on the `helper-builds` branch.
- Its key (`phh_…`, made in Settings → Messages from the phone) opens `/api/inbox*` and nothing else. Keep it that way.
- Only messages that look like delivery notices may leave the phone (`DeliveryFilter.kt`), and the app talks to one address only: the ParcelHub it was connected to. Never add another address.
- Never commit a signing key (`*.keystore`, `*.jks`).
