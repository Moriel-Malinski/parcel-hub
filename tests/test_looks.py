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


def _rule(selector: str) -> str:
    """What the stylesheet says for exactly this selector."""
    m = re.search(r"(?:^|[}\n])\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", CSS)
    assert m, f"no rule for {selector}"
    return m.group(1)


def test_right_to_left_rules_win_over_the_rules_they_correct():
    # The line under the top bar fills from the right. The rule it corrects starts with "html:not(.no-motion)":
    # a rule that names less than that loses to it, and the line filled from the left in Hebrew and Arabic.
    assert "transform-origin: 0 50%" in _rule("html:not(.no-motion) .top::after")
    assert "transform-origin: 100% 50%" in _rule('html[dir="rtl"]:not(.no-motion) .top::after')
    # The line beside a group's title starts at the title: it is drawn from there and fades away from there.
    mirrored = _rule('[dir="rtl"] .group-title::after')
    assert "transform-origin: 100% 50%" in mirrored and "linear-gradient(270deg" in mirrored
    # A hint in an empty number field is in the reader's language, and is read from the right.
    assert "direction: rtl" in _rule('[dir="rtl"] input.mono:placeholder-shown')


def test_a_parcel_number_is_marked_and_not_its_line():
    """A line that is itself left to right lands on the left of a Hebrew screen, away from the title above it."""
    assert '<span class="mono">${esc(numberOf(p))}</span>' in APP
    assert not re.search(r'class="[^"]*mono[^"]*">\$\{esc\(numberOf\(p\)\)\}</div>', APP)
    assert APP.count("${numberHtml(p)}") == 2      # on the card and on the package's page


def test_what_follows_the_mouse_does_not_move_from_under_it():
    """The card tilts under the mouse. It listens on its wrapper, which stays put: a card that listened on itself
    lost the mouse at its far edge, straightened, and tilted again at every small movement."""
    tilt = re.search(r'(\w+)\.addEventListener\("pointermove", \(e\) => \{(?:(?!addEventListener).)*?perspective\(900px\)', APP, re.S)
    assert tilt and tilt.group(1) == "place", "the tilt must listen on the card's wrapper"
    assert "place.getBoundingClientRect()" in tilt.group(0) and "c.getBoundingClientRect()" not in tilt.group(0)
    assert 'place.addEventListener("pointerleave"' in APP


def test_texts_give_way_before_they_are_cut():
    # Station names: the app makes them smaller when they do not fit (fitSteps), and below that they may break.
    assert "var(--fit, 1)" in _rule(".step") and "overflow-wrap: anywhere" in _rule(".steps.tight .step")
    assert re.search(r"wirePullToClose\(.*\);\s*fitSteps\(\);", APP)
    # A card's name keeps room to be read; the status goes under it when both do not fit.
    assert "flex-wrap: wrap" in _rule(".card-head") and "flex: 1 1 7.5rem" in _rule(".card-title")
    # Columns that take what is left, and no more.
    assert "minmax(0, 1fr)" in _rule(".legend") and "minmax(0, 1fr)" in _rule(".info")
    # Other people's words (messages, carriers' notes) break rather than leave their box.
    assert "overflow-wrap: anywhere" in _rule(".own-dir")
    # The top bar's buttons keep a size that can be pressed.
    assert "min-width: 36px" in _rule(".top-row > .icon-btn")


def test_a_photo_takes_its_room_before_it_comes():
    # A picture's square has its size before the picture is loaded. Without that, each picture that arrived
    # pushed the rest of the package's page down.
    square = re.search(r"\.photo\s*\{([^}]*)\}", CSS)
    assert square and re.search(r"aspect-ratio:\s*1\b", square.group(1))
    # A picture's address is made of numbers only, and its texts go through esc() like every other text.
    draw = APP[APP.index("function drawPhotos(p)"):APP.index("function openPhoto(p, photoId)")]
    assert "/api/packages/${Number(p.id)}/photos/${Number(ph.id)}" in draw
    assert 'esc(T("photos"))' in draw and 'esc(T("photo_add"))' in draw and 'esc(T("photos_hint"))' in draw
    # What the reader chooses is made smaller before it is sent, and sent as the picture itself.
    assert "await shrink(file)" in APP and 'c.toBlob(done, "image/jpeg"' in APP
