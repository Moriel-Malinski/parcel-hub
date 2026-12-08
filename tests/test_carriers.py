import os
import tempfile
import textwrap
from pathlib import Path

from server import carriers
from server import statuses as S


def test_builtin_carriers_load_and_are_valid():
    found = carriers.all_carriers(reload=True)
    assert "dhl" in found
    assert carriers.load_errors() == []
    for c in found.values():
        assert c.id == c.id.lower() and c.patterns and c.name
        assert all(s in S.ALL for s in [S.IN_TRANSIT])


def test_custom_carrier_is_used_before_aggregators(monkeypatch):
    d = Path(tempfile.mkdtemp())
    (d / "gaash_test.py").write_text(textwrap.dedent('''
        from server import statuses as S
        from server.providers.base import TrackEvent, TrackResult
        CARRIER = {"id": "gaash_test", "name": "Gaash (test)", "patterns": [r"^TMU\\d{9}$"]}
        def track(number, key):
            if number == "TMU000000000":
                return None
            return TrackResult(status=S.OUT_FOR_DELIVERY,
                               events=[TrackEvent(time="2026-12-07T08:00:00Z", description="With courier")])
    '''))
    (d / "broken.py").write_text("this is not python(")
    monkeypatch.setattr(carriers, "CUSTOM_DIR", d)
    found = carriers.all_carriers(reload=True)
    assert "gaash_test" in found and found["gaash_test"].custom
    assert any("broken.py" in e for e in carriers.load_errors())
    c, res = carriers.track_direct("TMU123456789")
    assert c.id == "gaash_test" and res.status == S.OUT_FOR_DELIVERY and res.carrier == "Gaash (test)"
    assert carriers.track_direct("TMU000000000") == (None, None)
    assert carriers.track_direct("LP00512345678901") == (None, None)
    monkeypatch.setattr(carriers, "CUSTOM_DIR", Path(tempfile.mkdtemp()))
    carriers.all_carriers(reload=True)


def test_dhl_needs_key_so_it_is_skipped_without_one():
    os.environ.pop("CARRIER_DHL_KEY", None)
    carriers.all_carriers(reload=True)
    assert all(c.id != "dhl" for c in carriers.matching("1234567890"))
