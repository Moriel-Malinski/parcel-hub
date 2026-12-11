"""Pieces of the web app's own code, run for real. They need Node.js, which GitHub's test machines have;
on a machine without it these tests are skipped."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent / "web"
APP = (WEB / "app.js").read_text(encoding="utf-8")
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(not NODE, reason="needs Node.js")


def _function(name: str) -> str:
    """The source of one of app.js's functions (they are indented by two spaces)."""
    m = re.search(r"^  function " + name + r"\(.*?^  \}$", APP, re.S | re.M)
    assert m, f"{name} not found in app.js"
    return m.group(0)


def _run(js: str):
    out = subprocess.run([NODE, "-e", js], capture_output=True, text=True, timeout=30, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


@needs_node
def test_how_long_ago_has_no_count_in_brackets_and_rolls_over_to_the_next_unit():
    said = _run("""
      const T = (k) => k, locale = () => "he";
      // The browser's Hebrew wording as Chrome gives it: the count is said again in brackets.
      const WORDS = { "-1 hour": "לפני שעה (1)", "-2 hour": "לפני שעתיים (2)", "-1 minute": "לפני דקה (1)", "2 hour": "בעוד שעתיים (2)" };
      Intl.RelativeTimeFormat = class { format(n, unit) { return WORDS[n + " " + unit] || n + " " + unit; } };
      const NOW = Date.parse("2026-12-01T12:00:00Z"); Date.now = () => NOW;
      %s
      const ago = (seconds) => rel(new Date(NOW - seconds * 1000).toISOString());
      console.log(JSON.stringify({ hour: ago(3600), two: ago(7200), minute: ago(60), ahead: ago(-7200),
        nearly_minute: ago(59.7), nearly_hour: ago(3580), nearly_day: ago(86000),
        three_hours: ago(3 * 3600), days: ago(5 * 86400), seconds: ago(20), none: rel(null) }));
    """ % _function("rel"))
    assert (said["hour"], said["two"], said["minute"], said["ahead"]) == ("לפני שעה", "לפני שעתיים", "לפני דקה", "בעוד שעתיים")
    assert said["nearly_minute"] == "לפני דקה"       # not "60 seconds ago"
    assert said["nearly_hour"] == "לפני שעה"         # not "60 minutes ago"
    assert said["nearly_day"] == "-1 day"            # not "24 hours ago": the browser says "yesterday" for it
    assert (said["three_hours"], said["days"], said["seconds"], said["none"]) == ("-3 hour", "-5 day", "-20 second", "never")


@needs_node
def test_station_names_get_smaller_letters_only_as_far_as_they_need():
    smallest = re.search(r"const SMALLEST_STEP = ([\d.]+);", APP).group(1)
    fitted = _run("""
      // A row of six names, as the browser lays it out: six columns and five gaps of 5px. At full size the names
      // need `names` pixels; smaller letters need less. Columns are equal while the names fit; when they do not,
      // the columns are as wide as the names and reach past the row, unless the row is "tight" (equal columns).
      const row = (width, names) => ({ width, names, clientWidth: Math.round(width), children: { length: 6 },
        classList: { on: new Set(), add(c) { this.on.add(c); }, remove(c) { this.on.delete(c); } },
        style: { fit: null, setProperty(k, v) { this.fit = +v; }, removeProperty() { this.fit = null; } } });
      const getComputedStyle = (r) => {
        const room = r.width - 25, wanted = r.names * (r.style.fit || 1);
        const column = (r.classList.on.has("tight") || wanted <= room ? room : wanted) / 6;
        return { columnGap: "5px", width: r.width + "px", gridTemplateColumns: Array(6).fill(column + "px").join(" ") };
      };
      const window = {}, SMALLEST_STEP = %s;
      let stepsObs = null, shown = null;
      const $app = { querySelector: () => shown };
      %s
      const out = {};
      for (const [name, width, names] of [["roomy", 335.6, 269], ["a little short", 284, 271], ["far too short", 199, 271]]) {
        shown = row(width, names); fitSteps();
        const columns = getComputedStyle(shown).gridTemplateColumns.split(" ").reduce((sum, c) => sum + parseFloat(c), 0);
        out[name] = { fit: shown.style.fit, tight: shown.classList.on.has("tight"), fits: columns + 25 <= width + 0.5 };
      }
      shown = null; fitSteps();          // a screen without the row
      console.log(JSON.stringify(out));
    """ % (smallest, _function("fitSteps")))
    assert fitted["roomy"] == {"fit": None, "tight": False, "fits": True}                 # nothing is touched when it fits
    assert fitted["a little short"] == {"fit": 0.95, "tight": False, "fits": True}        # just enough smaller
    assert fitted["far too short"] == {"fit": float(smallest), "tight": True, "fits": True}  # no smaller than can be read


def test_the_fit_of_station_names_does_not_count_the_dot_of_the_last_station():
    """The dot of the station a parcel is at hangs past the end of its column. On a delivered parcel that is the end
    of the row: measured by the row's scroll width, every delivered parcel looked as if its names did not fit."""
    code = re.sub(r"//.*", "", _function("fitSteps"))       # the code without its comments
    assert "gridTemplateColumns" in code and "scrollWidth" not in code
