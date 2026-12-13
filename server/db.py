"""SQLite storage. One file in the data folder, no database server needed."""
import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path(os.environ.get("PARCELHUB_DATA", Path(__file__).resolve().parent.parent / "data"))
DB_PATH = DATA_DIR / "parcelhub.db"

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS packages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    tracking_number TEXT NOT NULL UNIQUE,
    title           TEXT,
    store           TEXT,
    carrier         TEXT,
    carrier_code    TEXT,
    status          TEXT NOT NULL DEFAULT 'pending',
    sub_status      TEXT,
    last_event      TEXT,
    last_location   TEXT,
    last_event_time TEXT,
    eta_from        TEXT,
    eta_to          TEXT,
    origin_country  TEXT,
    dest_country    TEXT,
    source          TEXT NOT NULL DEFAULT 'manual',
    email_subject   TEXT,
    order_date      TEXT,
    provider        TEXT,
    registered      INTEGER NOT NULL DEFAULT 0,
    last_checked    TEXT,
    last_error      TEXT,
    unseen_change   INTEGER NOT NULL DEFAULT 0,
    archived        INTEGER NOT NULL DEFAULT 0,
    delivered_at    TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    package_id  INTEGER NOT NULL REFERENCES packages(id) ON DELETE CASCADE,
    time        TEXT,
    description TEXT NOT NULL,
    location    TEXT,
    status      TEXT,
    carrier     TEXT,
    UNIQUE(package_id, time, description)
);
CREATE INDEX IF NOT EXISTS idx_events_pkg ON events(package_id, time);
CREATE TABLE IF NOT EXISTS photos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    package_id  INTEGER NOT NULL REFERENCES packages(id) ON DELETE CASCADE,
    file        TEXT NOT NULL,
    mime        TEXT NOT NULL,
    size        INTEGER NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_photos_pkg ON photos(package_id);
CREATE TABLE IF NOT EXISTS scanned_emails (
    message_id TEXT PRIMARY KEY,
    scanned_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token      TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    user_agent TEXT
);
CREATE TABLE IF NOT EXISTS kv (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


_conn: sqlite3.Connection | None = None


def conn() -> sqlite3.Connection:
    global _conn
    with _lock:
        if _conn is None:
            _conn = _connect()
            _conn.executescript(SCHEMA)
            _migrate(_conn)
        return _conn


def _migrate(c: sqlite3.Connection) -> None:
    """Add columns introduced after the first release; existing data is kept."""
    cols = {r[1] for r in c.execute("PRAGMA table_info(packages)")}
    if "order_ref" not in cols:
        c.execute("ALTER TABLE packages ADD COLUMN order_ref TEXT")
    if "handle_only" not in cols:
        # 1: a courier told of this parcel by message and gave no number yet. What stands in
        # tracking_number is a name ParcelHub made up, never shown and never looked up.
        c.execute("ALTER TABLE packages ADD COLUMN handle_only INTEGER NOT NULL DEFAULT 0")
    c.commit()


@contextmanager
def tx():
    c = conn()
    with _lock:
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise


def query(sql: str, args=()) -> list[dict]:
    with _lock:
        return [dict(r) for r in conn().execute(sql, args).fetchall()]


def one(sql: str, args=()) -> dict | None:
    rows = query(sql, args)
    return rows[0] if rows else None


def kv_get(key: str, default=None):
    row = one("SELECT value FROM kv WHERE key = ?", (key,))
    return json.loads(row["value"]) if row else default


def kv_set(key: str, value) -> None:
    with tx() as c:
        c.execute(
            "INSERT INTO kv(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value)),
        )
