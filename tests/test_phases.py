import json
import os
import re
import tempfile
from pathlib import Path

os.environ.setdefault("PARCELHUB_DATA", tempfile.mkdtemp())

from server import db, phases, tracker  # noqa: E402
from server import statuses as S  # noqa: E402

WEB = Path(__file__).resolve().parent.parent / "web"

STEPS = [
    # the made-up journey of the demo
    (S.INFO_RECEIVED, "Shipping label created, seller is preparing the parcel", "label"),
    (S.IN_TRANSIT, "Parcel picked up by carrier", "pickup"),
    (S.IN_TRANSIT, "Arrived at sorting center", "warehouse"),
    (S.IN_TRANSIT, "Departed from origin country", "plane"),
    (S.IN_TRANSIT, "Arrived at destination country", "plane"),
    (S.CUSTOMS, "Customs clearance in progress", "customs"),
    (S.IN_TRANSIT, "Released from customs, handed to local carrier", "customs"),
    (S.OUT_FOR_DELIVERY, "Out for delivery", "truck"),
    (S.READY_FOR_PICKUP, "Arrived at pickup point: locker near you", "pickup_point"),
    (S.DELIVERED, "Collected from pickup point", "home"),
    # other wordings carriers use
    (S.IN_TRANSIT, "Flight departed", "plane"),
    (S.IN_TRANSIT, "Hand over to airline", "plane"),
    (S.IN_TRANSIT, "Arrived at Ben Gurion Airport", "plane"),
    (S.IN_TRANSIT, "Loaded onto aircraft", "plane"),
    (S.IN_TRANSIT, "Departed from sorting center", "warehouse"),
    (S.IN_TRANSIT, "Processed at facility", "warehouse"),
    (S.IN_TRANSIT, "Arrived at destination sorting facility", "warehouse"),
    (S.IN_TRANSIT, "Vessel departed from port of Shanghai", "ship"),
    (S.IN_TRANSIT, "Loaded onto delivery vehicle", "truck"),
    (S.IN_TRANSIT, "In transit", "truck"),
    (S.IN_TRANSIT, "Shipment update", "truck"),
    (S.EXCEPTION, "Delivery attempt failed", "problem"),
    (None, "Returned to sender", "problem"),
    (None, "Something unknown", "other"),
    # Hebrew
    (S.IN_TRANSIT, "החבילה הגיעה למרכז המיון", "warehouse"),
    (S.IN_TRANSIT, "המשלוח המריא לישראל", "plane"),
    (S.IN_TRANSIT, "הגיע לנמל התעופה בן גוריון", "plane"),
    (S.IN_TRANSIT, "החבילה שוחררה מהמכס", "customs"),
    (S.IN_TRANSIT, "החבילה נאספה מהשולח", "pickup"),
    (None, "החבילה נמסרה", "home"),
]


def test_each_step_gets_the_phase_of_its_place():
    for status, text, want in STEPS:
        assert phases.phase_of(text, status) == want, text
        assert phases.phase_of(text, status) in phases.ALL


def test_a_hand_over_on_the_way_is_not_the_end_of_the_journey():
    assert phases.phase_of("Delivered to local carrier", S.IN_TRANSIT) == "pickup"
    assert phases.phase_of("נמסר לשליח", S.IN_TRANSIT) == "truck"
    assert phases.phase_of("Delivered to recipient", None) == "home"
    assert phases.phase_of("הנחת החבילה בתא", S.IN_TRANSIT) == "truck"   # "נחת" inside another word is not a landing


def test_messages_and_emails_show_what_they_say_or_where_they_came_from():
    assert phases.phase_of("💬 השליח בדרך אליך ויגיע בתוך שעה", None) == "truck"
    assert phases.phase_of("💬 חבילתך RR123456785IL שוחררה מהמכס ותימסר לסניף הדואר", None) == "customs"
    assert phases.phase_of("💬 שלום, יש לך הודעה", None) == "message"
    assert phases.phase_of("✉ Your order has been confirmed", None) == "label"
    assert phases.phase_of("✉ Email update", None) == "email"
    assert phases.phase_of("✉ Your package was delivered", S.DELIVERED) == "home"


def test_the_package_page_gets_a_phase_for_every_step():
    pkg, _ = tracker.add_package("LP00700000000777", title="Lamp")
    with db.tx() as c:
        c.execute("INSERT INTO events(package_id, time, description, location, status, carrier) VALUES(?,?,?,?,?,?)",
                  (pkg["id"], db.now_iso(), "Arrived at sorting center", "Guangzhou, CN", S.IN_TRANSIT, "Test Post"))
    events = tracker.get_package(pkg["id"])["events"]
    assert events and all(e["phase"] in phases.ALL for e in events)
    assert events[0]["phase"] == "warehouse"


KINDS = [
    (S.IN_TRANSIT, "Arrived at sorting center", "warehouse_in"),
    (S.IN_TRANSIT, "Departed from sorting center", "warehouse_out"),
    (S.IN_TRANSIT, "Processed at facility", "warehouse"),
    (S.IN_TRANSIT, "Departed from origin country", "plane_out"),
    (S.IN_TRANSIT, "Arrived at destination country", "plane_in"),
    (S.IN_TRANSIT, "Flight departed", "plane"),
    (S.CUSTOMS, "Customs clearance in progress", "customs"),
    (S.IN_TRANSIT, "Released from customs, handed to local carrier", "customs_done"),
    (S.OUT_FOR_DELIVERY, "Out for delivery with the courier", "out_for_delivery"),
    (S.IN_TRANSIT, "Loaded onto delivery vehicle", "out_for_delivery"),
    (S.IN_TRANSIT, "In transit", "transit"),
    (S.IN_TRANSIT, "Your order has shipped", "transit"),
    (S.IN_TRANSIT, "Shipment update", "other"),                         # words we do not know keep no name
    (S.IN_TRANSIT, "Zustellung an Paketshop nicht möglich", "other"),
    (S.READY_FOR_PICKUP, "Arrived at pickup point: locker near you", "pickup_point"),
    (S.DELIVERED, "Collected from pickup point", "home"),
    (None, "Something unknown", "other"),
    # Hebrew
    (S.IN_TRANSIT, "החבילה הגיעה למרכז המיון", "warehouse_in"),
    (S.IN_TRANSIT, "החבילה יצאה ממרכז המיון", "warehouse_out"),
    (S.IN_TRANSIT, "החבילה הגיעה לישראל", "plane_in"),
    (S.IN_TRANSIT, "החבילה שוחררה מהמכס", "customs_done"),
    # from the phone and from email
    (None, "💬 חבילתך RR000000000IL שוחררה מהמכס ותימסר לסניף הדואר", "customs_done"),
    (None, "💬 שלום, יש לך הודעה", "message"),
    (S.IN_TRANSIT, "✉ ההזמנה נשלחה ומספר המעקב מוכן (מזהה הזמנה: #PO-000-00000000000000042)", "transit"),
    (None, "✉ Email update", "email"),
]


def test_a_step_is_told_exactly_enough_to_be_named():
    for status, text, want in KINDS:
        kind = phases.kind_of(text, status)
        assert kind == want, text
        assert kind in phases.KINDS
        assert phases.phase_of_kind(kind, status) in phases.ALL


def test_words_we_do_not_know_are_not_given_a_name_but_still_get_an_icon():
    assert phases.kind_of("Shipment update", S.IN_TRANSIT) == "other"
    assert phases.phase_of("Shipment update", S.IN_TRANSIT) == "truck"
    assert phases.phase_of("Shipment update", None) == "other"


def test_every_kind_of_step_has_a_name_in_every_language():
    # the app names a kind with a status's name (the list below is in web/app.js) or with "ev_<kind>"
    listed = re.search(r"const KIND_KEY = \{(.*?)\};", (WEB / "app.js").read_text(encoding="utf-8"), re.S)
    named_by_status = dict(re.findall(r'(\w+): "(\w+)"', listed.group(1)))
    assert named_by_status, "KIND_KEY was not found in web/app.js"
    for locale in sorted((WEB / "locales").glob("*.json")):
        words = json.loads(locale.read_text(encoding="utf-8"))
        for kind in phases.KINDS:
            if kind != phases.OTHER:
                key = named_by_status.get(kind, "ev_" + kind)
                assert words.get(key), f"{locale.name} has no name for the step '{kind}' ({key})"


def test_a_card_is_told_what_kind_its_latest_step_is():
    pkg, _ = tracker.add_package("LP00700000000888", title="Kettle")
    quiet = next(p for p in tracker.list_packages() if p["id"] == pkg["id"])
    assert quiet["last_kind"] is None          # nothing has happened yet
    with db.tx() as c:
        c.execute("UPDATE packages SET status = ?, last_event = ? WHERE id = ?",
                  (S.IN_TRANSIT, "Arrived at destination country", pkg["id"]))
    listed = next(p for p in tracker.list_packages() if p["id"] == pkg["id"])
    assert listed["last_kind"] == "plane_in"
    assert tracker.get_package(pkg["id"])["last_kind"] == "plane_in"
