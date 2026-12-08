import os
import tempfile
import time

os.environ.setdefault("PARCELHUB_DATA", tempfile.mkdtemp())

from fastapi.testclient import TestClient  # noqa: E402

from server import db, inbox, tracker  # noqa: E402
from server.main import app, ensure_setup_code  # noqa: E402

OUT_FOR_DELIVERY = "שלום, החבילה LP00700000000001 יצאה למסירה והשליח בדרך אליך"


def owner() -> TestClient:
    """A browser that is logged in to ParcelHub."""
    c = TestClient(app)
    if c.get("/api/status").json()["setup_needed"]:
        c.post("/api/setup", json={"code": ensure_setup_code(), "password": "secret1"})
    c.post("/api/login", json={"password": "secret1"})
    assert c.get("/api/packages").status_code == 200
    return c


def test_helper_key_opens_the_inbox_and_nothing_else():
    c = owner()
    made = c.post("/api/helper/key", json={"name": "My phone"}).json()
    assert made["key"].startswith("phh_")
    phone, h = TestClient(app), {"Authorization": f"Bearer {made['key']}"}

    assert phone.get("/api/inbox/ping", headers=h).json()["ok"] is True
    for path in ("/api/packages", "/api/settings", "/api/helper", "/api/tokens"):
        assert phone.get(path, headers=h).status_code in (401, 403), path
    assert phone.get("/api/inbox/ping").status_code == 401
    assert phone.post("/api/inbox", json={"text": "hello there"},
                      headers={"Authorization": "Bearer phh_not-a-real-key"}).status_code == 401

    listed = [p for p in c.get("/api/helper").json()["phones"] if p["id"] == made["id"]][0]
    assert listed["name"] == "My phone" and listed["last_seen"]
    assert "hash" not in listed and "key" not in listed

    assert c.delete(f"/api/helper/key/{made['id']}").status_code == 200
    assert phone.get("/api/inbox/ping", headers=h).status_code == 401


def test_a_connect_link_nobody_used_expires_and_is_not_listed():
    c = owner()
    made = c.post("/api/helper/key", json={"name": "Android"}).json()
    # The button was pressed, but no helper app has been in touch yet: no phone to show.
    assert made["id"] not in [p["id"] for p in c.get("/api/helper").json()["phones"]]

    keys = db.kv_get("helper_keys", [])
    for k in keys:
        if k["id"] == made["id"]:
            k["created_at"] = "2020-01-01T00:00:00+00:00"   # the link was made long ago
    db.kv_set("helper_keys", keys)
    phone, h = TestClient(app), {"Authorization": f"Bearer {made['key']}"}
    assert phone.get("/api/inbox/ping", headers=h).status_code == 401

    # A fresh link works, and once the helper has used it the phone is listed and stays connected.
    fresh = c.post("/api/helper/key", json={"name": "Android"}).json()
    h = {"Authorization": f"Bearer {fresh['key']}"}
    assert phone.get("/api/inbox/ping", headers=h).status_code == 200
    assert fresh["id"] in [p["id"] for p in c.get("/api/helper").json()["phones"]]
    keys = db.kv_get("helper_keys", [])
    for k in keys:
        if k["id"] == fresh["id"]:
            k["created_at"] = "2020-01-01T00:00:00+00:00"
    db.kv_set("helper_keys", keys)
    assert phone.get("/api/inbox/ping", headers=h).status_code == 200
    c.delete(f"/api/helper/key/{fresh['id']}")


def test_message_with_a_known_number_becomes_a_step():
    pkg, _ = tracker.add_package("LP00700000000001", title="Headphones")
    out = inbox.handle(source="sms", app=None, sender="CHEETAH", text=OUT_FOR_DELIVERY, when=db.now_iso())
    assert out["result"] == "step" and out["package"] == "Headphones"

    p = tracker.get_package(pkg["id"])
    assert p["status"] == "out_for_delivery"
    steps = [e for e in p["events"] if e["description"].startswith("💬 ")]
    assert len(steps) == 1 and steps[0]["carrier"] == "SMS · CHEETAH"

    # The same text again a moment later (the SMS's own notification) is not a second step.
    again = inbox.handle(source="notification", app="com.samsung.android.messaging", sender="Cheetah",
                         text=OUT_FOR_DELIVERY, when=db.now_iso())
    assert again["result"] == "double"
    assert len([e for e in tracker.get_package(pkg["id"])["events"] if e["description"].startswith("💬 ")]) == 1


def test_new_number_in_a_delivery_message_adds_the_package():
    out = inbox.handle(source="sms", app=None, sender="GAASH",
                       text="חבילה מספר TMU700000001 בדרך אליך ותימסר בימים הקרובים", when=db.now_iso())
    assert out["result"] == "added"
    row = db.one("SELECT * FROM packages WHERE tracking_number = 'TMU700000001'")
    assert row["source"] == "sms" and row["store"] == "GAASH" and row["status"] == "in_transit"


def test_messages_that_are_not_about_a_known_delivery_are_ignored():
    before = db.one("SELECT COUNT(*) n FROM packages")["n"]
    for text in ("קוד האימות שלך הוא 482913. אין למסור אותו לאיש",
                 "Your account balance is 1,234.50 as of today",
                 "מבצע! משלוח חינם על כל האתר, עד 50% הנחה",
                 "השליח בדרך אליך ויגיע בתוך שעה"):  # about a delivery, but nothing says which package
        assert inbox.handle(source="sms", app=None, sender="0000000000", text=text, when=db.now_iso())["result"] == "ignored"
    assert db.one("SELECT COUNT(*) n FROM packages")["n"] == before


def test_inbox_endpoint_and_the_recent_list():
    c = owner()
    key = c.post("/api/helper/key", json={}).json()["key"]
    pkg, _ = tracker.add_package("LP00700000000002", title="Lamp")

    r = TestClient(app).post("/api/inbox", headers={"Authorization": f"Bearer {key}"}, json={
        "source": "sms", "sender": "HFD", "time": int(time.time() * 1000),
        "text": "החבילה LP00700000000002 ממתינה לאיסוף בנקודת החלוקה. קוד איסוף: 4411"})
    assert r.status_code == 200 and r.json()["result"] == "step" and r.json()["package"] == "Lamp"
    assert tracker.get_package(pkg["id"])["status"] == "ready_for_pickup"

    newest = c.get("/api/helper").json()["recent"][0]
    assert newest["package"] == "Lamp" and newest["result"] == "step" and newest["sender"] == "HFD"

    assert c.delete("/api/helper/recent").status_code == 200
    assert c.get("/api/helper").json()["recent"] == []


def test_a_far_off_time_from_the_phone_is_replaced():
    now = int(time.time() * 1000)
    assert inbox.to_iso(now)[:13] == db.now_iso()[:13]
    assert inbox.to_iso(now - 40 * 86400 * 1000)[:10] == db.now_iso()[:10]
    assert inbox.to_iso(None)[:10] == db.now_iso()[:10]
