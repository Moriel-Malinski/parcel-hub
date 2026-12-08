"""The look (day or night, or one fixed look) is decided in two places: web/index.html sets it
before the first paint, and web/app.js keeps it up to date. They must follow the same rules."""
import json
import re
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
APP = (WEB / "app.js").read_text(encoding="utf-8")
PAGE = (WEB / "index.html").read_text(encoding="utf-8")
CSS = (WEB / "style.css").read_text(encoding="utf-8")


def _names(text: str, name: str) -> list[str]:
    m = re.search(r"\b" + name + r"\s*=\s*\[([^\]]*)\]", text)
    assert m, f"{name} not found"
    return re.findall(r'"([a-z]+)"', m.group(1))


def test_page_and_app_know_the_same_looks():
    looks = _names(APP, "THEMES")
    assert looks == _names(PAGE, "ALL")
    assert _names(APP, "LIGHT") == _names(PAGE, "LIGHT")
    assert set(_names(APP, "LIGHT")) < set(looks)


def test_page_and_app_share_defaults_and_settings():
    for default in ('"07:00"', '"19:00"', '"glass"', '"glassneon"'):
        assert default in APP and default in PAGE, default
    for key in ("ph_auto", "ph_theme", "ph_theme_day", "ph_theme_night", "ph_day_from", "ph_night_from"):
        assert f'"{key}"' in APP and f'"{key}"' in PAGE, key
    hour = r"/^([01]\d|2[0-3]):[0-5]\d$/"   # how a stored hour is checked
    assert hour in APP and hour in PAGE


def test_every_look_is_complete():
    en = json.loads((WEB / "locales" / "en.json").read_text(encoding="utf-8"))
    bars = re.search(r"THEME_BAR\s*=\s*\{([^}]*)\}", APP).group(1)
    for look in _names(APP, "THEMES"):
        assert f"theme_{look}" in en, look                    # a name
        assert f".tp-{look}" in CSS, look                     # a preview tile in Settings
        assert re.search(rf"\b{look}:\s*\"#", bars), look      # a colour for the phone's status bar
    for light in _names(APP, "LIGHT"):                        # light looks say so, and tint the journey line dark
        block = re.search(r'\[data-theme="' + light + r'"\]\s*\{([^}]*)\}', CSS).group(1)
        assert "color-scheme: light" in block and "--track:" in block and "--station:" in block, light
