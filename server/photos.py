"""Pictures the reader keeps with a package: the courier's photo of the delivery, a receipt, the label.

The reader adds them. ParcelHub never fetches a picture, or anything else, from a link in a message or an
email: the reader opens the courier's page himself and saves what he wants to keep (CLAUDE.md, the section on
requests to pay and scams, says why no link from a message is opened).

A picture is a file in data/photos under a name made up here, never the name it came with. Only JPEG, PNG and
WebP are kept, and which of them a file is, is told by its first bytes and not by what its sender says: an SVG
can run a script when it is opened, and anything else is no picture a browser shows.
"""
import logging
import re
import secrets

from . import db

log = logging.getLogger("parcelhub")
DIR = db.DATA_DIR / "photos"
MAX_BYTES = 6 * 1024 * 1024     # the app makes a picture smaller before it sends it; this is the ceiling for any sender
MAX_EACH = 12                   # pictures of one package
_NAME = re.compile(r"^[0-9a-f]{24}\.(?:jpg|png|webp)$")


class NotAPicture(ValueError):
    """Not one of the kinds that are kept."""


class TooMany(ValueError):
    """The package has as many pictures as one may have."""


def kind_of(data: bytes) -> tuple[str, str] | None:
    """What a file is, by its first bytes: (its type for a browser, the ending of its file's name)."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg", "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png", "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    return None


def list_of(pid: int) -> list[dict]:
    return db.query("SELECT id, size, created_at FROM photos WHERE package_id = ? ORDER BY id", (pid,))


def add(pid: int, data: bytes) -> dict:
    """Keeps this picture with the package. Raises NotAPicture or TooMany."""
    kind = kind_of(data)
    if not kind or len(data) > MAX_BYTES:
        raise NotAPicture()
    if db.one("SELECT COUNT(*) AS n FROM photos WHERE package_id = ?", (pid,))["n"] >= MAX_EACH:
        raise TooMany()
    mime, ending = kind
    name = f"{secrets.token_hex(12)}.{ending}"
    with db.tx() as c:
        cur = c.execute("INSERT INTO photos(package_id, file, mime, size, created_at) VALUES(?,?,?,?,?)",
                        (pid, name, mime, len(data), db.now_iso()))
        photo_id = cur.lastrowid
    try:
        DIR.mkdir(parents=True, exist_ok=True)
        (DIR / name).write_bytes(data)
    except OSError:
        with db.tx() as c:      # no file, no picture
            c.execute("DELETE FROM photos WHERE id = ?", (photo_id,))
        raise
    return db.one("SELECT id, size, created_at FROM photos WHERE id = ?", (photo_id,))


def read(pid: int, photo_id: int) -> tuple[bytes, str, str] | None:
    """A picture of this package: (its bytes, its type, a tag that stays the same as long as the picture does)."""
    row = db.one("SELECT file, mime FROM photos WHERE id = ? AND package_id = ?", (photo_id, pid))
    if not row or not _NAME.match(row["file"]):
        return None
    try:
        return (DIR / row["file"]).read_bytes(), row["mime"], f'"{row["file"][:24]}"'
    except OSError:
        return None


def _remove(name: str) -> None:
    if _NAME.match(name):
        try:
            (DIR / name).unlink(missing_ok=True)
        except OSError as e:
            log.warning("A picture's file could not be removed: %s", e)


def delete(pid: int, photo_id: int) -> bool:
    row = db.one("SELECT file FROM photos WHERE id = ? AND package_id = ?", (photo_id, pid))
    if not row:
        return False
    with db.tx() as c:
        c.execute("DELETE FROM photos WHERE id = ?", (photo_id,))
    _remove(row["file"])
    return True


def forget(pid: int) -> None:
    """The package is deleted: its pictures go with it."""
    rows = db.query("SELECT file FROM photos WHERE package_id = ?", (pid,))
    with db.tx() as c:
        c.execute("DELETE FROM photos WHERE package_id = ?", (pid,))
    for row in rows:
        _remove(row["file"])
