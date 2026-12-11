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


def test_the_page_keeps_its_height_when_the_top_bar_shrinks():
    # The bar shrinks once the page is scrolled. If that made the page shorter, a page only a few pixels taller than the
    # screen would spring back, the bar would grow again, and so on without end: the top of the app flickered.
    big = re.search(r"\.top \{\s*position: sticky;[^}]*?padding: calc\((\d+)px \+ env\(safe-area-inset-top\)\) 0 (\d+)px;", CSS)
    small = re.search(r"\.top\.scrolled \{ padding-top: calc\((\d+)px \+ env\(safe-area-inset-top\)\); padding-bottom: (\d+)px; \}", CSS)
    gap = re.search(r"\.top\.scrolled \+ \.top-gap \{ height: (\d+)px; \}", CSS)
    assert big and small and gap, "the top bar's paddings or its gap were not found in style.css"
    lost = int(big[1]) - int(small[1]) + int(big[2]) - int(small[2])
    assert int(gap[1]) == lost, f"the bar loses {lost}px when it shrinks, and the gap under it gains {gap[1]}px"
    # at the same pace, so the page's height holds at every moment of the change
    assert ".top { transition: padding .25s ease;" in CSS and ".top-gap { height: 0; transition: height .25s ease; }" in CSS
    # every top bar is drawn with its gap
    assert APP.count('class="top"') == 1 and '</div></header><div class="top-gap" aria-hidden="true"></div>' in APP
    # and the bar grows back at another place than it shrinks, so a page resting at the edge does not switch it back and forth
    marks = re.search(r"const SHRINK_AT = (\d+), GROW_AT = (\d+);", APP)
    assert marks and int(marks[1]) > int(marks[2]) >= 0
    assert "window.scrollY > 8" not in APP
