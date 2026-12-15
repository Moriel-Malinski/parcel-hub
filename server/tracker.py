"""Core logic: add packages, refresh them from the provider, background schedule."""
import logging
import re
import threading
import time
from datetime import datetime, timedelta, timezone

from . import db, orders, payments, phases, photos, settings
from . import statuses as S
from .detect import guess_carrier, mentions, normalize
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
        home = settings.homes(pkg["dest_country"])
        for e in pkg["events"]:
            # for the icon next to the step, and for its name in the reader's language
            e["kind"] = phases.kind_of(e["description"], e["status"], home)
            e["phase"] = phases.phase_of_kind(e["kind"], e["status"])
        # The order is at least as old as the first email about it: the confirmation often comes
        # days before the email that brings the tracking number, which is the one that adds the package.
        mails = [e["time"] for e in pkg["events"] if e["time"] and (e["description"] or "").startswith("✉")]
        if mails and (not pkg["order_date"] or min(mails)[:10] < pkg["order_date"]):
            pkg["order_date"] = min(mails)[:10]
        _name_last_step(pkg, home)
        # Out of customs the status is "on the way" again. The progress line should not go back for that.
        pkg["past_customs"] = any(e["status"] == S.CUSTOMS or e["kind"] == phases.CUSTOMS_DONE for e in pkg["events"])
        # Which of the six stages each step belongs to (the app shows the journey in chapters), and how far the package is.
        pkg["told_by_messages"] = told_by_messages(pkg)
        pkg["domestic"] = is_domestic(pkg)
        told = phases.stages(pkg["events"][::-1])[::-1]
        for e, stage in zip(pkg["events"], told):
            e["stage"] = stage
        pkg["stage"] = phases.progress(pkg["status"], told[0] if told else None)
        # Tax or a fee that was asked for, with ParcelHub's reading of the request (see payments.py).
        pkg["payment"] = payments.summary(pkg["events"], carrier=pkg["carrier"], delivered_at=pkg["delivered_at"], country=home)
        pkg["photos"] = photos.list_of(pid)     # the pictures the reader keeps with it (photos.py)
    return pkg


def _name_last_step(pkg: dict, home: tuple) -> dict:
    """Says what kind of step the latest one is, so a card can name it in the reader's language."""
    pkg["last_kind"] = phases.kind_of(pkg["last_event"], pkg["status"], home) if pkg.get("last_event") else None
    return pkg


def list_packages(include_archived: bool = False) -> list[dict]:
    sql = "SELECT * FROM packages"
    if not include_archived:
        sql += " WHERE archived = 0"
    items = db.query(sql + " ORDER BY COALESCE(last_event_time, created_at) DESC")
    # Where each parcel is received: its own destination, then the reader's country (asked for once).
    base = settings.homes()
    where = {p["id"]: settings.homes(p["dest_country"], base) for p in items}
    # For the cards: is tax or a fee waiting to be paid, how much, and does the request look honest.
    steps = _money_steps(where)
    been = {e["package_id"] for e in db.query("SELECT DISTINCT package_id FROM events WHERE status = ?", (S.CUSTOMS,))}
    for p in items:
        _name_last_step(p, where[p["id"]])
        p["told_by_messages"] = told_by_messages(p)
    # How far along the six stages. The status says it, except for a parcel that is "on the way" (or has a
    # problem, or whose tracking ran out): its steps say whether it has left the destination's customs and is
    # near. And a delivery that looks as if it stays inside one country does not, if a step tells of customs.
    # The steps of those packages are read, so that a card says what the package's page says (get_package).
    asked = [p["id"] for p in items if p["status"] not in phases._STAGE_OF_STATUS or is_domestic(p)]
    latest, released = _latest_stages(asked, where)
    for p in items:
        p["past_customs"] = p["id"] in been or p["id"] in released or p["last_kind"] == phases.CUSTOMS_DONE
        p["domestic"] = is_domestic(p)
        p["stage"] = phases.progress(p["status"], latest.get(p["id"]))
        mine = steps.get(p["id"])
        full = payments.summary(mine, carrier=p["carrier"], delivered_at=p["delivered_at"], country=where[p["id"]]) if mine else None
        p["payment"] = {k: full[k] for k in ("state", "amount", "verdict")} if full else None
    return items


def _latest_stages(ids: list[int], where: dict[int, tuple]) -> tuple[dict[int, int], set[int]]:
    """For each of these packages, the stage of its latest step (see phases.stages), and which of them
    have a step that tells of the release from customs."""
    out: dict[int, int] = {}
    released: set[int] = set()
    for start in range(0, len(ids), 500):
        part = ids[start:start + 500]
        steps: dict[int, list[dict]] = {}
        for e in db.query("SELECT package_id, description, status FROM events WHERE package_id IN (%s) "
                          "ORDER BY COALESCE(time, ''), id" % ",".join("?" * len(part)), tuple(part)):
            e["kind"] = phases.kind_of(e["description"], e["status"], where.get(e["package_id"], ()))
            steps.setdefault(e["package_id"], []).append(e)
        for pid, mine in steps.items():
            out[pid] = phases.stages(mine)[-1]
            if any(e["kind"] == phases.CUSTOMS_DONE for e in mine):
                released.add(pid)
    return out, released


# Steps that can have to do with a payment: every message and email, "I've paid", and a carrier's step
# that names money. The words are the ones payments.may_concern() looks for, as far as SQL can say them.
_MONEY_WORDS = ("pay", "paid", "pag", "due", "owed", "outstanding", "settle", "fee", "charge", "zahl", "fällig", "paiement", "régl",
                "öde", "Öde", "плат", "Плат", "сплат", "تسديد", "دفع", "سداد", "भुगतान", "支付", "缴", "繳", "付款", "支払", "納付", "결제", "납부",
                "betal", "invoer", "inklaring", "płat", "płac", "apła", "cło", "celn", "avgift", "tull", "תשלו", "לשלם", "שולם", "שולמ", "חוב", "חייב")
_MONEY_SQL = ("SELECT package_id, time, description, status, carrier FROM events WHERE description LIKE ? OR description LIKE ? "
              "OR description = ? OR " + " OR ".join("description LIKE ?" for _ in _MONEY_WORDS)
              + " ORDER BY COALESCE(time, '') DESC, id DESC")


def _money_steps(where: dict[int, tuple]) -> dict[int, list[dict]]:
    """For every package that has any: its steps that may ask for money or say it was paid, newest first, with
    their kinds. `where` says for each package the countries it may be received in."""
    args = (phases.MESSAGE_MARK + "%", phases.EMAIL_MARK + "%", phases.PAID_MARK, *(f"%{w}%" for w in _MONEY_WORDS))
    out: dict[int, list[dict]] = {}
    for e in db.query(_MONEY_SQL, args):
        if e["description"] == phases.PAID_MARK or payments.may_concern(e["description"]):
            e["kind"] = phases.kind_of(e["description"], e["status"], where.get(e["package_id"], ()))
            out.setdefault(e["package_id"], []).append(e)
    return out


def mark_paid(pid: int, paid: bool) -> None:
    """The reader says that the tax or fee was paid, or takes that back. It is kept as a step of the journey."""
    with db.tx() as c:
        c.execute("DELETE FROM events WHERE package_id = ? AND description = ?", (pid, phases.PAID_MARK))
        if paid:
            c.execute("INSERT INTO events(package_id, time, description, location, status, carrier) VALUES(?,?,?,?,?,?)",
                      (pid, db.now_iso(), phases.PAID_MARK, None, None, None))
    email_tracking.recompute(pid)


def forget_request(pid: int) -> bool:
    """Take the newest request to pay out of a package's journey: the reader says it is a scam."""
    steps = db.query("SELECT id, description, status FROM events WHERE package_id = ? "
                     "ORDER BY COALESCE(time, '') DESC, id DESC", (pid,))
    home = settings.homes((db.one("SELECT dest_country FROM packages WHERE id = ?", (pid,)) or {}).get("dest_country"))
    asked = next((e for e in steps if phases.kind_of(e["description"], e["status"], home) in (phases.PAYMENT, phases.SCAM)), None)
    if not asked:
        return False
    with db.tx() as c:
        c.execute("DELETE FROM events WHERE id = ?", (asked["id"],))
        if len(steps) == 1:  # it was the only step: the card must not go on quoting it
            c.execute("UPDATE packages SET last_event = NULL, last_location = NULL, last_event_time = NULL WHERE id = ?", (pid,))
    email_tracking.recompute(pid)
    return True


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
    _join_kept(pid, n)
    return db.one("SELECT * FROM packages WHERE id = ?", (pid,)), True


WAITING_KEY = "payments_waiting"  # requests to pay that named no package of ours (see payments.py)
KEEP_WAITING = 30


def keep_request(when: str, text: str, label: str, status: str | None) -> None:
    """Remember a request to pay for a package that is not here. It joins that package if it is added later."""
    items = [i for i in db.kv_get(WAITING_KEY, []) if i["text"] != text[:300]]
    items.insert(0, {"when": when, "text": text[:300], "label": label, "status": status})
    db.kv_set(WAITING_KEY, items[:KEEP_WAITING])


def _join_kept(pid: int, number: str) -> None:
    """A package was just added: the requests that were kept for its number become steps of its journey."""
    items = db.kv_get(WAITING_KEY, [])
    mine = [i for i in items if mentions(i["text"].upper(), number)]
    if not mine:
        return
    with db.tx() as c:
        for i in mine:
            c.execute("INSERT OR IGNORE INTO events(package_id, time, description, location, status, carrier) VALUES(?,?,?,?,?,?)",
                      (pid, i["when"], phases.MESSAGE_MARK + " " + i["text"], None, i["status"], i["label"]))
    db.kv_set(WAITING_KEY, [i for i in items if i not in mine])
    email_tracking.recompute(pid)


def update_package(pid: int, fields: dict) -> None:
    allowed = {k: v for k, v in fields.items() if k in {"title", "store", "archived", "unseen_change", "carrier"}}
    if not allowed:
        return
    allowed["updated_at"] = db.now_iso()
    sets = ", ".join(f"{k} = ?" for k in allowed)
    with db.tx() as c:
        c.execute(f"UPDATE packages SET {sets} WHERE id = ?", (*allowed.values(), pid))


DISMISSED_KEY = "orders_dismissed"   # orders the reader deleted before they had a parcel number
KEEP_DISMISSED = 200


def delete_package(pid: int) -> None:
    pkg = db.one("SELECT order_ref, store, handle_only FROM packages WHERE id = ?", (pid,))
    photos.forget(pid)      # its pictures are files: they go before the package does
    with db.tx() as c:
        c.execute("DELETE FROM packages WHERE id = ?", (pid,))
    # An order that is deleted while it has no parcel number is not a parcel to the reader (a ticket, a plan,
    # something bought for another address). Its next email must not start it again.
    if pkg and pkg["handle_only"] and pkg["order_ref"]:
        _dismiss(pkg["order_ref"], pkg["store"])


def _dismiss(ref: str, shop: str | None) -> None:
    """Remembers that the order with this number, of this shop, is not wanted here."""
    items = [i for i in db.kv_get(DISMISSED_KEY, []) if (i["ref"], i.get("shop")) != (ref, shop)]
    items.insert(0, {"ref": ref, "shop": shop})
    db.kv_set(DISMISSED_KEY, items[:KEEP_DISMISSED])


def order_dismissed(found: list[str], shop: str | None) -> bool:
    """Is the order that a text with these order numbers, from this shop, is about one that is not wanted here?
    The reader deleted it, or a sender that serves meals told of it (not_a_parcel)."""
    return any(orders.belongs(i["ref"], i.get("shop"), found, shop) for i in db.kv_get(DISMISSED_KEY, []))


def _as_it_began(pid: int) -> bool:
    """Has the reader put nothing of his own into this order? A photo he added says that he wants it."""
    return not photos.list_of(pid)


def not_a_parcel(found: list[str], names: list[str]) -> int:
    """A sender that serves meals tells of these order numbers: each is a meal, not a parcel (orders.serves_meals).

    A restaurant's own text message says no more than "order 1234 received", so it starts an order like any
    shop's. The email about the same order, or the notification of it, comes from a name that says what is
    served. Then the order is taken away, while it is still as it began: "Ordered", no parcel number, nothing of
    the reader's in it. And the numbers are remembered, as for an order the reader deleted, so that whichever
    of the two comes second starts nothing. Returns how many orders were taken away.

    Only the sender's own name does this. A word in a text ("your burger press has shipped") can keep an order
    from starting, and never takes one away.
    """
    names = [n for n in names if n][:4]
    found = found[:4]
    gone = 0
    for p in db.query("SELECT id, order_ref, store FROM packages WHERE handle_only = 1 AND archived = 0 AND status = ? "
                      "AND order_ref IS NOT NULL", (S.PENDING,)):
        if p["order_ref"] in found and _as_it_began(p["id"]) \
                and (orders.is_strong(p["order_ref"]) or any(orders.same_shop(p["store"], n) for n in names)):
            delete_package(p["id"])
            gone += 1
    for ref in found:
        for name in names:
            _dismiss(ref, name)
    return gone


def forget_non_parcels() -> int:
    """After an update whose rules start fewer orders: what the older rules started, and the new ones would not,
    is taken away, as long as it is still as it began ("Ordered", no parcel number, nothing of the reader's in it).

    - An order that a sender who serves meals told of (not_a_parcel).
    - An order with no order number that a chat started. A chat's name is not a company's (inbox.handle), and
      with the helper set to pass everything on, any "your order is approved" in a chat used to start one.
    Returns how many were taken away.
    """
    gone = 0
    for p in db.query("SELECT id, order_ref, store, source FROM packages WHERE handle_only = 1 AND archived = 0 AND status = ?",
                      (S.PENDING,)):
        steps = db.query("SELECT description, carrier FROM events WHERE package_id = ?", (p["id"],))
        told_by = [(e["carrier"] or "").partition(" · ") for e in steps]
        # Told by a company's SMS, an email, or the email app's notification. Not by a chat: it goes by any name.
        meal = any(orders.serves_meals(sender) for kind, _, sender in told_by if kind in ("SMS", "Gmail", "Email"))
        chat_only = (not p["order_ref"] and p["source"] == "sms" and bool(steps)
                     and all((e["description"] or "").startswith("💬 ") for e in steps)
                     and all(kind and kind != "SMS" for kind, _, _ in told_by))     # inbox._label: an app's name, or "SMS"
        if (meal or chat_only) and _as_it_began(p["id"]):
            delete_package(p["id"])
            gone += 1
    return gone


def _apply(pkg: dict, res: TrackResult, provider_name: str) -> None:
    now = db.now_iso()
    status = res.status
    if pkg["status"] == S.DELIVERED and status != S.DELIVERED and res.pending:
        status = S.DELIVERED  # never lose a delivered state to an empty answer
    if status in S.NOTHING_KNOWN and pkg["status"] not in S.NOTHING_KNOWN and not res.events:
        # The site knows nothing about this number (many know nothing of a shop's own numbers), while emails or
        # messages have told where the parcel is. Its answer is no news: the package keeps what it says.
        # Without this the package fell back to "no information yet" whenever its newest step had no status.
        status = pkg["status"]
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


def told_by_messages(pkg: dict) -> bool:
    """A package a message from the phone added, under a courier's own number: a short run of digits.

    Tracking sites are not asked about such a number. A courier inside one country numbers its parcels
    for itself, the sites mostly do not know it, and a site that guesses a carrier from nine digits can
    answer with a stranger's parcel. The package's journey is what the messages tell.
    """
    number = pkg["tracking_number"]
    return bool(pkg.get("handle_only")) or (pkg["source"] == "sms" and number.isdigit() and len(number) < 12)


def is_domestic(pkg: dict) -> bool:
    """A delivery inside one country. It meets no customs, so its progress line has five stages, not six.

    Known in three ways. The carrier named the same country at both ends. Or a courier inside the country
    told of the parcel by message: it is in the country now, whatever came before. Or the shop that
    confirmed the order has its address in the reader's own country (set_local). A step at customs says
    otherwise, and wins. When nothing is known the line keeps its customs stage.
    """
    if pkg.get("past_customs") or pkg["status"] == S.CUSTOMS:
        return False
    origin, dest = (pkg.get("origin_country") or "").upper(), (pkg.get("dest_country") or "").upper()
    if origin and dest:
        return origin == dest
    # An order with no parcel number says nothing about where it comes from. A courier's own message does.
    return told_by_messages(pkg) and not (pkg.get("handle_only") and pkg.get("order_ref"))


def set_local(pid: int, country: str | None) -> None:
    """The shop that confirmed this order is in the reader's own country: the parcel starts and ends there.
    Kept only while nothing else is known; what a carrier tells later replaces it."""
    if country:
        with db.tx() as c:
            c.execute("UPDATE packages SET origin_country = ?, dest_country = COALESCE(dest_country, ?) "
                      "WHERE id = ? AND origin_country IS NULL", (country, country, pid))


def add_unnumbered(store: str | None, when: str | None, *, source: str = "sms", order_ref: str | None = None,
                   subject: str | None = None, order_date: str | None = None) -> dict:
    """A parcel that was told of without its number: by a courier's message, or by a shop that confirmed an order.

    It is kept under a handle made of the sender's name and the day, until its number is told
    (give_number). The handle is not a tracking number: it is never shown and never looked up.
    An order keeps its order number (`order_ref`): what is said about that order later joins it.
    """
    when = when or db.now_iso()
    name = re.sub(r"[^A-Z0-9]", "", (store or "").upper())[:20] or ("ORDER" if order_ref else "PARCEL")
    base = f"{name}-{when[2:10].replace('-', '')}"
    handle, n = base, 1
    while db.one("SELECT 1 AS x FROM packages WHERE tracking_number = ?", (handle,)):
        n += 1
        handle = f"{base}-{n}"
    now = db.now_iso()
    with db.tx() as c:
        cur = c.execute("INSERT INTO packages(tracking_number, title, store, source, email_subject, order_date, order_ref, "
                        "status, handle_only, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,1,?,?)",
                        (handle, (subject or "")[:120] or None, store, source, (subject or "")[:200] or None,
                         order_date or when[:10], order_ref, S.PENDING, now, now))
        pid = cur.lastrowid
    return db.one("SELECT * FROM packages WHERE id = ?", (pid,))


def order_awaiting_number(found: list[str], shop: str | None) -> dict | None:
    """The order a text is about, when that order still has no parcel number. Told by the order's number only:
    "the same shop" is not enough to give one parcel's number to another."""
    if not found:
        return None
    for p in db.query("SELECT * FROM packages WHERE handle_only = 1 AND order_ref IS NOT NULL ORDER BY id DESC"):
        if orders.belongs(p["order_ref"], p["store"], found, shop):
            return p
    return None


def set_order_ref(pid: int, ref: str | None) -> None:
    """A package learns the number of its order, when it has none."""
    if ref:
        with db.tx() as c:
            c.execute("UPDATE packages SET order_ref = ? WHERE id = ? AND order_ref IS NULL", (ref, pid))


def give_number(pid: int, number: str) -> dict | None:
    """The courier told the number of a parcel that had none. None when another package has that number already."""
    n = normalize(number)
    if not (6 <= len(n) <= 40) or db.one("SELECT 1 AS x FROM packages WHERE tracking_number = ?", (n,)):
        return None
    with db.tx() as c:
        c.execute("UPDATE packages SET tracking_number = ?, handle_only = 0, carrier = COALESCE(carrier, ?), updated_at = ? "
                  "WHERE id = ? AND handle_only = 1", (n, guess_carrier(n), db.now_iso(), pid))
    _join_kept(pid, n)
    return db.one("SELECT * FROM packages WHERE id = ?", (pid,))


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
        left = [p for p in pkgs if p["tracking_number"] not in done and not told_by_messages(p)]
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
                if num in done or told_by_messages(p):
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
            # After an update that reads words differently, the steps that messages made are read again
            # (emails are read again from the mailbox, below; a message's words are kept here).
            from .detect import DETECTOR_VERSION
            if db.kv_get("messages_version") != DETECTOR_VERSION:
                from . import email_tracking
                email_tracking.reread_messages()
                forget_non_parcels()        # the orders that the rules of before started, and these would not
                db.kv_set("messages_version", DETECTOR_VERSION)
            cfg = settings.get_all()
            # Every hour, and right after an update that reads emails differently: what it puts right
            # (a parcel shown "in customs" after it left) should not wait for the next hour.
            if cfg.get("gmail_auto_scan") and cfg.get("gmail_address") and cfg.get("gmail_app_password") \
                    and (_due("last_gmail_scan", 1) or gmail.ready_to_reread()):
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
