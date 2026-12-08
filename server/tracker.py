"""Core logic: add packages, refresh them from the provider, background schedule."""
import logging
import threading
import time
from datetime import datetime, timedelta, timezone

from . import db, phases, settings
from . import statuses as S
from .detect import guess_carrier, normalize
from . import carriers, email_tracking
from .providers import ProviderError, TrackResult, get_providers

log = logging.getLogger("parcelhub")
_refresh_lock = threading.Lock()


def get_package(pid: int) -> dict | None:
    pkg = db.one("SELECT * FROM packages WHERE id = ?", (pid,))
    if pkg:
        pkg["events"] = db.query(
            "SELECT time, description, location, status, carrier FROM events "
            "WHERE package_id = ? ORDER BY COALESCE(time, '') DESC, id DESC", (pid,))
        for e in pkg["events"]:
            # for the icon next to the step, and for its name in the reader's language
            e["kind"] = phases.kind_of(e["description"], e["status"])
            e["phase"] = phases.phase_of_kind(e["kind"], e["status"])
        # The order is at least as old as the first email about it: the confirmation often comes
        # days before the email that brings the tracking number, which is the one that adds the package.
        mails = [e["time"] for e in pkg["events"] if e["time"] and (e["description"] or "").startswith("✉")]
        if mails and (not pkg["order_date"] or min(mails)[:10] < pkg["order_date"]):
            pkg["order_date"] = min(mails)[:10]
        _name_last_step(pkg)
    return pkg


def _name_last_step(pkg: dict) -> dict:
    """Says what kind of step the latest one is, so a card can name it in the reader's language."""
    pkg["last_kind"] = phases.kind_of(pkg["last_event"], pkg["status"]) if pkg.get("last_event") else None
    return pkg


def list_packages(include_archived: bool = False) -> list[dict]:
    sql = "SELECT * FROM packages"
    if not include_archived:
        sql += " WHERE archived = 0"
    return [_name_last_step(p) for p in db.query(sql + " ORDER BY COALESCE(last_event_time, created_at) DESC")]


def add_package(number: str, title: str | None = None, store: str | None = None,
                source: str = "manual", email_subject: str | None = None,
                order_date: str | None = None, carrier: str | None = None) -> tuple[dict, bool]:
    """Returns (package, created). Existing numbers are returned untouched."""
    n = normalize(number)
    if not (6 <= len(n) <= 40):
        raise ValueError("That doesn't look like a tracking number")
    existing = db.one("SELECT * FROM packages WHERE tracking_number = ?", (n,))
    if existing:
        return existing, False
    now = db.now_iso()
    with db.tx() as c:
        cur = c.execute(
            "INSERT INTO packages(tracking_number, title, store, carrier, source, email_subject, "
            "order_date, status, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (n, title, store, carrier or guess_carrier(n), source, email_subject,
             order_date, S.PENDING, now, now),
        )
        pid = cur.lastrowid
    return db.one("SELECT * FROM packages WHERE id = ?", (pid,)), True


def update_package(pid: int, fields: dict) -> None:
    allowed = {k: v for k, v in fields.items() if k in {"title", "store", "archived", "unseen_change", "carrier"}}
    if not allowed:
        return
    allowed["updated_at"] = db.now_iso()
    sets = ", ".join(f"{k} = ?" for k in allowed)
    with db.tx() as c:
        c.execute(f"UPDATE packages SET {sets} WHERE id = ?", (*allowed.values(), pid))


def delete_package(pid: int) -> None:
    with db.tx() as c:
        c.execute("DELETE FROM packages WHERE id = ?", (pid,))


def _apply(pkg: dict, res: TrackResult, provider_name: str) -> None:
    now = db.now_iso()
    status = res.status
    if pkg["status"] == S.DELIVERED and status != S.DELIVERED and res.pending:
        status = S.DELIVERED  # never lose a delivered state to an empty answer
    events = sorted(res.events, key=lambda e: e.time or "", reverse=True)
    latest = events[0] if events else None

    with db.tx() as c:
        new_events = 0
        for e in res.events:
            cur = c.execute(
                "INSERT OR IGNORE INTO events(package_id, time, description, location, status, carrier) "
                "VALUES(?,?,?,?,?,?)",
                (pkg["id"], e.time, e.description, e.location, e.status, e.carrier))
            new_events += cur.rowcount
        changed = status != pkg["status"] or new_events > 0
        delivered_at = pkg["delivered_at"]
        if status == S.DELIVERED and not delivered_at:
            delivered_at = latest.time if latest and latest.time else now
        c.execute(
            """UPDATE packages SET status=?, sub_status=?, carrier=COALESCE(?, carrier),
               carrier_code=COALESCE(?, carrier_code), last_event=?, last_location=?, last_event_time=?,
               eta_from=?, eta_to=?, origin_country=COALESCE(?, origin_country),
               dest_country=COALESCE(?, dest_country), provider=?, last_checked=?, last_error=NULL,
               delivered_at=?, unseen_change=CASE WHEN ? THEN 1 ELSE unseen_change END, updated_at=?
               WHERE id=?""",
            (status, res.sub_status, res.carrier, res.carrier_code,
             latest.description if latest else pkg["last_event"],
             latest.location if latest else pkg["last_location"],
             latest.time if latest else pkg["last_event_time"],
             res.eta_from, res.eta_to, res.origin_country, res.dest_country,
             provider_name, now, delivered_at, 1 if changed and pkg["status"] != S.PENDING else 0,
             now, pkg["id"]))
    # Email steps (and other sources) may be newer than what the provider knows.
    email_tracking.recompute(pkg["id"])


def refresh(ids: list[int] | None = None) -> dict:
    """Refresh packages. With no ids, refreshes every active (not delivered/archived) package."""
    if not _refresh_lock.acquire(timeout=60):
        return {"ok": False, "error": "A refresh is already running"}
    try:
        if ids:
            marks = ",".join("?" * len(ids))
            pkgs = db.query(f"SELECT * FROM packages WHERE id IN ({marks})", ids)
        else:
            pkgs = db.query("SELECT * FROM packages WHERE archived = 0 AND status != ?", (S.DELIVERED,))
        if not pkgs:
            db.kv_set("last_refresh", db.now_iso())
            return {"ok": True, "checked": 0}

        errors: dict[str, str] = {}
        done: set[str] = set()

        # 1. Carriers that can be asked directly (free, no aggregator quota).
        for p in pkgs:
            num = p["tracking_number"]
            carrier, res = carriers.track_direct(num)
            if res is not None:
                _apply(p, res, f"carrier:{carrier.id}")
                done.add(num)

        # 2. Everything else through the aggregators, falling back to the next one on failure.
        left = [p for p in pkgs if p["tracking_number"] not in done]
        last_error = None
        used = None
        for provider in (get_providers() if left else []):
            try:
                if provider.needs_register:
                    todo = [p["tracking_number"] for p in left
                            if not p["registered"] or p["provider"] != provider.name]
                    if todo:
                        reg = provider.register(todo)
                        with db.tx() as c:
                            for num, err in reg.items():
                                if err:
                                    errors[num] = err
                                else:
                                    c.execute("UPDATE packages SET registered=1, provider=? WHERE tracking_number=?",
                                              (provider.name, num))
                numbers = [p["tracking_number"] for p in left if p["tracking_number"] not in errors]
                results = provider.fetch(numbers) if numbers else {}
            except ProviderError as e:
                log.warning("Provider %s error: %s", provider.name, e)
                last_error = f"{provider.name}: {e}"
                errors.clear()
                continue  # try the next aggregator
            used = provider.name
            for p in left:
                if p["tracking_number"] in results:
                    _apply(p, results[p["tracking_number"]], provider.name)
                    done.add(p["tracking_number"])
            break

        with db.tx() as c:
            for p in pkgs:
                num = p["tracking_number"]
                if num in done:
                    continue
                msg = errors.get(num) or last_error
                if msg:
                    c.execute("UPDATE packages SET last_error=?, last_checked=? WHERE id=?", (msg, db.now_iso(), p["id"]))
        if used is None and last_error and not done:
            return {"ok": False, "error": last_error}
        if not ids:
            db.kv_set("last_refresh", db.now_iso())
        return {"ok": True, "checked": len(pkgs), "provider": used, "direct": len(done), "errors": errors}
    finally:
        _refresh_lock.release()


def refresh_async(ids: list[int]) -> None:
    threading.Thread(target=refresh, args=(ids,), daemon=True).start()


# ---------- background schedule ----------

def _due(key: str, hours: float) -> bool:
    last = db.kv_get(key)
    if not last:
        return True
    try:
        return datetime.now(timezone.utc) - datetime.fromisoformat(last) >= timedelta(hours=hours)
    except ValueError:
        return True


def _loop() -> None:
    from . import gmail
    time.sleep(5)
    while True:
        try:
            cfg = settings.get_all()
            if cfg.get("gmail_auto_scan") and cfg.get("gmail_address") and cfg.get("gmail_app_password") \
                    and _due("last_gmail_scan", 1):
                gmail.scan()
            if _due("last_refresh", max(1, int(cfg.get("refresh_hours") or 6))):
                refresh()
            from . import updater
            if updater.background_check_due():
                updater.check(force=True)
        except Exception:  # keep the scheduler alive no matter what
            log.exception("Background job failed")
        time.sleep(60)


def start_scheduler() -> None:
    threading.Thread(target=_loop, daemon=True, name="parcelhub-scheduler").start()
