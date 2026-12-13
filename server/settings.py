"""App settings, stored in data/settings.json (never committed to git).

Secrets (API keys, Gmail app password) are write-only through the API:
the web app can set or clear them but never reads them back.
Every value can also come from an environment variable / .env file,
which wins over the file.
"""
import json
import os
import threading
from pathlib import Path

from .db import DATA_DIR

SETTINGS_PATH = DATA_DIR / "settings.json"
_lock = threading.RLock()

DEFAULTS = {
    "provider": "auto",            # auto | 17track | ship24 | demo
    "seventeentrack_key": "",
    "ship24_key": "",
    "gmail_address": "",
    "gmail_app_password": "",
    "gmail_scan_days": 30,
    "gmail_auto_scan": True,
    "gmail_photos": False,         # take the delivery photo that a shop's "delivered" email shows (mailphotos.py)
    "refresh_hours": 6,
    "language": "en",
    "country": "",                 # where parcels are received (ISO code), for choosing the post office and customs to offer
    "timezone": "",                # the reader's time zone, as the app tells it ("Asia/Jerusalem"): see reader_zone()
    "utc_offset": None,            # minutes between the reader's clock and UTC, for a computer with no zone data
    "password_hash": "",
    "carrier_keys": {},
}

SECRET_KEYS = {"seventeentrack_key", "ship24_key", "gmail_app_password", "password_hash", "carrier_keys"}

ENV_MAP = {
    "provider": "PARCELHUB_PROVIDER",
    "seventeentrack_key": "SEVENTEENTRACK_API_KEY",
    "ship24_key": "SHIP24_API_KEY",
    "gmail_address": "GMAIL_ADDRESS",
    "gmail_app_password": "GMAIL_APP_PASSWORD",
    "refresh_hours": "PARCELHUB_REFRESH_HOURS",
}


def _load_dotenv() -> None:
    env_file = Path(__file__).resolve().parent.parent / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


def _read_file() -> dict:
    if SETTINGS_PATH.exists():
        try:
            return json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def get_all() -> dict:
    with _lock:
        data = {**DEFAULTS, **_read_file()}
    for key, env in ENV_MAP.items():
        if os.environ.get(env):
            val = os.environ[env]
            data[key] = int(val) if isinstance(DEFAULTS[key], int) and not isinstance(DEFAULTS[key], bool) else val
    return data


def get(key: str):
    return get_all().get(key, DEFAULTS.get(key))


def update(changes: dict) -> None:
    with _lock:
        data = _read_file()
        for k, v in changes.items():
            if k in DEFAULTS:
                data[k] = v
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = SETTINGS_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(SETTINGS_PATH)
        try:
            os.chmod(SETTINGS_PATH, 0o600)
        except OSError:
            pass


def public_view() -> dict:
    """Settings safe to send to the browser: secrets become true/false."""
    data = get_all()
    out = {}
    for k, v in data.items():
        if k == "password_hash":
            continue
        if k in SECRET_KEYS:
            out[k + "_set"] = bool(v)
        else:
            out[k] = v
    out["env_locked"] = [k for k, env in ENV_MAP.items() if os.environ.get(env)]
    return out


# ---------- where parcels are received ----------

def country_code(value) -> str | None:
    """A country as two capital letters ("IL"), or None when the value is not one."""
    value = str(value or "").strip().upper()
    return value if len(value) == 2 and value.isascii() and value.isalpha() else None


def guess_home() -> str | None:
    """Where parcels are received, when the reader has not said: the country the app's language belongs
    to, when it is a language of one country (Hebrew: Israel). None when nothing tells.

    Where the packages here are going is not used for this guess: someone who sends parcels abroad
    tracks them here too."""
    from . import payments
    return payments.HOME_BY_LANGUAGE.get(get("language"))


def homes(dest=None, base: tuple | None = None) -> tuple[str, ...]:
    """The countries a parcel may be received in, the likeliest first: its own destination when the
    carrier told it (`dest`), the country chosen in Settings, the one the app's language tells. Empty
    when nothing tells. It says whose post office and customs ParcelHub offers, and whose imitations
    it looks for (payments.py). `base` is the answer without a destination, to save asking again."""
    if base is None:
        base = tuple(c for c in (country_code(get("country")), guess_home()) if c)
    return tuple(dict.fromkeys(c for c in (country_code(dest), *base) if c))


# ---------- the reader's clock ----------

# For a country that keeps one time, its zone. Used only until the app has told the reader's own.
_ZONE_OF_COUNTRY = {
    "IL": "Asia/Jerusalem", "GB": "Europe/London", "IE": "Europe/Dublin", "FR": "Europe/Paris", "DE": "Europe/Berlin",
    "AT": "Europe/Vienna", "BE": "Europe/Brussels", "NL": "Europe/Amsterdam", "IT": "Europe/Rome", "ES": "Europe/Madrid",
    "PT": "Europe/Lisbon", "PL": "Europe/Warsaw", "SE": "Europe/Stockholm", "CH": "Europe/Zurich", "TR": "Europe/Istanbul",
    "UA": "Europe/Kyiv", "EG": "Africa/Cairo", "IN": "Asia/Kolkata", "JP": "Asia/Tokyo", "KR": "Asia/Seoul",
    "CN": "Asia/Shanghai", "NZ": "Pacific/Auckland", "AR": "America/Argentina/Buenos_Aires",
}


def _zone(name):
    """A time zone by its name ("Asia/Jerusalem"), or None when this computer has no data for it."""
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(str(name)) if name else None
    except Exception:
        return None


def reader_zone():
    """The reader's own time zone, for times that an email gives without one ("10 December, 0:31").

    The app tells it (the zone's name, and how far the device's clock is from UTC, for a computer that has
    no zone data). Until it has: the zone of the reader's country, when the country keeps one time. And
    last, this computer's own clock, which is right when ParcelHub runs at home.
    """
    from datetime import datetime, timedelta, timezone
    zone = _zone(get("timezone"))
    if zone:
        return zone
    minutes = get("utc_offset")
    if isinstance(minutes, int) and not isinstance(minutes, bool) and -14 * 60 <= minutes <= 14 * 60:
        return timezone(timedelta(minutes=minutes))
    for country in homes():
        zone = _zone(_ZONE_OF_COUNTRY.get(country))
        if zone:
            return zone
    return datetime.now().astimezone().tzinfo
