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
    "refresh_hours": 6,
    "language": "en",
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
