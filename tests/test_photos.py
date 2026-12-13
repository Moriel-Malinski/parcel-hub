"""Pictures the reader keeps with a package. The pictures here are a few made-up bytes, not anybody's photo."""
import os
import tempfile

os.environ.setdefault("PARCELHUB_DATA", tempfile.mkdtemp())

from fastapi.testclient import TestClient  # noqa: E402

from server import db, photos, tracker  # noqa: E402
from server.main import app, ensure_setup_code  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0" + b"made-up jpeg " * 40
PNG = b"\x89PNG\r\n\x1a\n" + b"made-up png " * 40
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"made-up webp " * 40
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"><text>hello</text></svg>'
HTML = b"<!doctype html><script>alert(1)</script>"
GIF = b"GIF89a" + b"\x00" * 40


def owner() -> TestClient:
    """A browser that is logged in to ParcelHub."""
    c = TestClient(app)
    if c.get("/api/status").json()["setup_needed"]:
        c.post("/api/setup", json={"code": ensure_setup_code(), "password": "secret1"})
    c.post("/api/login", json={"password": "secret1"})
    assert c.get("/api/packages").status_code == 200
    return c


def package(number: str) -> int:
    return tracker.add_package(number, title="Lamp")[0]["id"]


def files() -> set[str]:
    return {f.name for f in photos.DIR.iterdir()} if photos.DIR.exists() else set()


def test_a_picture_is_kept_shown_and_deleted():
    c, pid = owner(), package("LP00700000004001")
    assert c.get(f"/api/packages/{pid}").json()["package"]["photos"] == []

    before = files()
    made = c.post(f"/api/packages/{pid}/photos", content=JPEG, headers={"Content-Type": "image/jpeg"})
    assert made.status_code == 200
    photo = made.json()["photo"]
    assert photo["size"] == len(JPEG) and [p["id"] for p in made.json()["photos"]] == [photo["id"]]
    assert [p["id"] for p in c.get(f"/api/packages/{pid}").json()["package"]["photos"]] == [photo["id"]]
    # Its file has a name made up here, and nothing of what the sender called it.
    new = files() - before
    assert len(new) == 1 and photos._NAME.match(next(iter(new)))

    got = c.get(f"/api/packages/{pid}/photos/{photo['id']}")
    assert got.status_code == 200 and got.content == JPEG and got.headers["content-type"] == "image/jpeg"
    # Opened by itself it is a picture and nothing else, and the browser asks before it shows its own copy.
    assert got.headers["x-content-type-options"] == "nosniff" and "sandbox" in got.headers["content-security-policy"]
    assert got.headers["cache-control"] == "private, no-cache" and got.headers["etag"]
    again = c.get(f"/api/packages/{pid}/photos/{photo['id']}", headers={"If-None-Match": got.headers["etag"]})
    assert again.status_code == 304 and again.content == b""
    # Everything else the server answers is still not kept by the browser at all.
    assert c.get(f"/api/packages/{pid}").headers["cache-control"] == "no-store"

    assert c.delete(f"/api/packages/{pid}/photos/{photo['id']}").json()["photos"] == []
    assert files() == before
    assert c.get(f"/api/packages/{pid}/photos/{photo['id']}").status_code == 404
    assert c.delete(f"/api/packages/{pid}/photos/{photo['id']}").status_code == 404


def test_the_kind_of_a_file_is_told_by_its_first_bytes():
    c, pid = owner(), package("LP00700000004002")
    for data, kind in ((JPEG, "image/jpeg"), (PNG, "image/png"), (WEBP, "image/webp")):
        # What the sender says it is counts for nothing: each is sent here as "text/html".
        made = c.post(f"/api/packages/{pid}/photos", content=data, headers={"Content-Type": "text/html"})
        assert made.status_code == 200, kind
        assert c.get(f"/api/packages/{pid}/photos/{made.json()['photo']['id']}").headers["content-type"] == kind
    before = files()
    # An SVG can run a script when it is opened, so it is not kept, whatever it is sent as. Nor is anything else.
    for data in (SVG, HTML, GIF, b"", b"\xff\xd8"):
        refused = c.post(f"/api/packages/{pid}/photos", content=data, headers={"Content-Type": "image/jpeg"})
        assert refused.status_code == 415, data[:12]
    assert files() == before and len(c.get(f"/api/packages/{pid}").json()["package"]["photos"]) == 3


def test_a_picture_has_limits():
    c, pid = owner(), package("LP00700000004003")
    before = files()
    too_big = JPEG + b"\x00" * photos.MAX_BYTES
    assert c.post(f"/api/packages/{pid}/photos", content=too_big).status_code == 413
    assert files() == before
    for _ in range(photos.MAX_EACH):
        assert c.post(f"/api/packages/{pid}/photos", content=PNG).status_code == 200
    assert c.post(f"/api/packages/{pid}/photos", content=PNG).status_code == 409
    assert len(files() - before) == photos.MAX_EACH
    assert c.post("/api/packages/987654/photos", content=PNG).status_code == 404     # no such package


def test_only_the_reader_reaches_the_pictures():
    c, pid = owner(), package("LP00700000004004")
    photo = c.post(f"/api/packages/{pid}/photos", content=JPEG).json()["photo"]["id"]
    stranger = TestClient(app)
    assert stranger.get(f"/api/packages/{pid}/photos/{photo}").status_code == 401
    assert stranger.post(f"/api/packages/{pid}/photos", content=JPEG).status_code == 401
    assert stranger.delete(f"/api/packages/{pid}/photos/{photo}").status_code == 401
    # The phone helper's key opens the inbox and nothing else: not the pictures either.
    key = c.post("/api/helper/key", json={"name": "A phone"}).json()
    h = {"Authorization": f"Bearer {key['key']}"}
    assert stranger.get("/api/inbox/ping", headers=h).status_code == 200
    assert stranger.get(f"/api/packages/{pid}/photos/{photo}", headers=h).status_code == 401
    assert stranger.post(f"/api/packages/{pid}/photos", content=JPEG, headers=h).status_code == 401
    c.delete(f"/api/helper/key/{key['id']}")
    # A picture is reached through its own package only.
    other = package("LP00700000004005")
    assert c.get(f"/api/packages/{other}/photos/{photo}").status_code == 404
    assert c.delete(f"/api/packages/{other}/photos/{photo}").status_code == 404
    assert c.get(f"/api/packages/{pid}/photos/{photo}").status_code == 200


def test_a_deleted_package_takes_its_pictures_along():
    c, pid = owner(), package("LP00700000004006")
    keep = package("LP00700000004007")
    kept = c.post(f"/api/packages/{keep}/photos", content=WEBP).json()["photo"]["id"]
    before = files()
    for data in (JPEG, PNG):
        assert c.post(f"/api/packages/{pid}/photos", content=data).status_code == 200
    assert len(files() - before) == 2
    assert c.delete(f"/api/packages/{pid}").status_code == 200
    assert files() == before and not db.query("SELECT 1 AS x FROM photos WHERE package_id = ?", (pid,))
    assert c.get(f"/api/packages/{keep}/photos/{kept}").content == WEBP      # the other package's picture is untouched


def test_a_name_that_is_not_ours_is_never_opened():
    pid = package("LP00700000004008")
    with db.tx() as c:      # a row that somebody wrote by hand, pointing outside the folder
        c.execute("INSERT INTO photos(package_id, file, mime, size, created_at) VALUES(?,?,?,?,?)",
                  (pid, "../parcelhub.db", "image/jpeg", 1, db.now_iso()))
        bad = c.execute("SELECT last_insert_rowid()").fetchone()[0]
    assert photos.read(pid, bad) is None
    assert photos.delete(pid, bad) is True and db.DB_PATH.exists()          # the row goes, the file it named stays
