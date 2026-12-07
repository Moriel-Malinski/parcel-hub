"""Ship24 Tracking API (https://docs.ship24.com).

The free plan is small (about 10 shipments a month). "Create tracker and
get results" is idempotent: calling it again for the same number reuses the
same tracker instead of spending a new shipment.
"""
import httpx

from .. import statuses as S
from .base import ProviderError, TrackEvent, TrackResult, TrackingProvider

BASE = "https://api.ship24.com/public/v1"

MILESTONE = {
    "pending": S.NOT_FOUND,
    "info_received": S.INFO_RECEIVED,
    "in_transit": S.IN_TRANSIT,
    "out_for_delivery": S.OUT_FOR_DELIVERY,
    "failed_attempt": S.EXCEPTION,
    "available_for_pickup": S.READY_FOR_PICKUP,
    "delivered": S.DELIVERED,
    "exception": S.EXCEPTION,
}


def _map(milestone: str | None, code: str | None = None) -> str:
    if code and "customs" in code:
        return S.CUSTOMS
    return MILESTONE.get(milestone or "", S.PENDING)


class Ship24Provider(TrackingProvider):
    name = "ship24"

    def __init__(self, key: str):
        self.key = key

    def _req(self, method: str, path: str, body=None) -> dict:
        try:
            r = httpx.request(method, f"{BASE}/{path}", json=body,
                              headers={"Authorization": f"Bearer {self.key}"}, timeout=30)
        except httpx.HTTPError as e:
            raise ProviderError(f"Ship24 unreachable: {e}") from e
        if r.status_code == 401:
            raise ProviderError("Ship24 rejected the API key")
        if r.status_code == 429:
            raise ProviderError("Ship24 limit reached")
        if r.status_code >= 400:
            raise ProviderError(f"Ship24 HTTP {r.status_code}: {r.text[:200]}")
        return r.json().get("data") or {}

    def fetch(self, numbers):
        out = {}
        for n in numbers:
            data = self._req("POST", "trackers/track", {"trackingNumber": n})
            trackings = data.get("trackings") or []
            if trackings:
                out[n] = self._parse(trackings[0])
        return out

    def _parse(self, t: dict) -> TrackResult:
        ship = t.get("shipment") or {}
        delivery = ship.get("delivery") or {}
        status = _map(ship.get("statusMilestone"), ship.get("statusCode"))
        events = []
        carrier = None
        for ev in t.get("events") or []:
            courier = ev.get("courierCode")
            carrier = carrier or courier
            events.append(TrackEvent(
                time=ev.get("occurrenceDatetime") or ev.get("datetime"),
                description=(ev.get("status") or "").strip() or "Update",
                location=ev.get("location"),
                status=_map(ev.get("statusMilestone"), ev.get("statusCode")),
                carrier=courier,
            ))
        eta = delivery.get("estimatedDeliveryDate")
        return TrackResult(
            status=status,
            sub_status=ship.get("statusCode"),
            carrier=carrier,
            eta_from=eta,
            eta_to=eta,
            origin_country=ship.get("originCountryCode"),
            dest_country=ship.get("destinationCountryCode"),
            events=events,
            pending=not events,
        )
