"""Who is speaking: a company's notice, or a person talking (server/talk.py and inbox.handle).

Every sender, number and sentence below is made up.
"""
import os
import tempfile
from datetime import datetime, timedelta, timezone

os.environ.setdefault("PARCELHUB_DATA", tempfile.mkdtemp())

from server import db, email_tracking, inbox, talk, tracker  # noqa: E402
from server import statuses as S  # noqa: E402

START = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=2)
_minute = [0]


def _now() -> str:
    _minute[0] += 1
    return (START + timedelta(minutes=_minute[0])).isoformat()


def chat(sender: str, text: str, app: str = "com.whatsapp") -> dict:
    return inbox.handle(source="notification", app=app, sender=sender, text=text, when=_now())


def sms(sender: str, text: str) -> dict:
    return inbox.handle(source="sms", app=None, sender=sender, text=text, when=_now())


def status(pid: int) -> str:
    return tracker.get_package(pid)["status"]


def steps(pid: int) -> list[tuple[str | None, str]]:
    """The steps that messages made, the oldest first: what each says of the parcel, and its first words."""
    rows = db.query("SELECT status, description FROM events WHERE package_id = ? AND description LIKE '💬 %' ORDER BY id", (pid,))
    return [(r["status"], r["description"][2:22]) for r in rows]


def count() -> int:
    return db.one("SELECT COUNT(*) n FROM packages")["n"]


NOTICES = [
    "שלום דנה, החבילה שלך מ-Lamp House בדרך אליך. מספר מעקב: LP00739100000301. למעקב: https://track.lamp-house-example.co.il/t/Ab12",
    "Rapid: חבילתך מס' 700555123 תימסר היום בין 14:00 ל-18:00. לא בבית? לתיאום מועד אחר: https://rapid-example.co.il/r/9x",
    "לקוח יקר, משלוח מספר 700555124 ממתין לך בנקודת האיסוף. שעות פתיחה: 9:00-19:00",
    "Your parcel 700555125 is out for delivery today. Questions? Call 03-5550100.",
    "📦 היי דנה 👋 ההזמנה שלך מספר 73910301 נשלחה! מספר מעקב LP00739100000302",
    "Rapid: I'm your courier today and I'll deliver parcel 700555127 between 10:00 and 12:00.",
    "אני השליח של Lamp House, אגיע אליך היום בין 16:00 ל-18:00 עם משלוח מספר 700555141",
    "החבילה אצלי, אני בדרך אליך",                                      # a courier is a person too
    "Hi Dana, your order #8301 has shipped! Track my order: https://lamp-house-example.com/t/8301",
    "Lamp House: your order of Manuka Honey and a Mate 20 case has shipped",      # things one buys
    "הזמנתך נשלחה: בושם לגבר, מתנה לאבא",
    "שאלות? חייגו *3254",
    "המשלוח שלך נמסר. תודה שבחרת בנו!",
]
TALK = {
    "asks": ["קיבלת את החבילה?", "החבילה 700555132 הגיעה? אני מחכה כבר שבוע", "החבילה נמסרה כבר? מספר מעקב LP00710000000901",
             "Is order 73910202 yours? It was left at my door"],
    "laughs": ["החבילה שלך נמסרה לירח חחחח", "הזמנה מספר 8302 אושרה 😂", "lol your package 700555131 was delivered to the moon",
               "хахаха посылка доставлена", "jajaja tu paquete fue entregado", "ههههه وصل الطرد", "哈哈 包裹到了", "ㅋㅋㅋ 택배 왔어",
               "kkkk chegou a encomenda"],
    "chats": ["וואלה המשלוח שלך נמסר", "bro your package got delivered", "תגיד, משלוח מספר 700555135 זה שלך", "אמא, החבילה שלך הגיעה"],
    "own": ["ההזמנה שלי הגיעה סוף סוף", "my order arrived yesterday", "I got your parcel 700555134 by mistake", "הזמנתי לך משהו, ההזמנה אושרה"],
    "guesses": ["נראה לי שהחבילה 700555130 כבר נמסרה", "maybe the parcel 700555133 is already delivered", "I think your parcel was delivered"],
}


def test_the_marks_of_a_person_talking():
    for text in NOTICES:
        assert talk.marks(text) == [], text
    for mark, texts in TALK.items():
        for text in texts:
            assert mark in talk.marks(text), text
    assert not talk.talks("") and not talk.talks(None)


def test_what_a_person_says_about_a_package_is_shown_and_not_believed():
    pkg, _ = tracker.add_package("LP00710000000901", title="Lamp")
    before = status(pkg["id"])
    # A friend's joke names the parcel's number. It is a step of that package, and the package stays where it was.
    out = chat("Noa", "החבילה שלך נמסרה לירח חחחח. מספר מעקב LP00710000000901")
    assert out["result"] == "step" and out["package_id"] == pkg["id"]
    # A question from a plain phone number is no news either.
    assert sms("0501110000", "החבילה נמסרה כבר? מספר מעקב LP00710000000901")["result"] == "step"
    assert status(pkg["id"]) == before != S.DELIVERED
    assert [said for said, _ in steps(pkg["id"])] == [None, None]

    # The same news as a notice, in a chat: it is believed, as before.
    assert chat("Rapid Courier", "החבילה שלך נמסרה. מספר מעקב LP00710000000901. תודה שבחרת בנו")["result"] == "step"
    assert status(pkg["id"]) == S.DELIVERED


def test_a_person_who_talked_about_a_package_is_not_its_courier():
    pkg, _ = tracker.add_package("LP00710000000902", title="Shade")
    assert chat("Noa", "קיבלת כבר את LP00710000000902? 😂 החבילה בדרך")["result"] == "step"
    # Her next message has no number. She only talked about the parcel, so it is not "the sender's next message".
    assert chat("Noa", "החבילה נמסרה ליד הדלת")["result"] == "ignored"
    assert status(pkg["id"]) != S.DELIVERED

    # A courier's chat told of the parcel as a notice. Its next message joins the package and is believed.
    assert chat("Rapid Courier 2", "חבילה LP00710000000902 יצאה להפצה ותגיע היום")["result"] == "step"
    assert status(pkg["id"]) == S.OUT_FOR_DELIVERY
    out = chat("Rapid Courier 2", "החבילה נמסרה והושארה ליד הדלת")
    assert out["result"] == "step" and out["package_id"] == pkg["id"] and status(pkg["id"]) == S.DELIVERED
    # And when that courier's next message is plainly a person talking, it is not taken either.
    assert chat("Rapid Courier 2", "נראה לי שהשליח כבר בדרך חזרה חחח")["result"] == "ignored"


def test_talk_starts_nothing_but_a_number_only_tracking_has():
    before = count()
    # A courier's own number and an order's number are digits that anybody types.
    assert chat("Noa", "משלוח מספר 700660011 בדרך אליך חחח")["result"] == "ignored"
    assert chat("Noa", "הזמנה מספר 73910311 אושרה 😂 איזה כיף")["result"] == "ignored"
    assert sms("0501110001", "נראה לי שחבילה מספר 700660012 שלך הגיעה לסניף")["result"] == "ignored"
    assert count() == before
    # The same from a courier, in a chat and from a plain phone number: as before.
    assert chat("Rapid Courier 3", "משלוח מספר 700660013 בדרך אליך ויגיע מחר")["result"] == "added"
    assert sms("0501110002", "חבילתך מס' 700660014 נאספה ותגיע בימים הקרובים")["result"] == "added"
    assert count() == before + 2

    # A number whose check digit holds adds its package even when a person sends it: the tracking site will say
    # where it is. Nothing that the message says is taken, so the package is not "on the way" on a friend's word.
    out = chat("Noa", "שלחתי לך חבילה, מספר המעקב RR710000905IL, תעקוב חחח")
    assert out["result"] == "added" and count() == before + 3
    assert status(out["package_id"]) not in (S.IN_TRANSIT, S.DELIVERED) and steps(out["package_id"])[0][0] is None
    assert not tracker.get_package(out["package_id"])["store"]      # a friend who passes a number on is not the parcel's shop
    # The same sentence without the laughter is a notice, and is "on the way" as before.
    told = chat("Lamp Seller", "שלחתי לך את החבילה היום, מספר המעקב RR710000914IL")
    assert told["result"] == "added" and status(told["package_id"]) == S.IN_TRANSIT


def test_a_company_and_an_email_are_taken_at_their_word():
    # A company's own SMS may ask a question: it is not judged by how it speaks.
    first, _ = tracker.add_package("LP00710000000903", title="Desk")
    assert sms("RAPIDCO", "Rapid: החבילה שלך נמסרה, מספר מעקב LP00710000000903. נהנית מהשירות? דרגו אותנו")["result"] == "step"
    assert status(first["id"]) == S.DELIVERED
    # The email app's notification stands in for an email.
    second, _ = tracker.add_package("LP00710000000904", title="Chair")
    assert chat("Lamp House", "החבילה שלך נמסרה. מספר מעקב LP00710000000904. יש שאלות?", app="com.google.android.gm")["result"] == "step"
    assert status(second["id"]) == S.DELIVERED
    # The very same words in a chat are a question, and move nothing.
    third, _ = tracker.add_package("LP00710000000908", title="Stool")
    assert chat("Lamp House", "החבילה שלך נמסרה. מספר מעקב LP00710000000908. יש שאלות?")["result"] == "step"
    assert status(third["id"]) != S.DELIVERED


def test_talk_that_was_believed_before_says_nothing_after_an_update():
    joked, _ = tracker.add_package("LP00710000000905", title="Vase")
    told, _ = tracker.add_package("LP00710000000906", title="Bowl")
    inbox._add_event(joked["id"], _now(), "החבילה שלך LP00710000000905 יצאה למסירה חחחח", S.OUT_FOR_DELIVERY, "WhatsApp · Noa")
    inbox._add_event(told["id"], _now(), "Rapid: החבילה LP00710000000906 יצאה למסירה. שאלות?", S.OUT_FOR_DELIVERY, "SMS · RAPIDCO")
    for p in (joked, told):
        email_tracking.recompute(p["id"])
    email_tracking.reread_messages()
    assert [said for said, _ in steps(joked["id"])] == [None] and steps(joked["id"])[0][1].startswith("החבילה שלך")   # shown, says nothing
    assert steps(told["id"])[0][0] == S.OUT_FOR_DELIVERY                     # a company's SMS is not judged
    email_tracking.reread_messages()
    assert steps(joked["id"])[0][0] is None                                  # and a second reading does not believe it again
