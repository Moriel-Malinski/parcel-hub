import os
import tempfile

os.environ["PARCELHUB_DATA"] = tempfile.mkdtemp()

from fastapi.testclient import TestClient  # noqa: E402

from server.detect import find_tracking_numbers, guess_carrier, s10_valid  # noqa: E402
from server.main import app, ensure_setup_code  # noqa: E402


def test_s10():
    assert s10_valid("RR123456785IL") is True
    assert s10_valid("RR123456789IL") is False
    assert guess_carrier("RR123456785IL") == "Israel Post"
    assert guess_carrier("LP00123456789012") == "Cainiao"
    assert guess_carrier("1Z999AA10123456784") == "UPS"


def test_find_in_text():
    text = """Your order #123-4567 has shipped! Tracking number: LP00512345678901
    מספר מעקב: RR123456789IL  call 054-1234567"""
    nums = find_tracking_numbers(text)
    assert "LP00512345678901" in nums
    assert "RR123456789IL" in nums
    assert not any("0541234567" in n for n in nums)
    assert not any(n.startswith("123") for n in nums)


def test_flow():
    c = TestClient(app)
    assert c.get("/api/status").json()["setup_needed"] is True
    assert c.get("/api/packages").status_code == 401
    assert c.post("/api/setup", json={"code": "000000x", "password": "secret1"}).status_code == 403
    code = ensure_setup_code()
    assert c.post("/api/setup", json={"code": code, "password": "secret1"}).status_code == 200
    r = c.post("/api/packages", json={"tracking_number": "LP00512345678901", "title": "Phone case"})
    assert r.status_code == 200, r.text
    pkg = r.json()["package"]
    assert pkg["events"], "demo provider should fill events"
    assert pkg["provider"] == "demo"
    lst = c.get("/api/packages").json()
    assert len(lst["packages"]) == 1
    s = c.put("/api/settings", json={"seventeentrack_key": "abc"}).json()
    assert s["seventeentrack_key_set"] is True and "seventeentrack_key" not in s
    c.put("/api/settings", json={"seventeentrack_key": ""})
    assert c.post("/api/extract", json={"text": "tracking: YT1234567890123456"}).json()["numbers"]
    assert c.post("/api/logout").status_code == 200
    assert c.post("/api/login", json={"password": "nope"}).status_code == 403
    assert c.post("/api/login", json={"password": "secret1"}).status_code == 200


def test_tokens_and_search():
    c = TestClient(app)
    c.post("/api/login", json={"password": "secret1"})
    c.post("/api/packages", json={"tracking_number": "YT1234567890123456", "title": "Cables", "store": "AliExpress"})
    tok = c.post("/api/tokens", json={"name": "agent"}).json()["token"]
    a = TestClient(app)
    h = {"Authorization": f"Bearer {tok}"}
    found = a.get("/api/search", params={"q": "aliexpress"}, headers=h).json()["packages"]
    assert {p["tracking_number"] for p in found} >= {"YT1234567890123456"}
    assert a.get("/api/tokens", headers=h).status_code == 403
    assert a.put("/api/settings", json={"provider": "demo"}, headers=h).status_code == 403
    assert a.get("/api/packages", headers={"Authorization": "Bearer wrong"}).status_code == 401
    tid = c.get("/api/tokens").json()["tokens"][0]["id"]
    c.delete(f"/api/tokens/{tid}")
    assert a.get("/api/packages", headers=h).status_code == 401


def test_temu_gaash_email():
    text = ("ההזמנה שלך נשלחה ומספר המעקב מוכן. מספר המעקב של Gaash הינו TMU123456789. "
            "מזהה הזמנה: PO-097-12345678901234567")
    assert find_tracking_numbers(text) == ["TMU123456789"]
    assert find_tracking_numbers("Your DHL tracking number is 1234567890.") == ["1234567890"]
    assert find_tracking_numbers("הזמנה חדשה מס' 40718") == []


def test_web_files_are_never_stale():
    """After an update no device may keep running old files: the page asks for addresses that
    change with the files, and every web file tells the browser to check before reusing a copy."""
    import re
    c = TestClient(app)
    r = c.get("/")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
    urls = re.findall(r'"(/(?:style\.css|i18n\.js|app\.js)\?v=[\w.\-]+)"', r.text)
    assert len(urls) == 3, r.text
    for u in urls + ["/app.js", "/locales/en.json", "/icon.svg", "/sw.js"]:
        f = c.get(u)
        assert f.status_code == 200, u
        assert f.headers["cache-control"] == "no-cache", u
    # the browser's "has it changed?" question gets a short "no"
    etag = c.get("/app.js").headers["etag"]
    assert c.get("/app.js", headers={"If-None-Match": etag}).status_code == 304
