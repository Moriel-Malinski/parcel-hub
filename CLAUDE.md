# Notes for Claude Code

ParcelHub is a self-hosted package tracker: FastAPI + SQLite backend in `server/`, plain HTML/CSS/JS app in `web/` (no build step), tests in `tests/`.

## Run and test

```bash
pip install -r requirements.txt
python run.py            # http://localhost:8787, prints a first-run setup code
python -m pytest -q
```

## Rules

- **Never read, print, log or commit secrets.** API keys and the Gmail app password live in `data/settings.json` or `.env`, both git-ignored. Don't `cat` those files. When a user needs a key configured, have them paste it into the ParcelHub Settings page (or into `.env` themselves).
- Keep `web/` dependency-free (no bundler, no CDN). Every string shown in the UI goes in `web/i18n.js` in **both** `en` and `he`.
- Escape all data before putting it in HTML (`esc()` in `app.js`); email subjects and carrier text are untrusted.
- Statuses: use only the ones in `server/statuses.py`. A new provider maps its statuses onto those.
- The server must stay private: never add code that opens ports on the router, and never suggest `tailscale funnel`.

## Helping a user get a free tracking key

When the user asks to set up a tracking provider:

1. Recommend 17TRACK (see `docs/FREE_TIER.md`).
2. If you can drive a browser, open <https://api.17track.net> and help with sign-up. For the email, if the user wants it, use a plus-address such as `name+17track@gmail.com`. Let the user type passwords and solve CAPTCHAs themselves.
3. Don't copy the key yourself. Ask the user to copy it from **Settings → Security → Access Key** and paste it into ParcelHub → Settings → Tracking data → Save.
4. Confirm it works by checking that **Active now** says `17track` in ParcelHub Settings, or by calling `GET /api/provider` (it returns the provider name and quota, never the key).

## Adding a provider

Create `server/providers/<name>.py` with a `TrackingProvider` subclass (`fetch()`, and `register()` if the API needs numbers registered first), add it to `get_provider()` in `server/providers/__init__.py`, add a settings key in `server/settings.py`, and add the field to the Settings page.
