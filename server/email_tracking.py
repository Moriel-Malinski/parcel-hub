"""Track packages from the emails stores and carriers send.

Shops and couriers email you at every step: order placed, shipped, arrived in
the country, out for delivery, ready for pickup, delivered. ParcelHub turns
each of those emails into a step in the package's journey.

An email is linked to a package when it mentions the package's tracking number
or its order number (e.g. Temu "PO-097-0127…", AliExpress "Order 8123…").
Order-only emails that arrive before the tracking number is known (like the
order confirmation) are remembered and attached once the package appears.
"""
import re

from . import db
from . import statuses as S

# Checked in this order: the first rule that matches decides the step.
# Each pattern covers English and Hebrew wording shops commonly use.
RULES: list[tuple[str, re.Pattern]] = [
    (S.DELIVERED, re.compile(
        r"\b(?:has been delivered|was delivered|delivered successfully|your (?:order|package|parcel) (?:was|has been) delivered|"
        r"picked up by you|collected)\b|נמסר(?:ה)?\s+(?:בהצלחה|לך)|החבילה נמסרה|ההזמנה נמסרה|נאספה בהצלחה|נמסר ליעדו", re.I)),
    (S.READY_FOR_PICKUP, re.compile(
        r"\b(?:ready for (?:pick ?up|collection)|available for pick ?up|waiting for you at|arrived at (?:the )?(?:pick ?up|parcel) (?:point|locker|shop))\b|"
        r"ממתינה? לאיסוף|מוכנה? לאיסוף|הגיעה? לנקודת (?:ה)?איסוף|הגיעה? ללוקר|ממתינה? לך ב(?:לוקר|נקודת)", re.I)),
    (S.OUT_FOR_DELIVERY, re.compile(
        r"\b(?:out for delivery|on (?:its|the) way to you today|with (?:the|our) courier|arriving today)\b|"
        r"יצא(?:ה)? למסירה|יצא(?:ה)? לחלוקה|השליח בדרך|בדרך אליך היום|תגיע היום", re.I)),
    (S.EXCEPTION, re.compile(
        r"\b(?:delivery (?:attempt )?failed|failed delivery|unable to deliver|could not be delivered|returned to sender|delivery exception)\b|"
        r"לא נמסר(?:ה)?|ניסיון מסירה|מסירה נכשלה|הוחזר(?:ה)? לשולח", re.I)),
    (S.CUSTOMS, re.compile(r"\b(?:customs|import duty|clearance)\b|מכס|שחרור מהמכס", re.I)),
    (S.IN_TRANSIT, re.compile(
        r"\b(?:arrived in (?:your country|israel)|has arrived in|in transit|on (?:its|the) way|has shipped|was shipped|"
        r"has been shipped|shipped|dispatched)\b|"
        r"הגיע(?:ה)? (?:לישראל|לארץ)|נשלח(?:ה)?|בדרך אליך|יצא(?:ה)? מהמחסן|במשלוח", re.I)),
    (S.PENDING, re.compile(
        r"\b(?:order (?:confirmed|confirmation|received|placed)|thanks for your order|thank you for your order)\b|"
        r"אישור (?:ה)?הזמנ|ההזמנה (?:שלך )?התקבלה|תודה על ההזמנה", re.I)),
]

# Marketing mail mentions "free shipping" etc.; skip anything that looks like an ad.
AD_RE = re.compile(r"^\s*(?:פרסומת|advertisement|\[ad\])|\b(?:sale|% off|coupon|deal of the day)\b|קופון|מבצע", re.I)

ORDER_PATTERNS = [
    re.compile(r"\b(PO-\d{3}-\d{10,20})\b"),  # Temu
    re.compile(r"(?:order|הזמנה)\s*(?:number|no\.?|id|#|מס['׳]?|מספר|מזהה)?\s*[:#]?\s*#?([A-Z0-9][A-Z0-9\-]{5,29})", re.I),
]


def classify(subject: str, body: str) -> str | None:
    """Which step does this email announce? None if it isn't a shipping update."""
    if AD_RE.search(subject or ""):
        return None
    head = f"{subject}\n{(body or '')[:1500]}"
    for status, rx in RULES:
        if rx.search(subject or ""):
            return status
    for status, rx in RULES:
        if rx.search(head):
            return status
    return None


def find_order_refs(text: str) -> list[str]:
    out = []
    for rx in ORDER_PATTERNS:
        for m in rx.finditer(text or ""):
            ref = m.group(1).upper().strip("-")
            if re.search(r"\d{5}", ref) and ref not in out:
                out.append(ref)
    return out


def _add_event(pkg: dict, when: str | None, status: str, subject: str, store: str | None) -> bool:
    desc = f"✉ {subject.strip()[:160]}" if subject else "✉ Email update"
    with db.tx() as c:
        cur = c.execute(
            "INSERT OR IGNORE INTO events(package_id, time, description, location, status, carrier) VALUES(?,?,?,?,?,?)",
            (pkg["id"], when, desc, None, status, f"Email · {store}" if store else "Email"))
        return cur.rowcount > 0


def recompute(pkg_id: int) -> None:
    """Make the package's status and latest event follow its newest event from any source."""
    pkg = db.one("SELECT * FROM packages WHERE id = ?", (pkg_id,))
    if not pkg:
        return
    ev = db.one("SELECT time, description, location, status FROM events WHERE package_id = ? AND time IS NOT NULL "
                "ORDER BY time DESC, id DESC LIMIT 1", (pkg_id,))
    if not ev:
        return
    status = pkg["status"]
    if ev["status"] and ev["status"] != S.PENDING:
        status = ev["status"]
    if pkg["status"] == S.DELIVERED:
        status = S.DELIVERED  # never go back from delivered
    delivered_at = pkg["delivered_at"] or (ev["time"] if status == S.DELIVERED else None)
    changed = status != pkg["status"] or ev["time"] != pkg["last_event_time"]
    with db.tx() as c:
        c.execute("""UPDATE packages SET status=?, last_event=?, last_location=?, last_event_time=?, delivered_at=?,
                     unseen_change=CASE WHEN ? THEN 1 ELSE unseen_change END, updated_at=? WHERE id=?""",
                  (status, ev["description"], ev["location"], ev["time"], delivered_at,
                   1 if changed else 0, db.now_iso(), pkg_id))


def handle_email(*, subject: str, text: str, when: str | None, store: str | None,
                 package_ids: list[int]) -> int:
    """Attach this email as a journey step to the packages it belongs to. Returns steps added."""
    status = classify(subject, text)
    refs = find_order_refs(f"{subject}\n{text}")

    # Packages this email talks about: the ones it gave us + any whose number/order it mentions.
    ids = set(package_ids)
    upper = f"{subject}\n{text}".upper()
    for p in db.query("SELECT id, tracking_number, order_ref FROM packages"):
        if p["tracking_number"] in upper or (p["order_ref"] and p["order_ref"] in refs):
            ids.add(p["id"])

    added = 0
    for pid in ids:
        pkg = db.one("SELECT * FROM packages WHERE id = ?", (pid,))
        if not pkg:
            continue
        if refs and not pkg["order_ref"]:
            with db.tx() as c:
                c.execute("UPDATE packages SET order_ref = ? WHERE id = ?", (refs[0], pid))
            pkg["order_ref"] = refs[0]
            added += _attach_waiting(pkg)
        if status and _add_event(pkg, when, status, subject, store):
            added += 1
        recompute(pid)

    # An order email with no package yet (e.g. the confirmation): keep it for later.
    if not ids and status and refs:
        waiting = db.kv_get("email_orders_waiting", {})
        for ref in refs[:1]:
            items = waiting.setdefault(ref, [])
            if not any(i["subject"] == subject and i["when"] == when for i in items):
                items.append({"when": when, "status": status, "subject": subject, "store": store})
        # keep it small: only the 200 most recent order refs
        if len(waiting) > 200:
            for k in sorted(waiting, key=lambda k: max((i["when"] or "") for i in waiting[k]))[:-200]:
                waiting.pop(k)
        db.kv_set("email_orders_waiting", waiting)
    return added


def _attach_waiting(pkg: dict) -> int:
    waiting = db.kv_get("email_orders_waiting", {})
    items = waiting.pop(pkg["order_ref"], [])
    n = 0
    for i in items:
        if _add_event(pkg, i["when"], i["status"], i["subject"], i.get("store")):
            n += 1
    if items:
        db.kv_set("email_orders_waiting", waiting)
    return n
