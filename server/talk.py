"""Is a person talking here, or is it a notice?

An email is written by a shop's system, and so is an SMS that a company sends under its own name.
A chat is written by anybody: a courier's system, a shop's owner, a friend, a family group. So is an
SMS from a plain phone number. People ask about a parcel, joke about it, guess where it is, and tell
of their own parcels. And what they say may simply be wrong.

So a message from a chat, or from a plain phone number, is read twice. First for what it says, like
any other. Then for how it says it: with the marks below it is a person talking. What a person says
about a parcel is shown in the package's journey, and it is not believed. It moves no status and it
starts nothing (inbox.handle says exactly what it may still do).

The marks are the plain ones, on purpose. A notice that is taken for talk loses little: its step is
still shown, and the next notice moves the package. Talk that is taken for a notice marks a parcel
"delivered" because somebody made a joke. When unsure whether something is a mark of talk, ask which
of the two mistakes it leads to.

- Laughter, in the letters of several languages, and the faces people send with it. A parcel, a
  lorry and a waving hand are no such faces: shops send those.
- A question, in a short message. A notice asks too, but then it says where to turn: "Not at home?
  Choose another day: https://...", "Questions? Call 03-5550100". So a question with a link in the
  message, or a phone number after it, is a notice's.
- The words of a chat between people, in Hebrew and English. Only words that no shop writes: "mate"
  and "honey" are also things one buys.
- A parcel of one's own, or having received or ordered something: "my order came", "קיבלתי". A shop
  says "your order". With a link in the message it is the shop's own caption ("Track my order:
  https://..."). "I" alone is no mark: a courier is a person too, and writes "the parcel is with me,
  I am on my way to you" from his own phone. That message is news.
- A guess: "maybe", "I think", "נראה לי".

Other languages are read by the first two marks only. This module only reads text, and the sentences
in its tests were written for it.
"""
import re

LINK = re.compile(r"https?://|\bwww\.|\b[a-z0-9-]+\.(?:co\.[a-z]{2}|com|net|org|io|me|il|de|fr|uk|ru|ua|es|it|pt|tr|in|jp|kr|cn)/", re.I)

_LAUGHS = re.compile(
    r"ח{3,}|\b(?:a?ha(?:ha)+h?|he(?:he)+|lol+|lmao|rofl)\b|\b(?:ja(?:ja)+|je(?:je)+|k{3,}|rs(?:rs)+)\b"
    r"|(?<![а-яё])(?:а?ха(?:ха)+х?|а?хах+а?)(?![а-яё])|ه{3,}|哈{2,}|ㅋ{2,}|ｗ{3,}|笑笑", re.I)
_FACES = re.compile("[\U0001F602\U0001F923\U0001F605\U0001F606\U0001F601\U0001F604\U0001F61C\U0001F61D\U0001F61B\U0001F92A"
                    "\U0001F609\U0001F648\U0001F64A\U0001F643\U0001F60F\U0001F92D\U0001F639\U0001F480\U0001F921\U0001F62D\U0001F644]")
_ASKS = re.compile(r"[?？؟]")
ASKS_WITHIN = 160       # a question is a mark of talk in a message this short
# Where to turn, after a notice's question: a phone number as people write one. Not a parcel's number: that is a
# long run of digits, or it stands inside letters.
_PHONE = re.compile(r"(?<![A-Za-z0-9])(?:\*\d{3,5}|\+\d[\d\- ]{7,14}\d|0\d{1,2}[- ]\d{3}[- ]?\d{4}|0\d{8,9}|1[- ]\d{3}[- ]\d{3}[- ]\d{4})"
                    r"(?![A-Za-z0-9])")

_CHAT = re.compile(
    r"(?<![א-ת])(?:אחי|אחשלי|מאמי|וואלה|ואללה|סבבה|יאללה|תגיד|תגידי|אמא|אבא)(?![א-ת])|מה קורה|מה נשמע|מה המצב"
    r"|\b(?:bro|dude|omg|btw|idk|imo|tbh|gonna|wanna|lemme)\b", re.I)
_MINE = re.compile(
    r"(?:חבילה|הזמנה|משלוח) שלי(?![א-ת])|(?<![א-ת])(?:קיבלתי|הזמנתי)(?![א-ת])"
    r"|\bmy (?:parcel|package|order|delivery|shipment)\b|\bI(?: just| already)? (?:got|received|ordered)\b", re.I)
_GUESS = re.compile(
    r"(?<![א-ת])(?:אולי|כנראה|לדעתי|מקווה|בטח)(?![א-ת])|נראה לי|נדמה לי"
    r"|\b(?:maybe|perhaps|probably|hopefully|not sure|no idea)\b|\bI (?:think|guess|hope|bet|suppose)\b", re.I)


def marks(text: str | None) -> list[str]:
    """The marks of talk in a message, by name. An empty list: nothing in it says that a person is talking."""
    text = text or ""
    found = []
    if _LAUGHS.search(text) or _FACES.search(text):
        found.append("laughs")
    link = bool(LINK.search(text))
    asked = _ASKS.search(text)
    if asked and len(text) <= ASKS_WITHIN and not link and not _PHONE.search(text[asked.end():]):
        found.append("asks")
    if _CHAT.search(text):
        found.append("chats")
    if _MINE.search(text) and not link:
        found.append("own")
    if _GUESS.search(text):
        found.append("guesses")
    return found


def talks(text: str | None) -> bool:
    """Is a person talking here?"""
    return bool(marks(text))
