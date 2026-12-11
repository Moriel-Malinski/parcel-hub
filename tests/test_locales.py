import json
import re
from pathlib import Path

LOC = Path(__file__).resolve().parent.parent / "web" / "locales"
EN = json.loads((LOC / "en.json").read_text(encoding="utf-8"))


def test_every_language_has_every_key_and_placeholder():
    files = sorted(LOC.glob("*.json"))
    assert len(files) >= 15
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        assert set(data) == set(EN), f"{f.name}: missing {set(EN) - set(data)}, extra {set(data) - set(EN)}"
        for k, v in EN.items():
            assert set(re.findall(r"\{\w+\}", v)) == set(re.findall(r"\{\w+\}", data[k])), f"{f.name}:{k}"


def test_languages_listed_in_i18n_js():
    js = (LOC.parent / "i18n.js").read_text(encoding="utf-8")
    codes = set(re.findall(r'code: "(\w+)"', js))
    assert codes == {f.stem for f in LOC.glob("*.json")}


def test_app_uses_only_known_keys():
    app = (LOC.parent / "app.js").read_text(encoding="utf-8")
    used = set(re.findall(r"\bT\(\"([a-z0-9_]+)\"\s*[,)]", app))
    assert used <= set(EN), used - set(EN)


def test_an_arrow_between_two_latin_words_is_marked_in_right_to_left_languages():
    """In Hebrew or Arabic, "Settings ← Security" is drawn as one left-to-right piece: the reader, coming from the
    right, meets "Security" first, with the arrow pointing back. A right-to-left mark on each side of the arrow
    keeps the two words in the order of the sentence."""
    js = (LOC.parent / "i18n.js").read_text(encoding="utf-8")
    rtl = set(re.findall(r'code: "(\w+)"[^}]*dir: "rtl"', js))
    assert {"he", "ar"} <= rtl
    for code in rtl:
        for key, text in json.loads((LOC / f"{code}.json").read_text(encoding="utf-8")).items():
            assert not re.search(r"[A-Za-z0-9)]\s*[←→]\s*[A-Za-z(]", text), f"{code}:{key}"
    marked = json.loads((LOC / "he.json").read_text(encoding="utf-8"))["g2_s2"]
    assert "Settings \u200f←\u200f Security" in marked
