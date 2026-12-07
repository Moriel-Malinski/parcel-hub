"""DHL (Express, Parcel, eCommerce, Freight) through the official DHL Shipment Tracking - Unified API.

Free key: create an app at https://developer.dhl.com and subscribe it to
"Shipment Tracking - Unified" (free tier with a daily call limit).
Status: beta, tested against the documented response format.
"""
import httpx

from server import statuses as S
from server.providers.base import TrackEvent, TrackResult

CARRIER = {
    "id": "dhl",
    "name": "DHL",
    "countries": ["*"],
    "patterns": [
        r"^\d{10}$",                 # DHL Express waybill
        r"^JJD\d{10,}$",             # DHL Parcel / Paket
        r"^JVGL\d{10,}$",
        r"^(GM|LX|RX|CN)\d{9,}[A-Z]{0,2}$",  # DHL eCommerce
        r"^\d{12,14}$",              # DHL Paket (DE)
    ],
    "website": "https://www.dhl.com/global-en/home/tracking.html",
    "needs_key": True,
    "key_url": "https://developer.dhl.com",
    "notes": "Free API key (Shipment Tracking - Unified). Beta.",
}

URL = "https://api-eu.dhl.com/track/shipments"

STATUS = {
    "pre-transit": S.INFO_RECEIVED,
    "transit": S.IN_TRANSIT,
    "delivered": S.DELIVERED,
    "failure": S.EXCEPTION,
    "unknown": S.NOT_FOUND,
}


def _status(code: str | None, text: str | None) -> str:
    t = (text or "").lower()
    if "customs" in t:
        return S.CUSTOMS
    if "out for delivery" in t or "with delivery courier" in t:
        return S.OUT_FOR_DELIVERY
    if "parcelshop" in t or "pick up" in t or "pickup" in t or "packstation" in t:
        return S.READY_FOR_PICKUP if code != "delivered" else S.DELIVERED
    return STATUS.get(code or "", S.IN_TRANSIT)


def _place(ev: dict) -> str | None:
    addr = ((ev.get("location") or {}).get("address") or {})
    parts = [addr.get("addressLocality"), addr.get("countryCode")]
    return ", ".join(p for p in parts if p) or None


def track(number: str, key: str | None) -> TrackResult | None:
    r = httpx.get(URL, params={"trackingNumber": number}, headers={"DHL-API-Key": key or ""}, timeout=20)
    if r.status_code == 404:
        return None
    if r.status_code in (401, 403):
        raise RuntimeError("DHL rejected the API key")
    r.raise_for_status()
    shipments = r.json().get("shipments") or []
    if not shipments:
        return None
    sh = shipments[0]
    st = sh.get("status") or {}
    events = [
        TrackEvent(
            time=ev.get("timestamp"),
            description=(ev.get("description") or ev.get("status") or "Update").strip(),
            location=_place(ev),
            status=_status(ev.get("statusCode"), ev.get("description")),
            carrier="DHL",
        )
        for ev in sh.get("events") or []
    ]
    eta = sh.get("estimatedTimeOfDelivery")
    win = sh.get("estimatedDeliveryTimeFrame") or {}
    return TrackResult(
        status=_status(st.get("statusCode"), st.get("description") or st.get("status")),
        sub_status=st.get("statusCode"),
        carrier=f"DHL {sh.get('service', '')}".strip(),
        eta_from=win.get("estimatedFrom") or eta,
        eta_to=win.get("estimatedThrough") or eta,
        origin_country=((sh.get("origin") or {}).get("address") or {}).get("countryCode"),
        dest_country=((sh.get("destination") or {}).get("address") or {}).get("countryCode"),
        events=events,
        pending=not events,
    )
