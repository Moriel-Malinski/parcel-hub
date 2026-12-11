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


_clock = [0]


def sms(sender: str, text: str, source: str = "sms", app: str | None = None) -> dict:
    """One message from the phone, each a minute after the one before."""
    _clock[0] += 1
    return inbox.handle(source=source, app=app, sender=sender, text=text, when=f"2026-12-11T10:{_clock[0]:02d}:00+00:00")


def test_a_couriers_own_number_starts_a_package():
    # Couriers inside a country number a parcel for themselves and say it in their own words.
    for sender, text, number in (
            ("CHEETAH", "שלום, משלוח מספר 700123456 מחברת KSP בדרכו אליך וצפוי להגיע תוך 3 ימי עסקים", "700123456"),
            ("HFD", "HFD: חבילתך מס' 70087654 מ-ZARA נקלטה אצלנו ותימסר בימים הקרובים", "70087654"),
            ("PickUp", "חבילה מס׳ 7004455667 ממתינה לך בנקודת האיסוף סופר השכונה", "7004455667"),
            ("ParcelCo", "Your parcel no. 7005566778 is on its way and will arrive tomorrow", "7005566778"),
            ("FedEx", "FedEx: המשלוח שלך 794600001234 בדרך. מסירה צפויה 14/12", "794600001234")):
        out = sms(sender, text)
        assert out["result"] == "added", text
        row = db.one("SELECT * FROM packages WHERE tracking_number = ?", (number,))
        assert row["source"] == "sms" and row["store"] == sender and not row["handle_only"]
        # Tracking sites are asked about a number only when its shape is one they may know.
        assert tracker.told_by_messages(row) == (number != "794600001234")
        assert tracker.get_package(row["id"])["told_by_messages"] == tracker.told_by_messages(row)

    before = db.one("SELECT COUNT(*) n FROM packages")["n"]
    for sender, text in (
            ("Wolt", "ההזמנה שלך מ-Wolt בדרך! השליח יגיע בעוד 12 דקות"),                    # a meal
            ("NEXT", "לקוח יקר, הזמנתך מספר 70055512 מאתר Next יצאה למשלוח"),              # an order's number is not a parcel's
            ("SALE", "משלוח חינם בקנייה מעל 199 ש״ח! מבצע סוף שנה על כל חבילה"),            # an advertisement
            ("HFD", "קוד האימות שלך לקבלת חבילה מס' 70011111 הוא 482913"),                  # a code is never used
            ("0501112222", "לתיאום משלוח 0501234567 חייגו אלינו"),                          # a phone number
            ("Shop", "Your package 12-05 was delivered")):                                 # no number, and nothing left to follow
        assert sms(sender, text)["result"] == "ignored", text
    assert db.one("SELECT COUNT(*) n FROM packages")["n"] == before


def test_a_number_is_matched_as_a_whole():
    from server.detect import find_numbers, mentions
    assert mentions("PARCEL 70087654 IS HERE", "70087654") and mentions("TRACK/70087654?X=1", "70087654")
    assert not mentions("CALL 0570087654", "70087654") and not mentions("LP0070087654012", "70087654")
    assert find_numbers("לתיאום מסירה חייגו 0501234567 או 972501234567") == []
    assert find_numbers("AWB 7001234567 arrives tomorrow") == [("7001234567", "tracking")]
    # A short number sits inside longer ones. A message about another parcel is not a step of this one.
    short = db.one("SELECT id FROM packages WHERE tracking_number = '70087654'")["id"]
    steps = lambda: db.one("SELECT COUNT(*) n FROM events WHERE package_id = ?", (short,))["n"]      # noqa: E731
    had = steps()
    out = sms("AliExpress", "שלום רב, חבילה חדשה בדרך אליך! מספר מעקב: LP0070087654012")
    assert out["result"] == "added" and out["package"] == "LP0070087654012" and steps() == had


def test_the_next_message_of_a_sender_joins_its_package():
    # A package from an email, say: its carrier is known by name, and that carrier's messages give no number.
    pkg, _ = tracker.add_package("LP00710000000777", store="Shopy", carrier="Shopy / Zoom Express")
    out = sms("ZoomExpress", "שלום, השליח של זום בדרך אליך עם החבילה ויגיע עד 14:00")
    assert (out["result"], out["package_id"]) == ("step", pkg["id"])
    assert tracker.get_package(pkg["id"])["events"][0]["carrier"] == "SMS · ZoomExpress"
    # A person's number: only a package it told about before.
    assert sms("0507770000", "החבילה LP00710000000777 אצלי, אני בדרך אליך")["result"] == "step"
    assert sms("0507770000", "השליח הגיע, החבילה מחכה ליד הדלת")["package_id"] == pkg["id"]
    assert sms("0507771111", "השליח הגיע, החבילה מחכה ליד הדלת למטה")["result"] == "ignored"
    assert sms("", "השליח כבר הגיע, החבילה מחכה ליד הדלת בקומה למטה")["result"] == "ignored"      # no sender: nobody to recognise
    # Two open packages of the same sender: nobody can tell which one is meant.
    other, _ = tracker.add_package("LP00710000000888", store="Shopy", carrier="Zoom Express")
    assert sms("ZoomExpress", "החבילה שלך נמסרה בהצלחה, תודה שבחרת בנו")["result"] == "ignored"
    # An advertisement of a sender we know is not a step.
    with db.tx() as c:
        c.execute("UPDATE packages SET archived = 1 WHERE id = ?", (other["id"],))
    assert sms("ZoomExpress", "מבצע! משלוח חינם לחבילה הבאה שלך עם קופון ZOOM10")["result"] == "ignored"
    assert sms("ZoomExpress", "החבילה שלך נמסרה בהצלחה, תודה שבחרת בנו. זום")["package_id"] == pkg["id"]
    assert tracker.get_package(pkg["id"])["status"] == "delivered"


def test_a_company_tells_of_a_parcel_without_a_number():
    out = sms("MahirLi", "מהיר לי: החבילה שלך מ-Shein נאספה ותגיע אליך בימים הקרובים")
    assert out["result"] == "added" and out["package"] == "MahirLi"       # it goes by its sender, never by the made-up handle
    row = db.one("SELECT * FROM packages WHERE id = ?", (out["package_id"],))
    assert row["handle_only"] == 1 and row["store"] == "MahirLi" and row["status"] == "in_transit"
    page = tracker.get_package(row["id"])
    assert page["handle_only"] and page["told_by_messages"]
    assert next(p for p in tracker.list_packages() if p["id"] == row["id"])["told_by_messages"]
    # Its handle is not a number: no message matches it, and no tracking site is asked.
    assert sms("Other", f"package {row['tracking_number']} is ready for you")["package_id"] != row["id"]

    # The sender's next messages join it, and the one that tells the number gives it to the parcel.
    assert sms("MahirLi", "מהיר לי: החבילה בדרך אליך, השליח יגיע היום")["package_id"] == row["id"]
    out = sms("MahirLi", "מהיר לי: חבילה מספר 70044556 נמסרה לשליח ותגיע עד הערב")
    assert (out["result"], out["package_id"]) == ("step", row["id"])
    row = db.one("SELECT * FROM packages WHERE id = ?", (row["id"],))
    assert (row["tracking_number"], row["handle_only"]) == ("70044556", 0)
    assert len(tracker.get_package(row["id"])["events"]) == 3

    before = db.one("SELECT COUNT(*) n FROM packages")["n"]
    for sender, text, source, app in (
            ("Dana", "החבילה שלך הגיעה אליי, בוא לקחת", "notification", "com.whatsapp"),     # a person, in a chat
            ("0501112222", "החבילה שלך תגיע מחר בין 8 ל-12", "sms", None),                   # a person's number
            ("Wolt", "המשלוח שלך יצא לדרך, השליח יגיע בעוד 12 דקות", "sms", None),           # a meal: no parcel is named
            ("דני", "החבילה אצלי", "sms", None)):
        assert sms(sender, text, source, app)["result"] == "ignored", text
    assert db.one("SELECT COUNT(*) n FROM packages")["n"] == before


def test_tracking_sites_are_not_asked_about_a_couriers_own_number(monkeypatch):
    from server.providers import TrackingProvider
    asked: list[str] = []

    class Site(TrackingProvider):
        name, needs_register = "made-up site", True

        def register(self, numbers):
            asked.extend(numbers)
            return {n: None for n in numbers}

        def fetch(self, numbers):
            return {}

    monkeypatch.setattr(tracker, "get_providers", lambda: [Site()])
    local = db.one("SELECT * FROM packages WHERE tracking_number = '700123456'")
    known = db.one("SELECT * FROM packages WHERE tracking_number = '794600001234'")
    out = tracker.refresh([local["id"], known["id"]])
    assert out["ok"] and asked == ["794600001234"]
    assert db.one("SELECT last_error, registered FROM packages WHERE id = ?", (local["id"],)) == {"last_error": None, "registered": 0}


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
