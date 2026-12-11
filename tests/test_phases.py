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


def _stages(*steps):
    return phases.stages([{"status": status, "description": text} for status, text in steps])


def test_the_journey_is_told_in_the_six_stages_of_the_progress_line():
    # the demo's journey: shipped, the way, the destination's customs, near, delivered
    assert _stages(*[(status, text) for status, text, _ in STEPS[:10]]) == [1, 2, 2, 2, 2, 3, 3, 4, 4, 5]
    # a shop's own emails: ordered, on the way, customs, and near once the courier has the parcel
    assert _stages(
        (S.PENDING, "✉ אישור הזמנת ה Temu שלך"), (S.IN_TRANSIT, "✉ ההזמנה נשלחה ומספר המעקב מוכן"),
        (S.IN_TRANSIT, "✉ החבילה הגיעה אל שדה התעופה,ממתינה לטיסה"), (S.IN_TRANSIT, "✉ החבילה המריאה משדה התעופה במדינת המוצא"),
        (S.IN_TRANSIT, "✉ החבילה הגיעה אל מדינת היעד"), (S.CUSTOMS, "✉ בבדיקה במכס"),
        (S.IN_TRANSIT, "✉ שחרור ממכס - יבוא הושלם בהצלחה"), (S.IN_TRANSIT, "✉ החבילה הועברה מהמכס אל חברת השליחויות"),
        (S.IN_TRANSIT, "✉ חברת השליחויות אספה את החבילה"), (S.IN_TRANSIT, "✉ בתהליך מעבר"),
    ) == [0, 2, 2, 2, 2, 3, 3, 4, 4, 4]
    # inside one country: no customs, so "near" begins with the courier's van
    assert _stages((S.INFO_RECEIVED, "Label created"), (S.IN_TRANSIT, "Parcel picked up by carrier"), (S.IN_TRANSIT, "Arrived at sorting center"),
                   (S.OUT_FOR_DELIVERY, "Out for delivery"), (S.DELIVERED, "Delivered")) == [1, 2, 2, 4, 5]
    assert phases.stages([]) == []


def test_customs_of_the_country_a_parcel_leaves_are_part_of_the_way():
    assert _stages(
        (S.INFO_RECEIVED, "Shipment information received"), (S.IN_TRANSIT, "Parcel picked up by carrier"),
        (S.CUSTOMS, "Export customs clearance complete"), (S.IN_TRANSIT, "Hand over to airline"),
        (S.IN_TRANSIT, "Departed from origin country"), (S.IN_TRANSIT, "Arrived at destination country"),
        (S.CUSTOMS, "Import customs clearance started"), (S.IN_TRANSIT, "Customs clearance completed"),
        (S.IN_TRANSIT, "Arrived at sorting center"), (S.OUT_FOR_DELIVERY, "Out for delivery"), (S.DELIVERED, "Delivered"),
    ) == [1, 2, 2, 2, 2, 2, 3, 3, 4, 4, 5]
    # No word says whose customs they were: the flight that comes after them does.
    before_the_flight = [(S.IN_TRANSIT, "Parcel picked up by carrier"), (S.IN_TRANSIT, "Customs clearance completed")]
    assert _stages(*before_the_flight, (S.IN_TRANSIT, "Flight departed"), (S.IN_TRANSIT, "Arrived at destination country")) == [2, 2, 2, 2]
    # Until that flight is told, they are taken for the destination's.
    assert _stages(*before_the_flight) == [2, 3]
    # In the reader's own words too.
    assert _stages((S.IN_TRANSIT, "✉ החבילה שוחררה מהמכס במדינת המוצא"), (S.IN_TRANSIT, "✉ בתהליך מעבר")) == [2, 2]


def test_a_step_that_says_nothing_about_place_stays_in_its_chapter():
    asks = "💬 DHL: Für Ihre Sendung sind Einfuhrabgaben in Höhe von 14,28 € fällig. Bitte zahlen Sie online."
    assert phases.kind_of(asks) == phases.PAYMENT
    # Between two steps it stays where the parcel was. Before every other step it goes with the first of them.
    assert _stages((None, asks), (S.INFO_RECEIVED, "Shipping label created"), (S.IN_TRANSIT, "Arrived at sorting center"),
                   (S.EXCEPTION, "Delivery attempt failed"), (None, phases.PAID_MARK), (None, asks)) == [1, 1, 2, 2, 2, 2]
    assert _stages((None, asks)) == [0]


def test_how_far_a_package_is():
    by_status = [phases.progress(s) for s in (S.PENDING, S.NOT_FOUND, S.INFO_RECEIVED, S.IN_TRANSIT, S.CUSTOMS,
                                              S.OUT_FOR_DELIVERY, S.READY_FOR_PICKUP, S.DELIVERED)]
    assert by_status == [0, 0, 1, 2, 3, 4, 4, 5]
    assert phases.progress(S.IN_TRANSIT, phases.NEAR) == 4          # out of the destination's customs: near, not "customs"
    assert phases.progress(S.IN_TRANSIT, phases.AT_CUSTOMS) == 3    # released, and nothing has been told since
    assert phases.progress(S.IN_TRANSIT, phases.SHIPPED) == 2
    assert phases.progress(S.EXCEPTION, phases.NEAR) == 4 and phases.progress(S.EXPIRED) == 2
    assert phases.progress(S.DELIVERED, phases.ON_THE_WAY) == 5 and phases.progress(S.CUSTOMS, phases.NEAR) == 3


def _journey(number, steps, country=None):
    pkg, _ = tracker.add_package(number, title="Lamp")
    with db.tx() as c:
        if country:     # a parcel that is sent and received in one country
            c.execute("UPDATE packages SET origin_country = ?, dest_country = ? WHERE id = ?", (country, country, pkg["id"]))
        for hour, (status, text) in enumerate(steps):
            c.execute("INSERT INTO events(package_id, time, description, status, carrier) VALUES(?,?,?,?,?)",
                      (pkg["id"], f"2026-12-01T{hour:02d}:00:00+00:00", text, status, "Made-up Post"))
        c.execute("UPDATE packages SET status = ?, last_event = ?, last_event_time = ? WHERE id = ?",
                  (steps[-1][0], steps[-1][1], f"2026-12-01T{len(steps) - 1:02d}:00:00+00:00", pkg["id"]))
    page = tracker.get_package(pkg["id"])
    card = next(p for p in tracker.list_packages() if p["id"] == pkg["id"])
    return page, card


def test_the_card_and_the_page_agree_on_how_far_a_package_is():
    way = [(S.IN_TRANSIT, "Departed from origin country"), (S.IN_TRANSIT, "Arrived at destination country")]
    # Out of the destination's customs and with the local carrier: near, on the page and on the card.
    page, card = _journey("LP00700000000991", way + [(S.CUSTOMS, "Customs clearance in progress"),
                                                     (S.IN_TRANSIT, "Released from customs, handed to local carrier"),
                                                     (S.IN_TRANSIT, "Arrived at sorting center")])
    assert page["stage"] == card["stage"] == phases.NEAR and page["status"] == S.IN_TRANSIT
    assert [e["stage"] for e in page["events"]] == [4, 3, 3, 2, 2]      # newest first, as the page shows them
    # Released, and nothing told since: still at the end of the customs stage.
    page, card = _journey("LP00700000000992", way + [(S.CUSTOMS, "Customs clearance in progress"), (S.IN_TRANSIT, "Released from customs")])
    assert page["stage"] == card["stage"] == phases.AT_CUSTOMS
    # Customs of the country it left: on the way.
    page, card = _journey("LP00700000000993", [(S.IN_TRANSIT, "Parcel picked up by carrier"), (S.IN_TRANSIT, "Export customs clearance complete")])
    assert page["stage"] == card["stage"] == phases.ON_THE_WAY
    # A package nothing was told about yet.
    page, card = _journey("LP00700000000994", [(S.PENDING, "✉ Your order is confirmed")])
    assert page["stage"] == card["stage"] == phases.ORDERED


def test_a_card_reads_the_steps_the_way_the_page_does():
    """Some carriers never say "in customs", only that the parcel was released. The card then has to read the
    steps as the page does, or the two tell different stories about one parcel."""
    way = [(S.IN_TRANSIT, "Departed from origin country"), (S.IN_TRANSIT, "Arrived at destination country")]
    page, card = _journey("LP00700000000995", way + [(S.IN_TRANSIT, "Released from customs"), (S.IN_TRANSIT, "Arrived at sorting center")])
    assert page["stage"] == card["stage"] == phases.NEAR
    assert page["past_customs"] is True and card["past_customs"] is True
    # The same, told in Hebrew.
    page, card = _journey("LP00700000000996", [(S.IN_TRANSIT, "המשלוח המריא לישראל"), (S.IN_TRANSIT, "החבילה שוחררה מהמכס"),
                                               (S.IN_TRANSIT, "החבילה הגיעה למרכז המיון")])
    assert page["stage"] == card["stage"] == phases.NEAR
    # Customs that only the words of a step tell of, and a problem after the release.
    page, card = _journey("LP00700000000997", way + [(S.IN_TRANSIT, "Held at customs"), (S.IN_TRANSIT, "Arrived at sorting center")])
    assert page["stage"] == card["stage"] == phases.NEAR
    page, card = _journey("LP00700000000998", way + [(S.IN_TRANSIT, "Released from customs"), (S.EXCEPTION, "Delivery attempt failed")])
    assert page["stage"] == card["stage"] == phases.AT_CUSTOMS
    # Sent and received in one country, and yet a step tells of customs: six stages on the page and on the card.
    page, card = _journey("LP00700000000999", [(S.IN_TRANSIT, "Parcel picked up by carrier"), (S.IN_TRANSIT, "Released from customs"),
                                               (S.IN_TRANSIT, "Arrived at sorting center")], country="IL")
    assert page["domestic"] is False and card["domestic"] is False
    assert page["past_customs"] is True and card["past_customs"] is True
    # ...and without such a step it has five.
    page, card = _journey("LP00700000001000", [(S.IN_TRANSIT, "Parcel picked up by carrier"), (S.IN_TRANSIT, "Arrived at sorting center")], country="IL")
    assert page["domestic"] is True and card["domestic"] is True
