"""The delivery photo that a shop's "delivered" email shows, taken into its package.

The shop, its addresses, the numbers and the pictures here are made up. No test reaches the network: the
names that are looked up and the addresses that are opened are played by the test itself.
"""
import os
import tempfile
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import format_datetime, parsedate_to_datetime

os.environ.setdefault("PARCELHUB_DATA", tempfile.mkdtemp())

import ipaddress  # noqa: E402
from urllib.parse import urlsplit  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from server import db, email_tracking, gmail, mailphotos, photos, settings, tracker  # noqa: E402
from server import statuses as S  # noqa: E402
from server.main import app, ensure_setup_code  # noqa: E402

SHOP = "Lamp House <orders@mail.lamp-house-example.co.il>"
ME = "dana@mail-example.com"
FILES = "files.eu.lamp-house-example.co.il"
PHOTO = b"\xff\xd8\xff\xe0" + b"a made-up photo of a doorstep " * 400          # a JPEG by its first bytes, 12 KB
PUBLIC, HOME = "203.0.114.7", "192.168.1.20"                                  # an address out on the internet, and one at home


def page(*pictures: str) -> str:
    return "<html><body><p>שלום דנה</p>" + "".join(pictures) + "</body></html>"


def img(src: str, more: str = 'style="width:100%"') -> str:
    return f'<img alt="" src="{src}" {more}>'


class Web:
    """Plays the internet: which addresses a name leads to, and what the server at an address answers."""

    def __init__(self, monkeypatch):
        self.names: dict[str, str | list[str]] = {}         # a name, and the address or addresses it leads to
        self.next_time: dict[str, str] = {}                 # what a name leads to from its second lookup on
        self.answers: dict[str, tuple[int, bytes, dict]] = {}
        self.down: set[str] = set()                         # addresses at which nothing answers
        self.lookups: list[str] = []
        self.opened: list[str] = []                         # the addresses that were asked for, by name
        self.reached: list[str] = []                        # the numbers the connections went to
        monkeypatch.setattr(mailphotos.socket, "getaddrinfo", self._lookup)
        monkeypatch.setattr(mailphotos.httpx, "Client", self._client)

    def _lookup(self, host, port, **_):
        self.lookups.append(host)
        if host not in self.names:
            raise OSError("no such name")
        told = self.names[host]
        if host in self.next_time:
            self.names[host] = self.next_time.pop(host)
        return [(10 if ":" in a else 2, 1, 6, "", (a, port)) for a in ([told] if isinstance(told, str) else told)]

    def _client(self, **options):
        # Straight from here, never through a proxy, and a redirect is this module's to judge.
        assert options.get("trust_env") is False and options.get("follow_redirects") is False and options.get("timeout")
        web = self

        class Client:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def stream(self, method, url, headers=None, extensions=None):
                parts = urlsplit(url)
                host, number = headers["Host"], parts.hostname
                # The connection goes to a number, and the name is what the certificate has to carry.
                assert method == "GET" and parts.scheme == "https" and parts.port is None
                assert extensions == {"sni_hostname": host} and "Cookie" not in headers
                ipaddress.ip_address(number)
                web.reached.append(number)
                if number in web.down:
                    raise httpx.ConnectError("nothing answers there")
                asked = f"https://{host}{parts.path}" + (f"?{parts.query}" if parts.query else "")
                web.opened.append(asked)
                status, body, answer_headers = web.answers.get(asked, (404, b"", {}))

                class Answer:
                    status_code, headers = status, answer_headers

                    def __enter__(self):
                        return self

                    def __exit__(self, *_):
                        return False

                    def iter_bytes(self):
                        for i in range(0, len(body), 4096):
                            yield body[i:i + 4096]

                return Answer()

        return Client()


@pytest.fixture
def web(monkeypatch):
    w = Web(monkeypatch)
    w.names[FILES] = PUBLIC
    return w


@pytest.fixture
def on():
    settings.update({"gmail_photos": True})
    try:
        yield
    finally:
        settings.update({"gmail_photos": False})


_START = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=3)
_sent = [0]


def letter(subject: str, body: str, html: str, sender: str = SHOP, mid: str = "<made-up-1@lamp-house-example.co.il>") -> EmailMessage:
    """An email of the last hours, sent a minute after the one before it."""
    _sent[0] += 1
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"], msg["Message-ID"] = sender, ME, subject, mid
    msg["Date"] = format_datetime(_START + timedelta(minutes=_sent[0]))
    msg.set_content(body)
    msg.add_alternative(html, subtype="html")
    return msg


def sent(msg: EmailMessage) -> str:
    """When an email was sent, as the mailbox reader writes it."""
    return parsedate_to_datetime(msg["Date"]).astimezone(timezone.utc).replace(microsecond=0).isoformat()


def followed(number: str, title: str = "Lamp") -> dict:
    """A package that was added ten days ago: it is followed here long before its "delivered" email comes."""
    pkg, _ = tracker.add_package(number, title=title)
    with db.tx() as c:
        c.execute("UPDATE packages SET created_at = ? WHERE id = ?", ((_START - timedelta(days=10)).isoformat(), pkg["id"]))
    return pkg


def read(msg: EmailMessage) -> int:
    """What the mailbox reader does with one email: the email itself, then its photo. Returns the pictures added."""
    subject, when = str(msg["Subject"]), sent(msg)
    text = subject + "\n" + gmail._body_text(msg)
    gmail.take(subject, text, str(msg["From"]), when, when[:10], ME)
    return mailphotos.keep(msg, subject, text, str(msg["From"]), when, str(msg["Message-ID"]))


def test_whose_site_an_address_is():
    assert mailphotos.site_of(FILES) == "lamp-house-example.co.il"
    assert mailphotos.site_of("pictures.lamp-house-example.com") == "lamp-house-example.com"
    assert mailphotos.sender_site(SHOP) == "lamp-house-example.co.il"
    assert mailphotos.site_of("lamp-house-example.co.il.evil-example.com") == "evil-example.com"
    assert mailphotos.site_of("localhost") == "" and mailphotos.site_of("") == "" and mailphotos.sender_site("nobody") == ""


def test_only_a_photo_from_the_senders_own_site_is_a_candidate():
    photo = f"https://{FILES}/delivery/2026/ab12.jpeg?sign=Zx9&amp;fallback=1"
    html = page(
        img(f"https://{FILES}/banner/top.png"),                                          # a picture of the email's design
        img("https://pictures.other-cdn-example.com/products/lamp.jpg"),                # another site's server
        img(f"http://{FILES}/delivery/2026/ab12.jpeg"),                                  # not https
        img("https://t.lamp-house-example.co.il/open.jpg", 'width="1" height="1"'),     # a tracking dot
        img("data:image/jpeg;base64,/9j/4AAQSkZJRgABAQ"),                                # no address at all
        img(f"https://{FILES}@evil-example.com/x.jpg"),                                  # the shop's name before an "@"
        img(f"https://{FILES}:8443/x.jpg"),                                              # another door of the server
        img("https://lamp-house-example.co.il.evil-example.com/x.jpg"),                 # the shop's name as a part of another's
        img(photo),
        img(f"https://{FILES}/delivery/2026/cd34.JPG"),
        img(f"https://{FILES}/delivery/2026/ef56.jpg"),
        img(photo),
    )
    assert mailphotos.candidates(html, SHOP) == [f"https://{FILES}/delivery/2026/ab12.jpeg?sign=Zx9&fallback=1",
                                                 f"https://{FILES}/delivery/2026/cd34.JPG"]
    # From another sender the same pictures are another site's, and nothing is taken.
    assert mailphotos.candidates(html, "Somebody <hello@other-shop-example.com>") == []
    assert mailphotos.candidates(html, None) == [] and mailphotos.candidates("", SHOP) == []


def test_an_address_is_opened_only_when_it_leads_out_to_the_internet(web):
    site, url = "lamp-house-example.co.il", f"https://{FILES}/delivery/ab12.jpeg"
    web.answers[url] = (200, PHOTO, {})
    assert mailphotos.fetch(url, site) == PHOTO and web.opened == [url] and web.reached == [PUBLIC]

    # A name that leads to this computer, to the home network, to a VPN or to a cloud's own service is never opened.
    # Nor is one that leads there among other places, or in the dress of another kind of address.
    for inside in ("127.0.0.1", HOME, "10.0.0.5", "100.100.20.3", "169.254.169.254", "0.0.0.0", "::1", "fd7a:115c:a1e0::1",
                   "::ffff:192.168.1.20", "::ffff:127.0.0.1", "64:ff9b::c0a8:114", "224.0.0.1", [PUBLIC, HOME], [HOME, PUBLIC]):
        web.names[FILES], web.opened, web.reached = inside, [], []
        assert mailphotos.fetch(url, site) is None and web.opened == [] and web.reached == [], inside
    web.names[FILES], web.opened, web.reached = PUBLIC, [], []
    assert mailphotos.fetch(f"https://unknown.lamp-house-example.co.il/a.jpg", site) is None and web.opened == []     # no such name
    assert mailphotos.fetch(f"http://{FILES}/delivery/ab12.jpeg", site) is None and web.opened == []                   # not https
    assert mailphotos.fetch("https://files.other-shop-example.com/a.jpg", site) is None and web.opened == []           # not its site


def test_the_connection_goes_to_the_address_that_was_checked(web):
    site, url = "lamp-house-example.co.il", f"https://{FILES}/delivery/ab12.jpeg"
    web.answers[url] = (200, PHOTO, {})
    # The owner of a name can answer "a public address" to the first who asks and "your home network" to the second.
    # So the name is asked once, and the connection goes to the answer that was checked.
    web.next_time[FILES] = HOME
    assert mailphotos.fetch(url, site) == PHOTO
    assert web.lookups == [FILES] and web.reached == [PUBLIC]
    # From the second time on the name leads home, and is refused.
    web.lookups, web.reached = [], []
    assert mailphotos.fetch(url, site) is None and web.lookups == [FILES] and web.reached == []


def test_a_names_next_address_is_tried_when_the_first_does_not_answer(web):
    site, url = "lamp-house-example.co.il", f"https://{FILES}/delivery/ab12.jpeg"
    six = "2001:4860:4860::8888"
    web.answers[url] = (200, PHOTO, {})
    web.names[FILES] = [six, PUBLIC]
    assert mailphotos.fetch(url, site) == PHOTO and web.reached == [PUBLIC]          # IPv4 first
    web.down, web.reached = {PUBLIC}, []
    assert mailphotos.fetch(url, site) == PHOTO and web.reached == [PUBLIC, six]
    web.down, web.reached = {PUBLIC, six}, []
    assert mailphotos.fetch(url, site) is None and web.reached == [PUBLIC, six]


def test_a_redirect_is_followed_inside_the_site_only(web):
    site, url = "lamp-house-example.co.il", f"https://{FILES}/delivery/ab12.jpeg"
    moved = "https://cdn.lamp-house-example.co.il/store/ab12.jpeg"
    web.names["cdn.lamp-house-example.co.il"] = PUBLIC
    web.answers[url] = (302, b"", {"location": moved})
    web.answers[moved] = (200, PHOTO, {})
    assert mailphotos.fetch(url, site) == PHOTO and web.opened == [url, moved]

    away = "https://files.evil-example.com/ab12.jpeg"
    web.names["files.evil-example.com"] = PUBLIC
    web.answers[url], web.answers[away], web.opened = (302, b"", {"location": away}), (200, PHOTO, {}), []
    assert mailphotos.fetch(url, site) is None and web.opened == [url]            # the other site is never asked
    web.names["cdn.lamp-house-example.co.il"], web.opened = HOME, []
    web.answers[url] = (302, b"", {"location": moved})
    assert mailphotos.fetch(url, site) is None and web.opened == [url]            # nor an address at home
    web.answers[url], web.opened = (302, b"", {"location": url}), []
    assert mailphotos.fetch(url, site) is None and len(web.opened) == 3           # and not round and round
    # Nor another door of the same server, nor an address with a name before an "@".
    for elsewhere in ("https://cdn.lamp-house-example.co.il:8443/store/ab12.jpeg", f"https://{FILES}@files.evil-example.com/a.jpeg",
                      f"http://{FILES}/delivery/ab12.jpeg", "ftp://cdn.lamp-house-example.co.il/ab12.jpeg"):
        web.names["cdn.lamp-house-example.co.il"] = PUBLIC
        web.answers[url], web.opened = (302, b"", {"location": elsewhere}), []
        assert mailphotos.fetch(url, site) is None and web.opened == [url], elsewhere


def test_what_comes_back_has_to_be_a_photo(web):
    site, url = "lamp-house-example.co.il", f"https://{FILES}/delivery/ab12.jpeg"
    for status, body in ((404, b""), (403, PHOTO), (200, b"\x89PNG\r\n\x1a\n" + b"x" * 9000), (200, b"<html>sign in</html>" * 600),
                         (200, PHOTO[:4000]), (200, PHOTO + b"\x00" * photos.MAX_BYTES)):
        web.answers[url] = (status, body, {})
        assert mailphotos.fetch(url, site) is None, (status, len(body))


def test_the_photo_of_a_delivered_email_goes_to_its_package(web, on):
    pkg = followed("LP00700000005001")
    url = f"https://{FILES}/delivery/2026/ab12.jpeg?sign=Zx9"
    web.answers[url] = (200, PHOTO, {})
    msg = letter("החבילה שלך נמסרה", "שלום דנה, החבילה שלך נמסרה היום. מספר מעקב LP00700000005001",
                 page(img(f"https://{FILES}/banner/top.png"), img(url.replace("&", "&amp;"))))
    assert read(msg) == 1 and web.opened == [url]
    mine = tracker.get_package(pkg["id"])
    assert mine["status"] == S.DELIVERED and len(mine["photos"]) == 1
    assert photos.read(pkg["id"], mine["photos"][0]["id"])[0] == PHOTO

    # The mailbox is read again after an update: the same picture is not taken twice.
    assert read(msg) == 0 and web.opened == [url] and len(tracker.get_package(pkg["id"])["photos"]) == 1
    # And a picture that the reader deleted does not come back.
    photos.delete(pkg["id"], mine["photos"][0]["id"])
    assert read(msg) == 0 and web.opened == [url] and tracker.get_package(pkg["id"])["photos"] == []


def test_two_orders_with_the_same_subject_each_get_their_own_photo(web, on):
    first = followed("LP00700000005011")
    second = followed("LP00700000005012", "Shade")
    one, two = f"https://{FILES}/delivery/2026/one.jpeg", f"https://{FILES}/delivery/2026/two.jpeg"
    other = b"\xff\xd8\xff\xe0" + b"another made-up photo " * 500
    web.answers[one], web.answers[two] = (200, PHOTO, {}), (200, other, {})
    # A shop writes the same subject for every order. The first email's photo is the first package's only.
    assert read(letter("החבילה שלך נמסרה", "שלום דנה, החבילה שלך נמסרה. מספר מעקב LP00700000005011", page(img(one)), mid="<made-up-11@x>")) == 1
    assert read(letter("החבילה שלך נמסרה", "שלום דנה, החבילה שלך נמסרה. מספר מעקב LP00700000005012", page(img(two)), mid="<made-up-12@x>")) == 1
    a, b = tracker.get_package(first["id"]), tracker.get_package(second["id"])
    assert len(a["photos"]) == 1 and photos.read(first["id"], a["photos"][0]["id"])[0] == PHOTO
    assert len(b["photos"]) == 1 and photos.read(second["id"], b["photos"][0]["id"])[0] == other


def test_a_parcel_first_heard_of_when_delivered_gets_no_photo(web, on):
    """A made-up delivery notice is one email about a parcel nobody followed. Nothing is loaded for it."""
    notice = "https://files.door-parcel-example.com/proof/aa11.jpeg"
    web.names["files.door-parcel-example.com"] = PUBLIC
    web.answers[notice] = (200, PHOTO, {})
    out_of_nowhere = letter("החבילה שלך נמסרה", "שלום, החבילה שלך נמסרה. מספר מעקב LP00700000005021", page(img(notice)),
                            sender="Door Parcel <info@door-parcel-example.com>", mid="<made-up-21@x>")
    assert read(out_of_nowhere) == 0 and web.opened == [] and web.lookups == []
    started = db.one("SELECT id, status FROM packages WHERE tracking_number = 'LP00700000005021'")
    assert started and started["status"] == S.DELIVERED and tracker.get_package(started["id"])["photos"] == []
    # Read again, as after an update: the package is here now, but it was not here before that email.
    assert read(out_of_nowhere) == 0 and web.opened == []

    # A parcel whose journey was told before (an earlier email, here) is another matter.
    url = f"https://{FILES}/delivery/2026/mn34.jpeg"
    web.answers[url] = (200, PHOTO, {})
    on_its_way = letter("ההזמנה נשלחה אליך", "שלום דנה, ההזמנה נשלחה אליך. מספר מעקב LP00700000005022", page(img(url)), mid="<made-up-22@x>")
    assert read(on_its_way) == 0 and web.opened == []
    assert read(letter("החבילה שלך נמסרה", "שלום דנה, החבילה שלך נמסרה. מספר מעקב LP00700000005022", page(img(url)), mid="<made-up-23@x>")) == 1
    assert web.opened == [url]


def test_nothing_is_opened_for_any_other_email(web, on):
    url = f"https://{FILES}/delivery/2026/gh78.jpeg"
    web.answers[url] = (200, PHOTO, {})
    pkg = followed("LP00700000005002")
    # On its way, not delivered: its picture is a picture of the goods, not of a delivery.
    shipped = letter("ההזמנה נשלחה אליך", "שלום דנה, ההזמנה נשלחה אליך. מספר מעקב LP00700000005002", page(img(url)), mid="<made-up-2@x>")
    assert read(shipped) == 0
    # Delivered, but about no package that is here.
    stranger = letter("החבילה שלך נמסרה", "שלום, החבילה שלך נמסרה היום.", page(img(url)), mid="<made-up-3@x>")
    assert mailphotos.keep(stranger, "ההזמנה של מישהו אחר נמסרה בהצלחה", "ההזמנה של מישהו אחר נמסרה בהצלחה", SHOP, sent(stranger), "<made-up-3@x>") == 0
    assert web.opened == [] and tracker.get_package(pkg["id"])["photos"] == []


def test_it_is_off_until_the_reader_turns_it_on(web):
    assert settings.get("gmail_photos") is False
    pkg = followed("LP00700000005003")
    url = f"https://{FILES}/delivery/2026/ij90.jpeg"
    web.answers[url] = (200, PHOTO, {})
    msg = letter("החבילה שלך נמסרה", "שלום דנה, החבילה שלך נמסרה היום. מספר מעקב LP00700000005003", page(img(url)), mid="<made-up-4@x>")
    assert read(msg) == 0 and web.opened == [] and tracker.get_package(pkg["id"])["photos"] == []

    # Turning it on in the settings makes the mailbox be read again, so that the emails that are here get their photos.
    c = TestClient(app)
    if c.get("/api/status").json()["setup_needed"]:
        c.post("/api/setup", json={"code": ensure_setup_code(), "password": "secret1"})
    c.post("/api/login", json={"password": "secret1"})
    from server.detect import DETECTOR_VERSION
    db.kv_set("detector_version", DETECTOR_VERSION)
    try:
        assert c.put("/api/settings", json={"gmail_photos": "yes"}).json()["gmail_photos"] is False     # only a plain "on" turns it on
        assert not gmail.reread_due()
        assert c.put("/api/settings", json={"gmail_photos": True}).json()["gmail_photos"] is True
        assert gmail.reread_due()
        assert read(msg) == 1 and web.opened == [url]
        db.kv_set("detector_version", DETECTOR_VERSION)
        assert c.put("/api/settings", json={"gmail_photos": True}).json()["gmail_photos"] is True       # it was on already
        assert not gmail.reread_due()
    finally:
        settings.update({"gmail_photos": False})
        db.kv_set("detector_version", DETECTOR_VERSION)


def test_the_mailbox_reader_takes_the_photo_and_never_from_the_readers_own_email(web, on, monkeypatch):
    pkg = followed("LP00700000005004")
    url = f"https://{FILES}/delivery/2026/kl12.jpeg"
    own_url = "https://files.mail-example.com/kl12.jpeg"
    web.names["files.mail-example.com"] = PUBLIC
    web.answers[url] = web.answers[own_url] = (200, PHOTO, {})
    body = "שלום דנה, החבילה שלך נמסרה היום. מספר מעקב LP00700000005004"
    letters = {b"11": letter("החבילה שלך נמסרה", body, page(img(url)), mid="<made-up-5@x>"),
               # The reader forwarded it to himself: his own email is no step, and its pictures are not opened.
               b"12": letter("Fwd: החבילה שלך נמסרה", body, page(img(own_url)), sender=f"Dana <{ME}>", mid="<made-up-6@x>")}

    class Mailbox:
        literal = None

        def login(self, *a): return "OK", []
        def list(self): return "OK", [b'(\\HasNoChildren \\All) "/" "[Gmail]/All Mail"']
        def select(self, *a, **k): return "OK", [b"2"]
        def logout(self): return "BYE", []

        def uid(self, what, *args):
            if what == "SEARCH":
                return "OK", [b"11 12"]
            raw = letters[args[0]].as_bytes()
            return "OK", [(b"1 (UID 1 BODY[] {%d}" % len(raw), raw), b")"]

    monkeypatch.setattr(gmail.imaplib, "IMAP4_SSL", lambda *a, **k: Mailbox())
    settings.update({"gmail_address": ME, "gmail_app_password": "made up for a test"})
    try:
        with db.tx() as c:
            c.execute("DELETE FROM scanned_emails WHERE message_id IN ('<made-up-5@x>', '<made-up-6@x>')")
        assert gmail.scan(quick=True)["ok"]
    finally:
        settings.update({"gmail_address": "", "gmail_app_password": ""})
    assert web.opened == [url]
    assert len(tracker.get_package(pkg["id"])["photos"]) == 1 and email_tracking.where_it_stands("החבילה שלך נמסרה")
