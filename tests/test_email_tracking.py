import os
import tempfile

os.environ.setdefault("PARCELHUB_DATA", tempfile.mkdtemp())

from server import db, email_tracking, tracker  # noqa: E402
from server import statuses as S  # noqa: E402
from server.detect import find_tracking_numbers  # noqa: E402

CONFIRM = ("אישור הזמנת ה Temu שלך (#PO-097-01277879675511374)",
           "תודה על ההזמנה. מזהה הזמנה: PO-097-01277879675511374", "2026-12-01T10:00:00+00:00")
SHIPPED = ("ההזמנה נשלחה ומספר המעקב של Gaash מוכן (מזהה הזמנה: #PO-097-01277879675511374)",
           "ההזמנה שלך נשלחה ומספר המעקב מוכן. מספר המעקב של Gaash הינו TMU012349554. "
           "מזהה הזמנה: PO-097-01277879675511374", "2026-12-03T07:51:56+00:00")
OUT = ("החבילה שלך יצאה למסירה", "שלום, החבילה TMU012349554 יצאה למסירה והשליח בדרך אליך היום.",
       "2026-12-09T06:30:00+00:00")
AD = ("פרסומת | משלוח חינם על 3 פריטים", "קופון מבצע", "2026-12-05T08:00:00+00:00")
FOOD = ("הזמנה חדשה מס' 10763", "תודה על ההזמנה בדייבס בורגרס", "2026-12-06T18:00:00+00:00")


def scan(*emails):
    """Same steps gmail.scan does for each email, newest first."""
    for subject, body, when in sorted(emails, key=lambda e: e[2], reverse=True):
        text = subject + "\n" + body
        ids = [tracker.add_package(n, title=subject[:120], store="Temu", source="gmail")[0]["id"]
               for n in find_tracking_numbers(text)]
        email_tracking.handle_email(subject=subject, text=text, when=when, store="Temu", package_ids=ids)


def test_classify():
    assert email_tracking.classify(*CONFIRM[:2]) == S.PENDING
    assert email_tracking.classify(*SHIPPED[:2]) == S.IN_TRANSIT
    assert email_tracking.classify(*OUT[:2]) == S.OUT_FOR_DELIVERY
    assert email_tracking.classify(*AD[:2]) is None
    assert email_tracking.classify("Your package was delivered", "") == S.DELIVERED
    assert email_tracking.classify("Your parcel is ready for pickup", "") == S.READY_FOR_PICKUP
    assert email_tracking.classify("החבילה ממתינה לאיסוף בלוקר", "") == S.READY_FOR_PICKUP


def test_journey_from_emails_same_scan():
    scan(CONFIRM, SHIPPED, AD, FOOD)
    p = db.one("SELECT * FROM packages WHERE tracking_number = 'TMU012349554'")
    assert p["order_ref"] == "PO-097-01277879675511374"
    ev = tracker.get_package(p["id"])["events"]
    assert [e["status"] for e in ev] == [S.IN_TRANSIT, S.PENDING]  # shipped, then the order confirmation
    assert p["status"] == S.IN_TRANSIT
    # the food order and the ad created nothing
    assert db.one("SELECT COUNT(*) n FROM packages WHERE title LIKE '%10763%' OR title LIKE '%פרסומת%'")["n"] == 0


def test_later_email_updates_status_and_is_idempotent():
    scan(OUT)
    scan(OUT)  # scanning the same email again adds nothing
    p = db.one("SELECT * FROM packages WHERE tracking_number = 'TMU012349554'")
    assert p["status"] == S.OUT_FOR_DELIVERY and "יצאה למסירה" in p["last_event"]
    assert len(tracker.get_package(p["id"])["events"]) == 3


def test_order_email_before_package_waits():
    early = ("Order confirmed #PO-097-99999999999999", "Thanks for your order PO-097-99999999999999",
             "2026-12-02T09:00:00+00:00")
    later = ("Your order has shipped", "Order PO-097-99999999999999 shipped. Tracking number: LP00599999999999",
             "2026-12-04T09:00:00+00:00")
    scan(early)
    scan(later)
    p = db.one("SELECT * FROM packages WHERE tracking_number = 'LP00599999999999'")
    assert [e["status"] for e in tracker.get_package(p["id"])["events"]] == [S.IN_TRANSIT, S.PENDING]
