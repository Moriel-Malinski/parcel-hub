"""An email that also comes as a notification of the phone's email app, and sentences that only promise news.

The shops, numbers, addresses and sentences here were made up for these tests.
"""
import os
import tempfile
import time

os.environ.setdefault("PARCELHUB_DATA", tempfile.mkdtemp())

import pytest  # noqa: E402

from server import db, email_tracking, gmail, inbox, phases, settings, tracker  # noqa: E402
from server import statuses as S  # noqa: E402

SHOP = "Lamp House <orders@lamp-house-example.co.il>"
ME = "dana@mail-example.com"
GMAIL_APP = "com.google.android.gm"
_minute = [0]


def _now() -> str:
    _minute[0] += 1
    return f"2026-12-11T12:{_minute[0] % 60:02d}:{_minute[0] // 60:02d}+00:00"


def email(subject: str, body: str, sender: str = SHOP) -> tuple[list[int], bool, int]:
    """The mailbox is read and this email is in it (gmail.scan calls the same function for every email)."""
    when = _now()
    return gmail.take(subject, subject + "\n" + body, sender, when, when[:10], ME)


def notification(sender: str, text: str, app: str = GMAIL_APP) -> dict:
    """The phone passes on a notification of an app."""
    return inbox.handle(source="notification", app=app, sender=sender, text=text, when=_now())


def order(number: str) -> dict:
    return next(tracker.get_package(p["id"]) for p in tracker.list_packages(include_archived=True) if p["order_ref"] == number)


@pytest.fixture
def mailbox(monkeypatch):
    """ParcelHub reads the reader's mailbox itself. Counts how often the phone made it read at once."""
    asked = []
    monkeypatch.setattr(gmail, "scan_soon", lambda: asked.append(1))
    monkeypatch.setattr("server.orders.is_fresh", lambda when, now=None: True)
    settings.update({"gmail_address": ME, "gmail_app_password": "made up for a test", "gmail_auto_scan": True, "country": "IL"})
    try:
        yield asked
    finally:
        settings.update({"gmail_address": "", "gmail_app_password": "", "gmail_auto_scan": True, "country": ""})


def test_a_promise_of_news_is_not_news():
    read = lambda text: email_tracking.classify("", text)
    # "A notice will be sent to you soon" is the Hebrew future: nothing was sent, and it is a notice, not the parcel.
    # And "by delivery or by pickup" names the ways of getting an order, not where the parcel is.
    assert read("תודה שקנית אצלנו! הזמנה 73910081 התקבלה ואושרה. הודעה על מועד ההגעה תישלח אליך בקרוב, "
                "במשלוח לבית או באיסוף מהחנות.") == S.PENDING
    assert read("הזמנתך התקבלה. מועד האספקה במשלוח עד הבית: שלושה ימי עסקים") == S.PENDING
    assert read("אפשר לבחור: במשלוח או באיסוף עצמי") is None
    assert read("הזמנה 73910081 אושרה. עדכון יישלח כשההזמנה תצא מהמחסן") == S.PENDING
    # Direction marks, which nobody sees, stand between the words of a Hebrew text beside a number: the same reading.
    assert read("תודה שקנית אצלנו! הזמנה \u200f73910081\u200f התקבלה ואושרה. הודעה על מועד ההגעה תישלח\u200f אליך בקרוב, "
                "במשלוח\u200f \u200fאו באיסוף מהחנות.") == S.PENDING
    assert read("החבילה נמסרה\u200f \u200fלשליח") == S.IN_TRANSIT
    # News of a parcel is still news.
    assert read("ההזמנה שלך במשלוח ותגיע בימים הקרובים") == S.IN_TRANSIT
    assert read("החבילה במשלוח אליך") == S.IN_TRANSIT
    assert read("הזמנה 73910081 נשלחה אליך היום") == S.IN_TRANSIT
    assert read("ההזמנה נשלחה. עדכון נוסף יישלח כשתהיה קרובה אליך") == S.IN_TRANSIT      # the promise comes after the news
    assert read("Your order is confirmed. We will send an update when it has shipped.") == S.PENDING
    assert read("Your order has shipped") == S.IN_TRANSIT


def test_an_order_stays_ordered_when_the_shop_only_promises_an_update(mailbox):
    assert email("קבלה על הזמנה מספר 73910082", "הקבלה על הזמנה מספר 73910082 מצורפת.")[1]
    said = inbox.handle(source="sms", app=None, sender="LampHouse", when=_now(),
                        text="תודה שקנית אצלנו! הזמנה 73910082 אושרה. הודעה על מועד ההגעה תישלח אליך בקרוב, במשלוח לבית או באיסוף מהחנות.")
    assert said["result"] == "step"
    mine = order("73910082")
    assert mine["status"] == S.PENDING and mine["stage"] == phases.ORDERED and mine["domestic"] is True


def test_the_email_counts_and_not_its_notification(mailbox):
    # The shop's confirmation is read from the mailbox: an order.
    assert email("קבלה על הזמנה מספר 73910083", "הקבלה על הזמנה מספר 73910083 מצורפת.")[1]
    assert len(order("73910083")["events"]) == 1
    # Its notification reaches the phone's helper later (the reader turned "all apps" on in the evening): no second copy.
    late = notification("Lamp House", "קבלה על הזמנה מספר 73910083 שלום דנה, הקבלה על הזמנה מספר 73910083 מצורפת. בברכה")
    assert late["result"] == "email" and len(order("73910083")["events"]) == 1

    # A new email, and its notification comes first: it tells at once, and the mailbox is made to read now.
    asked = len(mailbox)
    first = notification("Lamp House", "הזמנה 73910083 נשלחה אליך שלום דנה, ההזמנה נמסרה לחברת המשלוחים ותגיע בימים הקרובים")
    assert first["result"] == "step" and len(mailbox) == asked + 1
    told = order("73910083")
    assert told["status"] == S.IN_TRANSIT and [e["carrier"] for e in told["events"]][0] == "Gmail · Lamp House"
    # The mailbox is read: the email is the step now, and the notification's step is gone.
    assert email("הזמנה 73910083 נשלחה אליך", "שלום דנה, ההזמנה נמסרה לחברת המשלוחים ותגיע בימים הקרובים. מספר הזמנה 73910083")[2] == 1
    told = order("73910083")
    assert [e["description"][0] for e in told["events"]] == ["✉", "✉"] and told["status"] == S.IN_TRANSIT


def test_the_readers_own_digest_of_his_mail_is_no_step(mailbox):
    assert email("קבלה על הזמנה מספר 73910088", "הקבלה על הזמנה מספר 73910088 מצורפת.")[1]
    # A digest of the day's mail, which the reader's own script sends him, quotes the shop's subject. On the phone
    # its notification says "from me", and it names an order that is here: until the mailbox is read it is a step.
    digest = "הדואר של היום: 12 הודעות Lamp House (orders@lamp-house-example.co.il) קבלה על הזמנה מספר 73910088 לצפייה ←"
    assert notification("me", "סיכום הדואר היומי " + digest)["result"] == "step"
    assert len(order("73910088")["events"]) == 2
    # The mailbox is read. His own email starts nothing and is no step, and the step of its notification goes.
    assert email("סיכום הדואר היומי", digest, sender=f"Dana <{ME}>") == ([], False, 0)
    mine = order("73910088")
    assert [e["description"][0] for e in mine["events"]] == ["✉"] and mine["status"] == S.PENDING
    assert notification("me", "סיכום הדואר היומי " + digest)["result"] == "email"         # shown once more by the phone: nothing

    # A wrong step of the digest had moved the order on (an earlier version read "an update will be sent" as
    # "on the way"). When that step goes, the order says again what its other steps say.
    pid = mine["id"]
    with db.tx() as c:
        c.execute("INSERT INTO events(package_id, time, description, status, carrier) VALUES(?,?,?,?,?)",
                  (pid, "2026-12-12T05:23:00+00:00", "💬 סיכום הדואר של אתמול " + digest, S.IN_TRANSIT, "Message · me"))
        c.execute("UPDATE packages SET status = ? WHERE id = ?", (S.IN_TRANSIT, pid))
    assert email("סיכום הדואר של אתמול", digest, sender=f"Dana <{ME}>") == ([], False, 0)
    back = tracker.get_package(pid)
    assert back["status"] == S.PENDING and back["stage"] == phases.ORDERED and len(back["events"]) == 1


def test_a_mail_notification_starts_no_package_while_the_mailbox_is_read(mailbox):
    before = len(tracker.list_packages(include_archived=True))
    # An order's confirmation, and a parcel number: from a notification of the mail app neither starts a package.
    assert notification("Garden Shop", "תודה על ההזמנה! הזמנה מספר 73910084 התקבלה ואושרה")["result"] == "email"
    assert notification("Far Post", "החבילה LP00700000002084 יצאה למסירה והשליח בדרך אליך")["result"] == "email"
    assert len(tracker.list_packages(include_archived=True)) == before and mailbox == [1, 1]
    # The email itself does, when the mailbox is read.
    assert email("תודה על ההזמנה!", "הזמנה מספר 73910084 התקבלה ואושרה", sender="Garden Shop <shop@garden-shop-example.co.il>")[1]
    assert order("73910084")["store"] == "Garden Shop"

    # "Check Gmail every hour" is off: nobody reads the mailbox now, so the notification is all there is.
    settings.update({"gmail_auto_scan": False})
    assert notification("Garden Shop", "תודה על ההזמנה! הזמנה מספר 73910089 התקבלה ואושרה")["result"] == "added"
    assert mailbox == [1, 1] and order("73910089")["events"][0]["carrier"] == "Gmail · Garden Shop"
    # When the reader has the mailbox read, the email joins that order and takes the place of its notification.
    assert email("תודה על ההזמנה!", "הזמנה מספר 73910089 התקבלה ואושרה", sender="Garden Shop <shop@garden-shop-example.co.il>")[2] == 1
    assert [e["description"][0] for e in order("73910089")["events"]] == ["✉"]


def test_without_a_mailbox_the_mail_apps_notification_is_a_message(monkeypatch):
    monkeypatch.setattr(gmail, "scan_soon", lambda: pytest.fail("no mailbox is connected: there is nothing to read"))
    assert not gmail.connected()
    said = notification("Book Corner", "תודה על ההזמנה! הזמנה מספר 73910085 התקבלה ואושרה")
    assert said["result"] == "added"
    mine = order("73910085")
    assert mine["events"][0]["carrier"] == "Gmail · Book Corner" and mine["status"] == S.PENDING


def test_only_an_emails_own_copies_are_taken_away(mailbox):
    assert email("קבלה על הזמנה מספר 73910086", "הקבלה על הזמנה מספר 73910086 מצורפת.")[1]
    # A text message and a chat that begin with the words of an email's subject are not that email.
    words = "הזמנה 73910086 בדרך אליך מחר בין 9 ל-12"
    assert inbox.handle(source="sms", app=None, sender="LampHouse", text=words, when=_now())["result"] == "step"
    assert notification("Lamp House", words + " (צ'אט)", app="com.whatsapp")["result"] == "step"
    assert notification("Lamp House", words + " שלום דנה")["result"] == "step"             # the mail app's
    assert len(order("73910086")["events"]) == 4
    assert email(words, "שלום דנה, השליח יגיע מחר.")[2] == 1
    left = order("73910086")["events"]
    assert sorted(e["carrier"].split(" · ")[0] for e in left) == ["Email", "Email", "SMS", "WhatsApp"]

    # Two shops write the same subject. One shop's email takes away nothing from the other shop's order.
    assert email("קבלה על הזמנה מספר 73910090", "הקבלה על הזמנה מספר 73910090 מצורפת.", sender="Bike Barn <hello@bike-barn-example.co.il>")[1]
    same = "ההזמנה שלך נשלחה"
    assert notification("Bike Barn", same + " שלום דנה, הזמנה 73910090 יצאה מהמחסן")["result"] == "step"
    assert email(same, "שלום דנה, הזמנה 73910086 יצאה מהמחסן.")[2] == 1                   # the first shop's email
    theirs = order("73910090")
    assert [e["carrier"] for e in theirs["events"]][0] == "Gmail · Bike Barn" and theirs["status"] == S.IN_TRANSIT
    # An email that is no step of a package (it says nothing that is known) leaves its notification's step there.
    assert notification("Bike Barn", "שאלה על הזמנה 73910090 שלום דנה, רצינו לוודא את הכתובת")["result"] == "step"
    count = len(order("73910090")["events"])
    assert email("שאלה על הזמנה 73910090", "שלום דנה, רצינו לוודא את הכתובת.", sender="Bike Barn <hello@bike-barn-example.co.il>")[2] == 0
    assert len(order("73910090")["events"]) == count


def test_steps_that_messages_made_are_read_again_after_an_update():
    pkg = tracker.add_unnumbered("Lamp House", "2026-12-10T08:00:00+00:00", source="gmail", order_ref="73910087")
    promise = "💬 תודה שקנית אצלנו! הזמנה 73910087 אושרה. הודעה על מועד ההגעה תישלח אליך בקרוב, במשלוח לבית או באיסוף מהחנות."
    with db.tx() as c:      # as an earlier version left it: the promise was taken for "on the way"
        c.execute("INSERT INTO events(package_id, time, description, status, carrier) VALUES(?,?,?,?,?)",
                  (pkg["id"], "2026-12-10T08:05:00+00:00", promise, S.IN_TRANSIT, "Message · Lamp House"))
        c.execute("UPDATE packages SET status = ? WHERE id = ?", (S.IN_TRANSIT, pkg["id"]))
    # A parcel that really is on its way, told by a message, with the same word in it.
    sent, _ = tracker.add_package("LP00700000002087", title="Lamp")
    with db.tx() as c:
        c.execute("INSERT INTO events(package_id, time, description, status, carrier) VALUES(?,?,?,?,?)",
                  (sent["id"], "2026-12-10T09:00:00+00:00", "💬 החבילה LP00700000002087 במשלוח אליך", S.IN_TRANSIT, "SMS · Far Post"))
        c.execute("UPDATE packages SET status = ? WHERE id = ?", (S.IN_TRANSIT, sent["id"]))

    assert email_tracking.reread_messages() == 1
    back = tracker.get_package(pkg["id"])
    assert back["status"] == S.PENDING and back["stage"] == phases.ORDERED and back["events"][0]["status"] == S.PENDING
    assert tracker.get_package(sent["id"])["status"] == S.IN_TRANSIT
    assert email_tracking.reread_messages() == 0        # nothing is left to put right


def test_a_message_that_said_nothing_is_read_again_after_an_update():
    from datetime import datetime, timedelta, timezone
    from server import payments
    from server.providers.base import TrackResult
    settings.update({"country": "IL"})
    try:
        recent = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        long_ago = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat()

        def left(number: str, text: str, when: str) -> int:
            """A package told by an email, then a message that the earlier version read as nothing, then a tracking
            site that knows nothing: it was left at "no information yet"."""
            pkg, _ = tracker.add_package(number, title="Lamp")
            email_tracking.handle_email(subject="ההזמנה נשלחה אליך", text="ההזמנה נשלחה אליך\nמספר מעקב " + number,
                                        when=long_ago, store="Lamp House", package_ids=[pkg["id"]])
            with db.tx() as c:
                c.execute("INSERT INTO events(package_id, time, description, status, carrier) VALUES(?,?,?,?,?)",
                          (pkg["id"], when, "💬 " + text, None, "Message · Lamp House"))
                c.execute("UPDATE packages SET status = ? WHERE id = ?", (S.NOT_FOUND, pkg["id"]))
            return pkg["id"]

        out = left("LP00700000003095", "עדכון מ-Lamp House: ההזמנה 73910095 יוצאת למסירה היום. שלום דנה, כדאי להיות זמינה בטלפון.", recent)
        # A link that imitates an official site: such a message moves no status, then and now.
        scam_text = "המשלוח יוצא למסירה. לתשלום: https://israelpost-il.com/x"
        assert payments.is_imitation(scam_text, settings.homes(None))
        scam = left("LP00700000003096", scam_text, recent)
        old = left("LP00700000003097", "המשלוח יוצא למסירה", long_ago[:11] + "23:59:59+00:00")      # older than what is read again

        assert email_tracking.reread_messages() == 1
        mine = tracker.get_package(out)
        assert mine["status"] == S.OUT_FOR_DELIVERY and mine["stage"] == phases.NEAR and mine["events"][0]["status"] == S.OUT_FOR_DELIVERY
        assert tracker.get_package(scam)["events"][0]["status"] is None
        assert tracker.get_package(old)["events"][0]["status"] is None
        # And the site's next "no information" leaves it there.
        tracker._apply(db.one("SELECT * FROM packages WHERE id = ?", (out,)), TrackResult(status=S.NOT_FOUND), "a made-up site")
        assert tracker.get_package(out)["status"] == S.OUT_FOR_DELIVERY
        assert email_tracking.reread_messages() == 0
    finally:
        settings.update({"country": ""})


def test_a_message_that_is_news_now_counts_when_no_news_came_after_it():
    from datetime import datetime, timedelta, timezone
    start = datetime.now(timezone.utc)
    at = lambda hours: (start - timedelta(hours=hours)).isoformat()

    def told(number: str, steps: list[tuple[int, str, str | None]]) -> int:
        """A package that is out for delivery, and then these steps: (hours ago, the message's words, how it was read)."""
        pkg, _ = tracker.add_package(number, title="Lamp")
        with db.tx() as c:
            c.execute("INSERT INTO events(package_id, time, description, status, carrier) VALUES(?,?,?,?,?)",
                      (pkg["id"], at(30), "✉ ההזמנה יצאה למסירה", S.OUT_FOR_DELIVERY, "Email · Lamp House"))
            for hours, words, status in steps:
                c.execute("INSERT INTO events(package_id, time, description, status, carrier) VALUES(?,?,?,?,?)",
                          (pkg["id"], at(hours), "💬 " + words, status, "SMS · LampPost"))
            c.execute("UPDATE packages SET status = ? WHERE id = ?", (S.OUT_FOR_DELIVERY, pkg["id"]))
        return pkg["id"]

    done = "לקוח יקר, השליח דיווח על ביצוע המסירה של חבילתך 7391009802"
    thanks = "תודה שבחרת בנו. נשמח לשמוע איך היה השירות"
    # The courier's report was read as nothing, and a message that says nothing came after it.
    one = told("LP00700000003102", [(5, done, None), (4, thanks, None)])
    # The same, but real news came after it: the parcel went back to the depot.
    two = told("LP00700000003103", [(5, "המשלוח יוצא לחלוקה", None), (4, "ניסיון מסירה נכשל, החבילה חזרה למחסן", S.EXCEPTION)])
    assert email_tracking.reread_messages() == 2

    first = tracker.get_package(one)
    assert first["status"] == S.DELIVERED and first["stage"] == phases.DELIVERED and first["delivered_at"] == at(5)
    assert [e["status"] for e in first["events"]][:2] == [None, S.DELIVERED]
    assert tracker.get_package(two)["status"] == S.EXCEPTION            # the later news stands
    assert email_tracking.reread_messages() == 0


def test_the_couriers_report_ends_the_journey_of_its_one_open_parcel():
    pkg, _ = tracker.add_package("LP00700000003104", title="Lamp", store="Lamp House")
    assert inbox.handle(source="sms", app=None, sender="DoorRunner", when=_now(),
                        text="החבילה LP00700000003104 יוצאת למסירה היום")["result"] == "step"
    assert tracker.get_package(pkg["id"])["status"] == S.OUT_FOR_DELIVERY
    # The courier's own system names its job by its own number, which nobody here knows. It joins by its sender:
    # this sender has told of one open package (inbox._same_sender).
    said = inbox.handle(source="sms", app=None, sender="DoorRunner", when=_now(),
                        text="לקוח יקר, השליח דיווח על ביצוע המסירה של שליחות 7391009803. למשוב: door-runner-example.co.il/f/Ab12")
    assert said["result"] == "step" and tracker.get_package(pkg["id"])["status"] == S.DELIVERED


def test_the_phone_makes_the_mailbox_be_read_once_for_a_burst(monkeypatch):
    read = []
    monkeypatch.setattr(gmail, "SOON", 0.05)
    monkeypatch.setattr(gmail, "scan", lambda days=None, quick=False: read.append((days, quick)))
    for _ in range(3):              # three emails come together
        gmail.scan_soon()
    gmail._reader.join(timeout=5)
    assert read == [(gmail.RECENT_DAYS, True)]          # one reading, and a light one: the last days only
    gmail.scan_soon()               # and one more, later
    gmail._reader.join(timeout=5)
    assert len(read) == 2


def test_the_reading_that_the_phone_asked_for_leaves_the_hourly_one_alone(monkeypatch):
    asked = []

    class Mailbox:
        """An empty mailbox that answers the way imaplib does."""
        literal = None

        def login(self, *a): return "OK", []
        def list(self): return "OK", [b'(\\HasNoChildren \\All) "/" "[Gmail]/All Mail"']
        def select(self, *a, **k): return "OK", [b"0"]
        def logout(self): return "BYE", []

        def uid(self, *args):
            asked.append(self.literal.decode("utf-8"))
            return "OK", [b""]

    monkeypatch.setattr(gmail.imaplib, "IMAP4_SSL", lambda *a, **k: Mailbox())
    monkeypatch.setattr(gmail, "zone_settled", lambda: True)
    settings.update({"gmail_address": ME, "gmail_app_password": "made up for a test"})
    whole = int(settings.get("gmail_scan_days") or 30)
    try:
        with db.tx() as c:
            c.execute("INSERT OR IGNORE INTO scanned_emails(message_id, scanned_at) VALUES('<made-up@example>', ?)", (db.now_iso(),))
        db.kv_set("detector_version", "an older one")       # an update has just come: all emails are to be read again
        db.kv_set("last_gmail_scan", "2026-12-01T00:00:00+00:00")
        assert gmail.scan(gmail.RECENT_DAYS, quick=True)["ok"]
        assert asked[-1].startswith(f"newer_than:{gmail.RECENT_DAYS}d ")
        assert db.kv_get("last_gmail_scan") == "2026-12-01T00:00:00+00:00"      # the hourly reading is still due
        assert gmail.reread_due() and db.one("SELECT 1 AS x FROM scanned_emails")   # and so is the reading of all again
        assert gmail.scan()["ok"]
        assert asked[-1].startswith(f"newer_than:{whole}d ") and db.kv_get("last_gmail_scan") != "2026-12-01T00:00:00+00:00"
        assert not gmail.reread_due() and not db.one("SELECT 1 AS x FROM scanned_emails")
    finally:
        settings.update({"gmail_address": "", "gmail_app_password": ""})
