import os
import tempfile

os.environ.setdefault("PARCELHUB_DATA", tempfile.mkdtemp())

from server import db, email_tracking, phases, settings, tracker  # noqa: E402
from server import statuses as S  # noqa: E402
from server.detect import find_tracking_numbers  # noqa: E402

CONFIRM = ("אישור הזמנת ה Temu שלך (#PO-097-12345678901234567)",
           "תודה על ההזמנה. מזהה הזמנה: PO-097-12345678901234567", "2026-12-01T10:00:00+00:00")
SHIPPED = ("ההזמנה נשלחה ומספר המעקב של Gaash מוכן (מזהה הזמנה: #PO-097-12345678901234567)",
           "ההזמנה שלך נשלחה ומספר המעקב מוכן. מספר המעקב של Gaash הינו TMU123456789. "
           "מזהה הזמנה: PO-097-12345678901234567", "2026-12-03T08:00:00+00:00")
OUT = ("החבילה שלך יצאה למסירה", "שלום, החבילה TMU123456789 יצאה למסירה והשליח בדרך אליך היום.",
       "2026-12-09T06:30:00+00:00")
AD = ("פרסומת | משלוח חינם על 3 פריטים", "קופון מבצע", "2026-12-05T08:00:00+00:00")
FOOD = ("הזמנה חדשה מס' 40718", "תודה על ההזמנה במסעדה", "2026-12-06T18:00:00+00:00")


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


def test_handed_to_a_carrier_is_on_the_way_and_not_delivered():
    read = lambda text: email_tracking.classify("", text)
    # One Hebrew word says "was delivered" and "was handed to". With a carrier after it the parcel has just set out.
    for said in ("ההזמנה נמסרה לחברת המשלוחים ותגיע בימים הקרובים", "החבילה נמסרה לשליח", "החבילה נמסרה לידי חברת השילוח",
                 "החבילה נמסרה לדואר", "ההזמנה נמסרה להפצה",
                 "Your parcel was collected by the courier", "Your order has been collected by our carrier"):
        assert read(said) == S.IN_TRANSIT, said
        assert email_tracking.classify(said, "") == S.IN_TRANSIT, said          # as an email's subject, too
    for said in ("החבילה נמסרה", "ההזמנה נמסרה בהצלחה", "החבילה נמסרה לך", "החבילה נמסרה לשכן בדירה 4", "ההזמנה נמסרה ללקוח",
                 "Your parcel was collected", "Collected by you at the parcel shop", "Your order has been delivered"):
        assert read(said) == S.DELIVERED, said
    assert read("החבילה לא נמסרה") == S.EXCEPTION


def test_going_out_for_delivery_in_the_present_tense_and_delivered_to_you():
    read = lambda text: email_tracking.classify("", text)
    # A shop writes "your order is going out for delivery" in the present tense. The past was known, the present was not.
    for said in ("ההזמנה מ-Lamp House יוצאת למסירה היום (LH-7391-0092)", "הפריטים ארוזים והחבילה יוצאת לחלוקה", "המשלוח יוצא למסירה"):
        assert read(said) == S.OUT_FOR_DELIVERY, said
        assert email_tracking.classify(said, "") == S.OUT_FOR_DELIVERY, said        # as an email's subject, too
    assert read("ההזמנה יצאה למסירה") == S.OUT_FOR_DELIVERY                         # the past, as before
    assert read("הפריט יוצא למשלוח מהמחסן") == S.IN_TRANSIT and read("ההזמנה יצאה למשלוח") == S.IN_TRANSIT
    # A subject that says "for delivery" and a first line that says "for shipping": the nearer stage is the news.
    assert email_tracking.classify("עדכון: ההזמנה יוצאת למסירה", "שלום דנה, הפריט יוצא למשלוח אליך.") == S.OUT_FOR_DELIVERY
    # After "when" the present tense is a promise for later, not news.
    assert read("נעדכן אותך כשהחבילה יוצאת למסירה") is None
    assert read("הזמנה 73910092 התקבלה ואושרה. נעדכן אותך כשהחבילה יוצאת למסירה") == S.PENDING

    # "Your parcel was delivered", as it is written to a buyer.
    for said in ("החבילה שלך נמסרה", "ההזמנה שלכם נמסרה", "הזמנת Lamp-House שלך נמסרה (LH-7391-0092)",
                 "הזמנת ה-Lamp שלך נמסרה", "החבילה נמסרה", "החבילה שלך נמסרה לשכן בדירה 4"):
        assert read(said) == S.DELIVERED, said
    assert read("החבילה שלך נמסרה לשליח") == S.IN_TRANSIT          # handed to the courier
    # Left at a pickup place, it waits there. It is not in the buyer's hands, and the tracking must not end.
    for said in ("החבילה שלך נמסרה ללוקר 12 ברחוב הדקל", "החבילה נמסרה לנקודת האיסוף", "ההזמנה שלך נמסרה לסניף הדואר"):
        assert read(said) == S.READY_FOR_PICKUP, said
        assert email_tracking._update_status(said) == S.READY_FOR_PICKUP, said      # as a line in a list of updates
    assert read("החבילה שלך נמסרת היום") is None                    # is being handed over: not yet
    assert read("החבילה שלך לא נמסרה") == S.EXCEPTION


def test_a_courier_reports_that_the_delivery_was_done():
    read = lambda text: email_tracking.classify("", text)
    # A courier company's system writes of the job, not of the parcel: "the courier reported the delivery as done".
    for said in ("לקוח יקר, השליח דיווח על ביצוע המסירה של חבילתך", "שליחה דיווחה ביצוע שליחות 7391009801 מ-Lamp House",
                 "השליחות בוצעה. תודה שבחרת בנו", "המסירה בוצעה בהצלחה"):
        assert read(said) == S.DELIVERED, said
    for said in ("המסירה לא בוצעה: לא היה מענה בכתובת", "השליחות לא בוצעה"):
        assert read(said) == S.EXCEPTION, said
    # What will be, and what is only planned, is no news.
    for said in ("נעדכן אותך עם ביצוע השליחות", "לאחר ביצוע המסירה יישלח אליך סקר קצר", "שליח יצור איתך קשר לתיאום השליחות",
                 "השליח עדיין לא דיווח על ביצוע המסירה"):
        assert read(said) is None, said
    assert read("החבילה יוצאת למסירה, והשליח ידווח עם ביצוע המסירה") == S.OUT_FOR_DELIVERY


def test_a_tracking_site_that_knows_nothing_does_not_undo_what_was_told():
    from server import inbox
    from server.providers.base import TrackResult
    pkg, _ = tracker.add_package("LP00700000003093", title="Lamp")
    pid = pkg["id"]
    now = lambda: db.one("SELECT * FROM packages WHERE id = ?", (pid,))
    asked = lambda: tracker._apply(now(), TrackResult(status=S.NOT_FOUND), "a made-up site")       # "no information about this number"
    email_tracking.handle_email(subject="ההזמנה נשלחה אליך", text="ההזמנה נשלחה אליך\nמספר מעקב LP00700000003093",
                                when="2026-12-08T09:00:00+00:00", store="Lamp House", package_ids=[pid])
    asked()
    assert now()["status"] == S.IN_TRANSIT

    # A message with no words that are known becomes the newest step. It has no status of its own.
    said = inbox.handle(source="sms", app=None, sender="LampPost", text="שלום, השליח של חבילה LP00700000003093 יתקשר לתאם איתך",
                        when="2026-12-12T08:00:00+00:00")
    assert said["result"] == "step" and tracker.get_package(pid)["events"][0]["status"] is None
    with db.tx() as c:
        c.execute("UPDATE packages SET unseen_change = 0 WHERE id = ?", (pid,))
    asked()
    assert now()["status"] == S.IN_TRANSIT          # it fell back to "no information yet" here
    assert now()["unseen_change"] == 0              # and nothing changed, so the card is not marked as new

    # A package that an earlier version left at "no information yet" is put right the next time it is looked at.
    with db.tx() as c:
        c.execute("UPDATE packages SET status = ? WHERE id = ?", (S.NOT_FOUND, pid))
    asked()
    assert now()["status"] == S.IN_TRANSIT

    # A package nobody has told of, and a site that knows nothing: "no information yet", as before.
    other, _ = tracker.add_package("LP00700000003094", title="Lamp")
    tracker._apply(db.one("SELECT * FROM packages WHERE id = ?", (other["id"],)), TrackResult(status=S.NOT_FOUND), "a made-up site")
    assert db.one("SELECT status FROM packages WHERE id = ?", (other["id"],))["status"] == S.NOT_FOUND


def test_journey_from_emails_same_scan():
    scan(CONFIRM, SHIPPED, AD, FOOD)
    p = db.one("SELECT * FROM packages WHERE tracking_number = 'TMU123456789'")
    assert p["order_ref"] == "PO-097-12345678901234567"
    ev = tracker.get_package(p["id"])["events"]
    assert [e["status"] for e in ev] == [S.IN_TRANSIT, S.PENDING]  # shipped, then the order confirmation
    assert p["status"] == S.IN_TRANSIT
    # the food order and the ad created nothing
    assert db.one("SELECT COUNT(*) n FROM packages WHERE title LIKE '%40718%' OR title LIKE '%פרסומת%'")["n"] == 0


def test_days_are_counted_from_the_first_email_about_the_order():
    # The "shipped" email of 3 December added the package; the order was confirmed on the 1st.
    pid = db.one("SELECT id FROM packages WHERE tracking_number = 'TMU123456789'")["id"]

    def order_date(stored):
        with db.tx() as c:
            c.execute("UPDATE packages SET order_date = ? WHERE id = ?", (stored, pid))
        return tracker.get_package(pid)["order_date"]

    assert order_date("2026-12-03") == "2026-12-01"
    assert order_date("2026-11-28") == "2026-11-28"   # an earlier date that is already known stays
    assert order_date(None) == "2026-12-01"


def test_later_email_updates_status_and_is_idempotent():
    scan(OUT)
    scan(OUT)  # scanning the same email again adds nothing
    p = db.one("SELECT * FROM packages WHERE tracking_number = 'TMU123456789'")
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


# ---------- an email that lists tracking updates (Temu's "shipping status updated") ----------
# Made-up copies of the real wording: the name, the address and the numbers are invented.

ORDER2, TRACK2 = "PO-097-22345678901234567", "TMU223456789"
_BOILERPLATE = ("-----\nTemu\n-----\n\nTo properly view the full message content, please open this email in a high version mail client "
                "or browser.\n\nVisit this website to see our recommended products: https://app.temu.com/landing.html\n\nUnsubscribe\n"
                "https://www.temu.com/unsubscribe.html\n\nTerms & Conditions\nhttps://www.temu.com/terms-of-use.html\n-----  ")
_TAIL = ('   יש ללחוץ על "מעקב אחר ההזמנה" לקבלת מידע מעקב נוסף.   מעקב אחר הזמנתך   מידע אודות החבילה   קבלת קרדיט בסך ₪20.00 תוך 48 שעות '
         "אם ימסר לאחר 21 בדצמבר. הרחוב 1, 2, עיר, מחוז 1234567, ישראל תזכורת נגד הונאות: Temu אינה מבקשת מלקוחות עמלות נוספות באמצעות "
         f"הודעות טקסט או אימייל. מזהה הזמנה: {ORDER2}")


def _status_mail(newest: str, sent: str, lines: str):
    subject = f"סטטוס המשלוח של הזמנת Temu שלך עודכן ב-\u200f{newest}\u200f (#{ORDER2})"
    return subject, _BOILERPLATE + "היי ישראל ישראלי, להלן עדכוני המעקב האחרונים של החבילה שלך: " + lines + _TAIL, sent


CONFIRM2 = (f"אישור הזמנת ה Temu שלך (#{ORDER2})", f"תודה על ההזמנה. מזהה הזמנה: {ORDER2}", "2026-12-01T10:00:00+00:00")
SHIPPED2 = (f"ההזמנה נשלחה ומספר המעקב של Gaash מוכן (מזהה הזמנה: #{ORDER2})",
            f"ההזמנה שלך נשלחה ומספר המעקב מוכן. מספר המעקב של Gaash הינו {TRACK2}. מזהה הזמנה: {ORDER2}", "2026-12-03T08:00:00+00:00")
AIRPORT = _status_mail("8 בדצמבר 2026 15:20", "2026-12-08T13:59:31+00:00",
                       "החבילה המריאה משדה התעופה במדינת המוצא העדכני ביותר 8 בדצמבר 2026 15:20 טעינת הובלה אווירית 7 בדצמבר 2026 1:00 "
                       "החבילה הגיעה אל שדה התעופה,ממתינה לטיסה 7 בדצמבר 2026 0:00")
LANDED = _status_mail("9 בדצמבר 2026 2:15", "2026-12-09T03:03:45+00:00",
                      "נשלחה הודעה לחברת שחרור ממכס לאיסוף החבילה העדכני ביותר TLV 9 בדצמבר 2026 2:15 החבילה הגיעה אל מדינת היעד "
                      "9 בדצמבר 2026 1:15 החבילה המריאה משדה התעופה במדינת המוצא 8 בדצמבר 2026 15:20")
CLEARED = _status_mail("9 בדצמבר 2026 23:29", "2026-12-09T23:55:38+00:00",
                       "שחרור ממכס - יבוא הושלם בהצלחה העדכני ביותר 9 בדצמבר 2026 23:29 בבדיקה במכס 9 בדצמבר 2026 23:26 "
                       "נשלחה הודעה לחברת שחרור ממכס לאיסוף החבילה TLV 9 בדצמבר 2026 2:15")
HANDED = _status_mail("10 בדצמבר 2026 0:31", "2026-12-10T01:14:32+00:00",
                      "החבילה הועברה מהמכס אל חברת השליחויות העדכני ביותר \u200f10 בדצמבר 2026 0:31\u200f שחרור ממכס - יבוא הושלם בהצלחה "
                      "9 בדצמבר 2026 23:29 בבדיקה במכס 9 בדצמבר 2026 23:26")


def test_a_list_of_tracking_updates_is_read_line_by_line():
    from zoneinfo import ZoneInfo
    got = email_tracking.updates_in(LANDED[1], ZoneInfo("Asia/Jerusalem"))
    assert [(u["time"], u["status"], u["location"], u["text"]) for u in got] == [
        ("2026-12-09T00:15:00+00:00", S.CUSTOMS, "TLV", "נשלחה הודעה לחברת שחרור ממכס לאיסוף החבילה"),   # waiting for the broker: still customs
        ("2026-12-08T23:15:00+00:00", S.IN_TRANSIT, None, "החבילה הגיעה אל מדינת היעד"),
        ("2026-12-08T13:20:00+00:00", S.IN_TRANSIT, None, "החבילה המריאה משדה התעופה במדינת המוצא"),
    ]
    # Out of customs is on the way again, although the words still say "customs".
    assert [u["status"] for u in email_tracking.updates_in(HANDED[1])] == [S.IN_TRANSIT, S.IN_TRANSIT, S.CUSTOMS]
    assert email_tracking.updates_in(HANDED[1])[0]["time"] == "2026-12-10T00:31:00+00:00"       # no zone given: as written
    # What each line is called in the app.
    names = [phases.kind_of("✉ " + u["text"], u["status"]) for mail in (HANDED, LANDED, AIRPORT) for u in email_tracking.updates_in(mail[1])]
    assert names == [phases.PICKUP, phases.CUSTOMS_DONE, phases.CUSTOMS, phases.CUSTOMS, phases.PLANE_IN, phases.PLANE_OUT,
                     phases.PLANE_OUT, phases.PLANE, phases.PLANE]
    # The same layout in English, with a clock of twelve hours.
    en = ("Hi, here are the latest tracking updates for your package: Customs clearance completed Latest Dec 10, 2026 12:31 AM "
          "Arrived in the destination country 9 December 2026 23:15 Package delivered to the carrier 8 Dec 2026, 3:20 PM Track your order")
    assert [(u["time"][:16], u["status"]) for u in email_tracking.updates_in(en)] == [
        ("2026-12-10T00:31", S.IN_TRANSIT), ("2026-12-09T23:15", S.IN_TRANSIT), ("2026-12-08T15:20", S.IN_TRANSIT)]
    # As the words come out of an email's HTML: each on its own line, with link targets in between.
    html = ("להלן עדכוני המעקב האחרונים של\nהחבילה שלך:\n \n https://img.temu.com/icon.png \n בבדיקה במכס\n העדכני ביותר \n\n9 בדצמבר 2026\n23:26\n"
            " https://www.temu.com/track?x=1 \n החבילה הגיעה אל מדינת היעד \n 9 בדצמבר 2026 1:15 \n\n מעקב אחר הזמנתך")
    assert [(u["text"], u["time"][:16]) for u in email_tracking.updates_in(html)] == [
        ("בבדיקה במכס", "2026-12-09T23:26"), ("החבילה הגיעה אל מדינת היעד", "2026-12-09T01:15")]
    # No list, no updates: the email is read as before.
    assert email_tracking.updates_in(SHIPPED2[1]) == [] and email_tracking.updates_in("") == []
    # The rest of such an email (a credit of 20 shekels, "Temu never asks for fees") is not a request to pay.
    from server import payments
    assert not any(payments.is_request(mail[1], exact=True) or payments.is_request(mail[1]) for mail in (HANDED, CLEARED, LANDED, AIRPORT))


def test_temu_status_emails_become_the_journey():
    settings.update({"timezone": "Asia/Jerusalem"})
    try:
        scan(CONFIRM2, SHIPPED2, AIRPORT, LANDED, CLEARED, HANDED)       # newest first, as the Gmail scan goes
        pkg = db.one("SELECT * FROM packages WHERE tracking_number = ?", (TRACK2,))
        steps = db.query("SELECT time, description, status, location FROM events WHERE package_id = ? ORDER BY time DESC", (pkg["id"],))
        assert [e["description"] for e in steps] == [
            "✉ החבילה הועברה מהמכס אל חברת השליחויות",
            "✉ שחרור ממכס - יבוא הושלם בהצלחה",
            "✉ בבדיקה במכס",
            "✉ נשלחה הודעה לחברת שחרור ממכס לאיסוף החבילה",
            "✉ החבילה הגיעה אל מדינת היעד",
            "✉ החבילה המריאה משדה התעופה במדינת המוצא",
            "✉ טעינת הובלה אווירית",
            "✉ החבילה הגיעה אל שדה התעופה,ממתינה לטיסה",
            "✉ " + SHIPPED2[0],
            "✉ " + CONFIRM2[0],
        ]                                                                # each update once, though three emails repeat some
        assert steps[0]["time"] == "2026-12-09T22:31:00+00:00" and steps[3]["location"] == "TLV"   # the reader's clock, not the email's
        # The package follows the newest update: out of customs, on its way.
        assert (pkg["status"], pkg["last_event"], pkg["last_event_time"]) == (S.IN_TRANSIT, steps[0]["description"], steps[0]["time"])
        # It has been through customs: the app's progress line does not go back to "on the way" for that.
        assert tracker.get_package(pkg["id"])["past_customs"] is True
        assert next(p for p in tracker.list_packages() if p["id"] == pkg["id"])["past_customs"] is True
        assert next(p for p in tracker.list_packages() if p["tracking_number"] == "TMU123456789")["past_customs"] is False
        # Reading the same emails again adds nothing.
        before = len(steps)
        scan(AIRPORT, LANDED, CLEARED, HANDED)
        assert db.one("SELECT COUNT(*) AS n FROM events WHERE package_id = ?", (pkg["id"],))["n"] == before

        # A step an earlier version made from the email's subject ("the status was updated") is replaced.
        old = "✉ " + CLEARED[0][:160]
        with db.tx() as c:
            c.execute("INSERT INTO events(package_id, time, description, status, carrier) VALUES(?,?,?,?,?)",
                      (pkg["id"], CLEARED[2], old, S.CUSTOMS, "Email · Temu"))
        email_tracking.handle_email(subject=CLEARED[0], text=CLEARED[0] + "\n" + CLEARED[1], when=CLEARED[2], store="Temu", package_ids=[])
        assert not db.one("SELECT 1 AS x FROM events WHERE package_id = ? AND description = ?", (pkg["id"], old))
        assert db.one("SELECT status FROM packages WHERE id = ?", (pkg["id"],))["status"] == S.IN_TRANSIT

        # What the carrier's own tracking already told, at the same minute, is not told twice.
        with db.tx() as c:
            c.execute("DELETE FROM events WHERE package_id = ? AND description = ?", (pkg["id"], steps[0]["description"]))
            c.execute("INSERT INTO events(package_id, time, description, status, carrier) VALUES(?,?,?,?,?)",
                      (pkg["id"], "2026-12-09T22:31:40+00:00", "Handed over to the local courier", S.IN_TRANSIT, "Gaash"))
        assert email_tracking.handle_email(subject=HANDED[0], text=HANDED[0] + "\n" + HANDED[1], when=HANDED[2], store="Temu", package_ids=[]) == 0
    finally:
        settings.update({"timezone": ""})


# The two emails that follow, once the courier has the parcel. Made-up copies, like the ones above.
ORDER3, TRACK3 = "PO-097-32345678901234567", "TMU323456789"
COLLECTED = _status_mail("11 בדצמבר 2026 2:21", "2026-12-11T01:19:10+00:00",
                         "בתהליך מעבר העדכני ביותר 11 בדצמבר 2026 2:21 חברת השליחויות אספה את החבילה 11 בדצמבר 2026 2:21 "
                         "החבילה הועברה מהמכס אל חברת השליחויות 10 בדצמבר 2026 0:31")
WITH_COURIER = (f"הזמנת ה-Temu שלך הועברה אל Gaash למשלוח (#{ORDER2}).",
                _BOILERPLATE + "היי ישראל ישראלי, החבילה שלך עברה את המכס והיא נמצאת אצל Gaash בדרכה לכתובת המשלוח שלך. "
                "נא לבדוק באופן קבוע את סטטוס החבילה שלך. מידע אודות החבילה הרחוב 1, 2, עיר, מחוז 1234567, ישראל   "
                f"ניתן לצפות בפרטים ב-Gaash {TRACK2}   מסירה: 6-14 ימי עסקים (9 בדצמבר-21)   קבלת קרדיט בסך ₪20.00 תוך 48 שעות "
                f"אם ימסר לאחר 21 בדצמבר. מזהה הזמנה: {ORDER2}", "2026-12-11T01:20:05+00:00")


def test_the_courier_has_the_parcel():
    # An email that says the parcel has passed customs is not a customs step, in Hebrew or in English.
    assert email_tracking.classify(WITH_COURIER[0], WITH_COURIER[1]) == S.IN_TRANSIT
    assert phases.kind_of("✉ " + WITH_COURIER[0], S.IN_TRANSIT) == phases.TRANSIT
    assert email_tracking.classify("Your Temu order was handed to Gaash for delivery",
                                   "Your package has passed customs and is with Gaash, on its way to your address.") == S.IN_TRANSIT
    assert phases.kind_of("The parcel has passed customs") == phases.CUSTOMS_DONE
    # The same words with "not" in front say the opposite.
    for waiting in ("Your package has not passed customs yet", "The parcel hasn't cleared customs", "החבילה טרם עברה את המכס",
                    "החבילה עדיין לא שוחררה מהמכס"):
        assert email_tracking.classify(waiting, "") == S.CUSTOMS, waiting
        assert email_tracking._update_status(waiting) == S.CUSTOMS, waiting
    assert phases.kind_of("החבילה עברה את המכס") == phases.CUSTOMS_DONE
    # Each line of the list: on the way, and what it is called in the app.
    assert [(u["text"], u["status"], phases.kind_of("✉ " + u["text"], u["status"])) for u in email_tracking.updates_in(COLLECTED[1])] == [
        ("בתהליך מעבר", S.IN_TRANSIT, phases.TRANSIT),
        ("חברת השליחויות אספה את החבילה", S.IN_TRANSIT, phases.PICKUP),
        ("החבילה הועברה מהמכס אל חברת השליחויות", S.IN_TRANSIT, phases.PICKUP),
    ]
    # A courier that collects a parcel has not delivered it.
    en = ("Here are the latest tracking updates for your package: The delivery company collected the package Latest Dec 11, 2026 2:21 AM "
          "In customs inspection Dec 9, 2026 11:26 PM Track your order")
    assert [(u["status"], phases.kind_of("✉ " + u["text"], u["status"])) for u in email_tracking.updates_in(en)] == [
        (S.IN_TRANSIT, phases.PICKUP), (S.CUSTOMS, phases.CUSTOMS)]

    swap = lambda mail: tuple(part.replace(ORDER2, ORDER3).replace(TRACK2, TRACK3) for part in mail)     # noqa: E731
    confirm, shipped, handed, collected, with_courier = (swap(m) for m in (CONFIRM2, SHIPPED2, HANDED, COLLECTED, WITH_COURIER))
    settings.update({"timezone": "Asia/Jerusalem"})
    try:
        scan(confirm, shipped)
        pkg = db.one("SELECT * FROM packages WHERE tracking_number = ?", (TRACK3,))
        # As an earlier version left it: each of the three emails one step, and each called "customs".
        with db.tx() as c:
            for mail in (handed, collected, with_courier):
                c.execute("INSERT INTO events(package_id, time, description, status, carrier) VALUES(?,?,?,?,?)",
                          (pkg["id"], mail[2], "✉ " + mail[0][:160], S.CUSTOMS, "Email · Temu"))
        email_tracking.recompute(pkg["id"])
        assert db.one("SELECT status FROM packages WHERE id = ?", (pkg["id"],))["status"] == S.CUSTOMS

        scan(confirm, shipped, handed, collected, with_courier)          # after the update the emails are read again
        steps = db.query("SELECT description, status FROM events WHERE package_id = ? ORDER BY COALESCE(time, '') DESC, id DESC", (pkg["id"],))
        assert [(e["description"], e["status"]) for e in steps] == [
            ("✉ " + with_courier[0], S.IN_TRANSIT),                      # the same step, put right
            ("✉ בתהליך מעבר", S.IN_TRANSIT),                             # of two updates in one minute, the one the email lists first is the newer
            ("✉ חברת השליחויות אספה את החבילה", S.IN_TRANSIT),
            ("✉ החבילה הועברה מהמכס אל חברת השליחויות", S.IN_TRANSIT),
            ("✉ שחרור ממכס - יבוא הושלם בהצלחה", S.IN_TRANSIT),
            ("✉ בבדיקה במכס", S.CUSTOMS),
            ("✉ " + shipped[0], S.IN_TRANSIT),
            ("✉ " + confirm[0], S.PENDING),
        ]
        shown = tracker.get_package(pkg["id"])
        assert (shown["status"], shown["past_customs"], shown["events"][0]["description"]) == (S.IN_TRANSIT, True, "✉ " + with_courier[0])
        # Read once more: nothing is added and nothing changes.
        scan(handed, collected, with_courier)
        assert db.query("SELECT description, status FROM events WHERE package_id = ? ORDER BY COALESCE(time, '') DESC, id DESC",
                        (pkg["id"],)) == steps
    finally:
        settings.update({"timezone": ""})


def test_emails_are_read_again_once_the_time_zone_is_known(monkeypatch):
    import time
    from server import gmail
    from server.detect import DETECTOR_VERSION
    was = db.kv_get("detector_version")
    read = lambda: db.one("SELECT COUNT(*) AS n FROM scanned_emails")["n"]      # noqa: E731
    try:
        # Just updated: an older version read the emails, and the app has not said yet where the reader is.
        db.kv_set("detector_version", DETECTOR_VERSION - 1)
        with db.tx() as c:
            c.execute("INSERT OR REPLACE INTO scanned_emails(message_id, scanned_at) VALUES('<made-up@example>', ?)", (db.now_iso(),))
        settings.update({"timezone": "", "utc_offset": None})
        monkeypatch.setattr(gmail, "_STARTED", time.monotonic())
        assert gmail.reread_due() and not gmail.zone_settled() and not gmail.ready_to_reread()
        assert gmail._start_reread() is False and read() == 1
        # The app opens and tells its zone: now the emails are read again, once.
        settings.update({"timezone": "Asia/Jerusalem", "utc_offset": 120})
        assert gmail.ready_to_reread() and gmail._start_reread() is True and read() == 0
        assert not gmail.reread_due() and gmail._start_reread() is False
        # A computer with no zone data still knows how far the reader's clock is from UTC.
        settings.update({"timezone": "", "utc_offset": 120})
        assert gmail.zone_settled()
        # Nobody opens the app: after the wait the emails are read again anyway.
        db.kv_set("detector_version", DETECTOR_VERSION - 1)
        settings.update({"timezone": "", "utc_offset": None})
        assert not gmail.ready_to_reread()
        monkeypatch.setattr(gmail, "_STARTED", time.monotonic() - gmail.ZONE_WAIT - 1)
        assert gmail.ready_to_reread() and gmail._start_reread() is True
    finally:
        settings.update({"timezone": "", "utc_offset": None})
        db.kv_set("detector_version", was)


def test_the_readers_time_zone():
    from datetime import datetime, timezone
    noon = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    hours = lambda: settings.reader_zone().utcoffset(noon).total_seconds() / 3600     # noqa: E731
    try:
        settings.update({"timezone": "Asia/Jerusalem", "utc_offset": -300, "country": "JP"})
        assert hours() == 2                                              # the zone the app named
        settings.update({"timezone": "No/Such_Zone"})
        assert hours() == -5                                             # else the device's own distance from UTC
        settings.update({"timezone": "", "utc_offset": None})
        assert hours() == 9                                              # else the reader's country, when it keeps one time
        settings.update({"country": "US", "language": "en"})
        assert settings.reader_zone() is not None                        # else this computer's own clock
    finally:
        settings.update({"timezone": "", "utc_offset": None, "country": "", "language": "en"})
