# Carriers: add your own, share with everyone

ParcelHub gets tracking data in two ways:

1. **Direct carriers** (this folder system). When a tracking number matches a carrier's pattern, ParcelHub asks that carrier's own API. That's free and doesn't use your 17TRACK / Ship24 quota.
2. **Aggregators** (17TRACK, then Ship24 as a backup). They're used for everything a direct carrier doesn't answer.

Each direct carrier is **one small Python file**.

| Folder | Who it's for | On update | On GitHub |
|---|---|---|---|
| `server/carriers/` | everyone | replaced with the new version | yes, shared |
| `custom_carriers/` | just you | **kept** | no, private |

## Carriers included

Run `python -m server.carriers --list` to see what your copy has.

| Carrier | Countries | Key | Status |
|---|---|---|---|
| DHL (Express, Parcel, eCommerce) | worldwide | free, [developer.dhl.com](https://developer.dhl.com) | beta |

### Wanted

Help is welcome for: **Israel Post (דואר ישראל)**, **Gaash (Temu, Israel)**, **Cheetah / Exelot / HFD / Done (Israel)**, Cainiao, YunExpress, 4PX, UPS, FedEx, USPS, Royal Mail, La Poste, Deutsche Post. If you know a carrier's tracking API (official, or the one its own tracking page uses), open an issue or a pull request.

## Add a carrier in 5 minutes

1. Copy `server/carriers/_template.py` to `custom_carriers/<carrier_id>.py` (or to `server/carriers/` if you plan to share it).
2. Fill in `CARRIER`:
   - `id`: short, lowercase, same as the file name.
   - `patterns`: regexes that match this carrier's numbers (uppercase, no spaces), e.g. `r"^TMU\d{9,12}$"`. Keep them specific, so you don't catch other carriers' numbers.
   - `needs_key`, `key_url`: if the API needs a key.
3. Write `track(number, key)`: call the API, return a `TrackResult` with `TrackEvent`s, map statuses to ParcelHub's (`server/statuses.py`), and **return `None` when the carrier doesn't know the number** (ParcelHub then falls back to 17TRACK / Ship24).
4. Test it with a real number:
   ```bash
   python -m server.carriers <your tracking number>
   ```
5. Restart ParcelHub. The carrier appears in **Settings → Carriers**, with a key field if it needs one.

Keys are stored in ParcelHub's private `data/` folder, or in `.env` as `CARRIER_<ID>_KEY=...`. Never put a key in the carrier file.

## Doing it with Claude Code

Open the ParcelHub folder in Claude Code and say, for example:

> Add a carrier for Israel Post to ParcelHub. Here is a tracking number to test with: RR123456785IL

Claude Code follows [CLAUDE.md](../CLAUDE.md): it finds the carrier's tracking API, writes the file from the template, tests it with your number, and asks before sharing anything.

## Rules for shared carriers (pull requests)

- Use official or public endpoints the carrier's own tracking page uses. No CAPTCHA bypassing, no logging in as someone else, and respect rate limits (ParcelHub refreshes every few hours, not every second).
- No secrets in code. Read the key from the `key` argument.
- Return `None` when the number is unknown, and raise an exception on real errors.
- Add a line to the "Carriers included" table above.
- `python -m pytest` must pass. The test suite loads every carrier and checks its `CARRIER` info.
