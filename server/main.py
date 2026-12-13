"""HTTP API + static web app."""
import hashlib
import hmac
import logging
import re
import secrets
import sys
import time
from contextlib import asynccontextmanager
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__, db, gmail, inbox, netinfo, payments, photos, settings, tracker, updater
from .detect import find_tracking_numbers
from . import carriers as carrier_registry
from .providers import get_provider

log = logging.getLogger("parcelhub")
WEB_DIR = Path(__file__).resolve().parent.parent / "web"
COOKIE = "ph_session"
SESSION_DAYS = 180
SETUP_CODE_FILE = db.DATA_DIR / "setup-code.txt"

@asynccontextmanager
async def lifespan(_app):
    db.conn()
    tracker.start_scheduler()
    yield


app = FastAPI(title="ParcelHub", version=__version__, docs_url=None, redoc_url=None, lifespan=lifespan)


# ---------------- auth ----------------

def hash_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${h.hex()}"


def check_password(pw: str, stored: str) -> bool:
    try:
        _, salt, h = stored.split("$")
        calc = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
        return hmac.compare_digest(calc.hex(), h)
    except Exception:
        return False


def setup_needed() -> bool:
    return not settings.get("password_hash")


def ensure_setup_code() -> str | None:
    """First run: a one-time code is printed in the server window, so only
    the person at the computer can create the password."""
    if not setup_needed():
        if SETUP_CODE_FILE.exists():
            SETUP_CODE_FILE.unlink()
        return None
    if SETUP_CODE_FILE.exists():
        return SETUP_CODE_FILE.read_text().strip()
    code = f"{secrets.randbelow(10**6):06d}"
    db.DATA_DIR.mkdir(parents=True, exist_ok=True)
    SETUP_CODE_FILE.write_text(code)
    return code


_failed: dict[str, list[float]] = defaultdict(list)


def _throttle(ip: str) -> None:
    now = time.time()
    _failed[ip] = [t for t in _failed[ip] if now - t < 300]
    if len(_failed[ip]) >= 8:
        raise HTTPException(429, "Too many attempts. Wait a few minutes.")


def _new_session(resp: Response, request: Request) -> None:
    token = secrets.token_urlsafe(32)
    with db.tx() as c:
        c.execute("INSERT INTO sessions(token, created_at, user_agent) VALUES(?,?,?)",
                  (hashlib.sha256(token.encode()).hexdigest(), db.now_iso(),
                   (request.headers.get("user-agent") or "")[:200]))
    resp.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, samesite="lax",
                    secure=request.url.scheme == "https")


def _token_ok(request: Request) -> bool:
    """AI agents and scripts authenticate with  Authorization: Bearer <token>."""
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return False
    digest = hashlib.sha256(auth[7:].strip().encode()).hexdigest()
    for t in db.kv_get("api_tokens", []):
        if hmac.compare_digest(t["hash"], digest):
            return True
    return False


def _logged_in(request: Request) -> bool:
    if _token_ok(request):
        return True
    token = request.cookies.get(COOKIE)
    if not token:
        return False
    return db.one("SELECT 1 FROM sessions WHERE token = ?",
                  (hashlib.sha256(token.encode()).hexdigest(),)) is not None


OPEN_PATHS = {"/api/status", "/api/login", "/api/setup"}


@app.middleware("http")
async def auth_guard(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/inbox"):
        # The helper app's own key opens this door and no other.
        if not (_helper_ok(request) or _logged_in(request)):
            return JSONResponse({"detail": "This key is not connected to ParcelHub"}, status_code=401)
    elif path.startswith("/api/") and path not in OPEN_PATHS and not _logged_in(request):
        return JSONResponse({"detail": "Not logged in"}, status_code=401)
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    if path.startswith("/api/"):
        resp.headers.setdefault("Cache-Control", "no-store")     # a picture says for itself how it may be kept
    return resp


class SetupIn(BaseModel):
    code: str
    password: str


class LoginIn(BaseModel):
    password: str


class PasswordIn(BaseModel):
    current: str
    new: str


@app.get("/api/status")
def status(request: Request):
    return {"version": __version__, "setup_needed": setup_needed(), "logged_in": _logged_in(request),
            "language": settings.get("language"),
            # The app tells its time zone once; this asks for it again after a move to a new server.
            "needs_timezone": not settings.get("timezone")}


@app.post("/api/setup")
def setup(body: SetupIn, request: Request, response: Response):
    ip = request.client.host if request.client else "?"
    _throttle(ip)
    if not setup_needed():
        raise HTTPException(400, "Already set up")
    code = ensure_setup_code()
    if not code or not hmac.compare_digest(body.code.strip(), code):
        _failed[ip].append(time.time())
        raise HTTPException(403, "Wrong setup code. Look at the server window.")
    if len(body.password) < 6:
        raise HTTPException(400, "Use at least 6 characters")
    settings.update({"password_hash": hash_password(body.password)})
    ensure_setup_code()  # removes the code file
    _new_session(response, request)
    return {"ok": True}


@app.post("/api/login")
def login(body: LoginIn, request: Request, response: Response):
    ip = request.client.host if request.client else "?"
    _throttle(ip)
    stored = settings.get("password_hash")
    if not stored or not check_password(body.password, stored):
        _failed[ip].append(time.time())
        raise HTTPException(403, "Wrong password")
    _new_session(response, request)
    return {"ok": True}


@app.post("/api/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(COOKIE)
    if token:
        with db.tx() as c:
            c.execute("DELETE FROM sessions WHERE token = ?", (hashlib.sha256(token.encode()).hexdigest(),))
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.post("/api/password")
def change_password(body: PasswordIn, request: Request):
    _cookie_only(request)
    if not check_password(body.current, settings.get("password_hash")):
        raise HTTPException(403, "Current password is wrong")
    if len(body.new) < 6:
        raise HTTPException(400, "Use at least 6 characters")
    settings.update({"password_hash": hash_password(body.new)})
    return {"ok": True}


# ---------------- packages ----------------

class PackageIn(BaseModel):
    tracking_number: str
    title: str | None = None
    store: str | None = None


class PackagePatch(BaseModel):
    title: str | None = None
    store: str | None = None
    archived: bool | None = None


class TextIn(BaseModel):
    text: str


@app.get("/api/packages")
def packages(archived: bool = False):
    items = tracker.list_packages(include_archived=archived)
    if archived:
        items = [p for p in items if p["archived"]]
    return {"packages": items, "last_refresh": db.kv_get("last_refresh"),
            "provider": get_provider().name, "asked_elsewhere": inbox.asked_elsewhere()}


@app.post("/api/packages")
def add(body: PackageIn):
    try:
        pkg, created = tracker.add_package(body.tracking_number, title=(body.title or "").strip() or None,
                                           store=(body.store or "").strip() or None)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if created:
        tracker.refresh([pkg["id"]])
    return {"package": tracker.get_package(pkg["id"]), "created": created}


@app.post("/api/extract")
def extract(body: TextIn):
    """Paste any text (an SMS, an email) and get the tracking numbers in it."""
    return {"numbers": find_tracking_numbers(body.text[:50000])}


@app.get("/api/packages/{pid}")
def get_one(pid: int):
    pkg = tracker.get_package(pid)
    if not pkg:
        raise HTTPException(404, "Not found")
    if pkg["unseen_change"]:
        tracker.update_package(pid, {"unseen_change": 0})
    return {"package": pkg}


@app.patch("/api/packages/{pid}")
def patch(pid: int, body: PackagePatch):
    changes = body.model_dump(exclude_none=True)
    if "archived" in changes:
        changes["archived"] = 1 if changes["archived"] else 0
    tracker.update_package(pid, changes)
    return {"package": tracker.get_package(pid)}


@app.delete("/api/packages/{pid}")
def delete(pid: int):
    tracker.delete_package(pid)
    return {"ok": True}


# ---------------- pictures of a package ----------------

@app.post("/api/packages/{pid}/photos")
async def add_photo(pid: int, request: Request):
    """Keeps a picture with a package. The body is the picture itself: JPEG, PNG or WebP (photos.py)."""
    if not db.one("SELECT 1 AS x FROM packages WHERE id = ?", (pid,)):
        raise HTTPException(404, "Not found")
    data = bytearray()
    async for chunk in request.stream():        # read with a limit: a length that the sender states proves nothing
        data += chunk
        if len(data) > photos.MAX_BYTES:
            raise HTTPException(413, "The picture is too large")
    try:
        photo = photos.add(pid, bytes(data))
    except photos.NotAPicture:
        raise HTTPException(415, "Not a picture ParcelHub keeps (JPEG, PNG or WebP)")
    except photos.TooMany:
        raise HTTPException(409, f"A package keeps up to {photos.MAX_EACH} pictures")
    return {"photo": photo, "photos": photos.list_of(pid)}


@app.get("/api/packages/{pid}/photos/{photo_id}")
def get_photo(pid: int, photo_id: int, request: Request):
    got = photos.read(pid, photo_id)
    if not got:
        raise HTTPException(404, "Not found")
    data, mime, tag = got
    headers = {
        # The browser may keep it, but asks each time whether it may show it: after signing out it may not.
        "Cache-Control": "private, no-cache",
        "ETag": tag,
        "Content-Disposition": "inline",
        # Opened by itself it is a picture and nothing else.
        "Content-Security-Policy": "default-src 'none'; sandbox",
    }
    if request.headers.get("if-none-match") == tag:
        return Response(status_code=304, headers=headers)
    return Response(content=data, media_type=mime, headers=headers)


@app.delete("/api/packages/{pid}/photos/{photo_id}")
def delete_photo(pid: int, photo_id: int):
    if not photos.delete(pid, photo_id):
        raise HTTPException(404, "Not found")
    return {"photos": photos.list_of(pid)}


class PaidIn(BaseModel):
    paid: bool = True


@app.post("/api/packages/{pid}/paid")
def paid(pid: int, body: PaidIn):
    """ "I've paid" on a package that was asked for tax or a fee, or taking that back."""
    if not tracker.get_package(pid):
        raise HTTPException(404, "Not found")
    tracker.mark_paid(pid, body.paid)
    return {"package": tracker.get_package(pid)}


@app.delete("/api/packages/{pid}/payment")
def forget_payment(pid: int):
    """Take a request to pay out of a package's journey ("this is a scam")."""
    if not tracker.get_package(pid):
        raise HTTPException(404, "Not found")
    tracker.forget_request(pid)
    return {"package": tracker.get_package(pid)}


@app.post("/api/packages/{pid}/refresh")
def refresh_one(pid: int):
    res = tracker.refresh([pid])
    return {"result": res, "package": tracker.get_package(pid)}


@app.post("/api/refresh")
def refresh_all():
    return tracker.refresh()


# ---------------- settings ----------------

@app.get("/api/settings")
def get_settings():
    data = settings.public_view()
    data["active_provider"] = get_provider().name
    data["last_gmail_scan"] = db.kv_get("last_gmail_scan")
    data["last_gmail_error"] = db.kv_get("last_gmail_error")
    data["countries"] = payments.COUNTRIES   # the countries whose post office is on the list (payees.py)
    data["country_guess"] = settings.guess_home()   # what "automatic" comes to, for showing it beside the choice
    return data


@app.put("/api/settings")
def put_settings(body: dict, request: Request):
    _cookie_only(request)
    allowed = {"provider", "seventeentrack_key", "ship24_key", "gmail_address", "gmail_app_password",
               "gmail_scan_days", "gmail_auto_scan", "gmail_photos", "refresh_hours", "language", "country", "timezone",
               "utc_offset"}
    changes = {}
    for k, v in body.items():
        if k not in allowed:
            continue
        if k in settings.SECRET_KEYS and v is None:
            continue
        if isinstance(v, str):
            v = v.strip()
        if k in ("gmail_scan_days", "refresh_hours"):
            v = max(1, min(int(v), 365 if k == "gmail_scan_days" else 48))
        if k == "gmail_photos":
            v = v is True
        if k == "provider" and v not in ("auto", "17track", "ship24", "demo"):
            raise HTTPException(400, "Unknown provider")
        if k == "country":
            v = str(v or "").upper()
            if v and not re.fullmatch(r"[A-Z]{2}", v):
                raise HTTPException(400, "Unknown country")
        if k == "timezone":      # "Asia/Jerusalem", as the browser names it
            v = str(v or "")
            if v and not re.fullmatch(r"[A-Za-z0-9_+\-]{1,32}(?:/[A-Za-z0-9_+\-]{1,32}){0,2}", v):
                raise HTTPException(400, "Unknown time zone")
        if k == "utc_offset":    # minutes east of UTC
            if isinstance(v, bool) or not isinstance(v, int) or not -14 * 60 <= v <= 14 * 60:
                raise HTTPException(400, "Unknown time zone")
        changes[k] = v
    if "gmail_address" in changes and changes["gmail_address"] == "":
        changes["gmail_app_password"] = ""
    photos_on = changes.get("gmail_photos") is True and not settings.get("gmail_photos")
    settings.update(changes)
    if photos_on:
        gmail.read_again()      # the emails that are here already have their photos taken at the next reading
    return get_settings()


@app.get("/api/provider")
def provider_info():
    p = get_provider()
    return {"name": p.name, "quota": p.quota()}


@app.post("/api/gmail/test")
def gmail_test():
    cfg = settings.get_all()
    if not cfg.get("gmail_address") or not cfg.get("gmail_app_password"):
        raise HTTPException(400, "Add the Gmail address and app password first")
    try:
        gmail.test_login(cfg["gmail_address"], cfg["gmail_app_password"])
    except Exception as e:
        log.warning("Gmail test failed: %s", e)
        detail = str(e)
        if "Application-specific password required" in detail:
            msg = "Google wants an app password here, not your normal Gmail password."
        elif "Invalid credentials" in detail or "AUTHENTICATIONFAILED" in detail:
            msg = "Gmail login failed: the address or the app password is wrong."
        else:
            msg = f"Gmail login failed: {detail[:150]}"
        raise HTTPException(400, msg)
    return {"ok": True}


@app.post("/api/gmail/scan")
def gmail_scan(days: int | None = None):
    res = gmail.scan(days)
    if not res.get("ok"):
        raise HTTPException(400, res.get("error", "Scan failed"))
    return res


# ---------------- updates ----------------

@app.get("/api/update")
def update_check(force: bool = False):
    res = updater.check(force=force)
    res.update(updater.status())
    return res


@app.post("/api/update")
def update_apply(request: Request):
    _cookie_only(request)
    res = updater.apply()
    if not res.get("ok"):
        raise HTTPException(400, res.get("error"))
    return res


# ---------------- direct carriers ----------------

class KeyIn(BaseModel):
    key: str = ""


@app.get("/api/carriers")
def list_carriers():
    out = []
    for c in carrier_registry.all_carriers(reload=True).values():
        info = c.info()
        info["key_set"] = bool(carrier_registry.key_for(c))
        out.append(info)
    return {"carriers": out, "errors": carrier_registry.load_errors()}


@app.put("/api/carriers/{cid}/key")
def set_carrier_key(cid: str, body: KeyIn, request: Request):
    _cookie_only(request)
    if cid not in carrier_registry.all_carriers():
        raise HTTPException(404, "Unknown carrier")
    keys = dict(settings.get("carrier_keys") or {})
    if body.key.strip():
        keys[cid] = body.key.strip()
    else:
        keys.pop(cid, None)
    settings.update({"carrier_keys": keys})
    return {"ok": True}


# ---------------- search (used by the AI-agent plugin) ----------------

@app.get("/api/search")
def search(q: str = "", include_archived: bool = True):
    """Find packages by name, store, tracking number, carrier, email subject or event text."""
    words = [w.lower() for w in q.split() if w.strip()]
    pkgs = tracker.list_packages(include_archived=include_archived)
    if not words:
        return {"packages": pkgs}
    out = []
    for p in pkgs:
        hay = " ".join(str(p.get(k) or "") for k in
                       ("title", "store", "tracking_number", "carrier", "email_subject", "last_event",
                        "last_location", "status")).lower()
        if not all(w in hay for w in words):
            ev = db.query("SELECT description, location FROM events WHERE package_id = ?", (p["id"],))
            hay += " " + " ".join(f"{e['description']} {e['location'] or ''}" for e in ev).lower()
        if all(w in hay for w in words):
            out.append(p)
    return {"packages": out}


# ---------------- API tokens for AI agents ----------------

class TokenIn(BaseModel):
    name: str


def _cookie_only(request: Request) -> None:
    # Tokens can't create or delete tokens: only someone logged in to the app can.
    if request.headers.get("authorization"):
        raise HTTPException(403, "Manage tokens from the ParcelHub app")


@app.get("/api/tokens")
def list_tokens(request: Request):
    _cookie_only(request)
    return {"tokens": [{"id": t["id"], "name": t["name"], "created_at": t["created_at"], "hint": t["hint"]}
                       for t in db.kv_get("api_tokens", [])]}


@app.post("/api/tokens")
def create_token(body: TokenIn, request: Request):
    _cookie_only(request)
    token = "ph_" + secrets.token_urlsafe(32)
    tokens = db.kv_get("api_tokens", [])
    item = {"id": secrets.token_hex(6), "name": (body.name or "AI agent").strip()[:60],
            "created_at": db.now_iso(), "hint": token[-4:],
            "hash": hashlib.sha256(token.encode()).hexdigest()}
    tokens.append(item)
    db.kv_set("api_tokens", tokens)
    # The full token is shown once and never stored in readable form.
    return {"token": token, "id": item["id"], "name": item["name"]}


@app.delete("/api/tokens/{tid}")
def delete_token(tid: str, request: Request):
    _cookie_only(request)
    db.kv_set("api_tokens", [t for t in db.kv_get("api_tokens", []) if t["id"] != tid])
    return {"ok": True}


# ---------------- messages from the phone (the ParcelHub Helper app) ----------------
#
# The helper forwards delivery text messages. It gets a key of its own that opens
# /api/inbox and nothing else: it cannot read packages, settings or anything about you.

class HelperKeyIn(BaseModel):
    name: str | None = None


class InboxIn(BaseModel):
    text: str
    source: str = "sms"         # "sms" or "notification"
    app: str | None = None      # for a notification: the app that showed it
    sender: str | None = None
    time: int | None = None     # when it arrived on the phone, in milliseconds


HELPER_LINK_MINUTES = 10  # a connect link that no phone used stops working after this long


def _link_expired(key: dict) -> bool:
    """A key that was made by the connect button but never reached a helper app."""
    if key.get("last_seen"):
        return False
    try:
        age = datetime.now(timezone.utc) - datetime.fromisoformat(key["created_at"])
    except (KeyError, ValueError):
        return True
    return age > timedelta(minutes=HELPER_LINK_MINUTES)


def _helper_ok(request: Request) -> bool:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return False
    digest = hashlib.sha256(auth[7:].strip().encode()).hexdigest()
    keys = db.kv_get("helper_keys", [])
    for k in keys:
        if hmac.compare_digest(k["hash"], digest):
            if _link_expired(k):
                return False
            now = db.now_iso()
            if (k.get("last_seen") or "")[:16] != now[:16]:  # note it at most once a minute
                k["last_seen"] = now
                db.kv_set("helper_keys", keys)
            return True
    return False


@app.get("/api/helper")
def helper_state(request: Request):
    _cookie_only(request)
    # A phone is listed once its helper app has really been in touch, not when the button was pressed.
    return {"phones": [{"id": k["id"], "name": k["name"], "created_at": k["created_at"],
                        "last_seen": k["last_seen"]} for k in db.kv_get("helper_keys", []) if k.get("last_seen")],
            "recent": inbox.recent()}


@app.post("/api/helper/key")
def helper_key_create(body: HelperKeyIn, request: Request):
    _cookie_only(request)
    key = "phh_" + secrets.token_urlsafe(32)
    # A key that no phone ever used (the button was pressed where the helper isn't installed) is dropped.
    keys = [k for k in db.kv_get("helper_keys", []) if k.get("last_seen")]
    item = {"id": secrets.token_hex(6), "name": (body.name or "Phone").strip()[:60] or "Phone",
            "created_at": db.now_iso(), "last_seen": None,
            "hash": hashlib.sha256(key.encode()).hexdigest()}
    keys.append(item)
    db.kv_set("helper_keys", keys[-10:])
    # Handed to the helper app once; only its fingerprint is kept here.
    return {"key": key, "id": item["id"]}


@app.delete("/api/helper/key/{kid}")
def helper_key_delete(kid: str, request: Request):
    _cookie_only(request)
    db.kv_set("helper_keys", [k for k in db.kv_get("helper_keys", []) if k["id"] != kid])
    return {"ok": True}


@app.delete("/api/helper/recent")
def helper_recent_clear(request: Request):
    _cookie_only(request)
    inbox.clear_recent()
    return {"ok": True}


@app.get("/api/inbox/ping")
def inbox_ping():
    """The helper's "test connection" button."""
    return {"ok": True, "name": "ParcelHub", "version": __version__}


@app.post("/api/inbox")
def inbox_post(body: InboxIn):
    out = inbox.handle(source=body.source, app=body.app, sender=body.sender,
                       text=body.text[:inbox.MAX_TEXT * 2], when=inbox.to_iso(body.time))
    if out["result"] == "added" and out["package_id"]:
        tracker.refresh_async([out["package_id"]])  # look the new package up without making the phone wait
    return out


# ---------------- addresses & QR ----------------

@app.get("/api/info")
def info(request: Request):
    port = request.url.port or (443 if request.url.scheme == "https" else 80)
    data = netinfo.addresses(port)
    data["version"] = __version__
    data["current"] = str(request.base_url).rstrip("/")
    data["local_url"] = f"http://localhost:{port}"
    data["python"] = sys.executable
    data["mcp_script"] = str(Path(__file__).resolve().parent.parent / "parcelhub_mcp.py")
    return data


@app.get("/api/qr")
def qr(text: str):
    import io

    import segno
    if len(text) > 300:
        raise HTTPException(400, "Too long")
    buf = io.BytesIO()
    segno.make(text, error="m").save(buf, kind="svg", scale=6, border=2, dark="#1d1f23", light="#ffffff")
    return Response(buf.getvalue(), media_type="image/svg+xml")


# ---------------- web app ----------------

PAGE_FILES = ("style.css", "i18n.js", "app.js")


@app.get("/")
def index():
    # The files the page loads get an address that changes whenever they change
    # ("/app.js?v=0.7.1-1765181234"), so no browser can keep running an old copy after an update.
    html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    for name in PAGE_FILES:
        try:
            stamp = int((WEB_DIR / name).stat().st_mtime)
        except OSError:
            continue
        html = html.replace(f'"/{name}"', f'"/{name}?v={__version__}-{stamp}"')
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@app.get("/sw.js")
def service_worker():
    return FileResponse(WEB_DIR / "sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})


class WebFiles(StaticFiles):
    """The app's own files. "no-cache" = the browser must ask "has it changed?" before reusing a copy.
    Without it browsers guess, and after an update a phone could show the old app for up to an hour."""

    async def get_response(self, path: str, scope):
        resp = await super().get_response(path, scope)
        resp.headers.setdefault("Cache-Control", "no-cache")
        return resp


app.mount("/", WebFiles(directory=WEB_DIR), name="web")

