"""17TRACK Tracking API (https://api.17track.net).

Quota is spent once per tracking number at registration; fetching the
details of a registered number afterwards is free, and 17TRACK keeps
following the shipment by itself. That makes it the best fit for a free
personal account.
"""
import os

import httpx

from .. import statuses as S
from .base import ProviderError, TrackEvent, TrackResult, TrackingProvider

BASE = os.environ.get("SEVENTEENTRACK_BASE", "https://api.17track.net/track/v2.2")

STATUS_MAP = {
    "NotFound": S.NOT_FOUND,
    "InfoReceived": S.INFO_RECEIVED,
    "InTransit": S.IN_TRANSIT,
    "Expired": S.EXPIRED,
    "AvailableForPickup": S.READY_FOR_PICKUP,
    "OutForDelivery": S.OUT_FOR_DELIVERY,
    "DeliveryFailure": S.EXCEPTION,
    "Delivered": S.DELIVERED,
    "Exception": S.EXCEPTION,
}

ALREADY_REGISTERED = -18019901


def _map_status(status: str | None, sub: str | None) -> str:
    if sub and "Customs" in sub:
        return S.CUSTOMS
    return STATUS_MAP.get(status or "", S.PENDING)


def _loc(ev: dict) -> str | None:
    if ev.get("location"):
        return ev["location"]
    addr = ev.get("address") or {}
    parts = [addr.get("city"), addr.get("state"), addr.get("country")]
    parts = [p for p in parts if p]
    return ", ".join(parts) or None


class SeventeenTrackProvider(TrackingProvider):
    name = "17track"
    needs_register = True

    def __init__(self, key: str):
        self.key = key

    def _post(self, path: str, body) -> dict:
        try:
            r = httpx.post(
                f"{BASE}/{path}",
                json=body,
                headers={"17token": self.key, "Content-Type": "application/json"},
                timeout=30,
            )
        except httpx.HTTPError as e:
            raise ProviderError(f"17TRACK unreachable: {e}") from e
        if r.status_code == 401:
            raise ProviderError("17TRACK rejected the API key")
        if r.status_code == 429:
            raise ProviderError("17TRACK rate limit, try again in a moment")
        if r.status_code >= 400:
            raise ProviderError(f"17TRACK HTTP {r.status_code}")
        data = r.json()
        if data.get("code") not in (0, None):
            raise ProviderError(f"17TRACK error {data.get('code')}: {data.get('data')}")
        return data.get("data") or {}

    def register(self, numbers):
        out = {}
        for i in range(0, len(numbers), 40):
            chunk = numbers[i:i + 40]
            data = self._post("register", [{"number": n, "lang": "en"} for n in chunk])
            for a in data.get("accepted", []):
                out[a["number"]] = None
            for rj in data.get("rejected", []):
                err = rj.get("error") or {}
                out[rj["number"]] = None if err.get("code") == ALREADY_REGISTERED else err.get("message", "rejected")
        return out

    def fetch(self, numbers):
        results = {}
        for i in range(0, len(numbers), 40):
            chunk = numbers[i:i + 40]
            data = self._post("gettrackinfo", [{"number": n} for n in chunk])
            for item in data.get("accepted", []):
                results[item["number"]] = self._parse(item)
        return results

    def _parse(self, item: dict) -> TrackResult:
        info = item.get("track_info") or {}
        if not info:
            return TrackResult(status=S.PENDING, pending=True)
        latest = info.get("latest_status") or {}
        status = _map_status(latest.get("status"), latest.get("sub_status"))

        tm = info.get("time_metrics") or info.get("time_info") or {}
        eta = tm.get("estimated_delivery_date") or {}

        ship = info.get("shipping_info") or {}
        origin = (ship.get("shipper_address") or {}).get("country")
        dest = (ship.get("recipient_address") or {}).get("country")

        events, carrier, carrier_code = [], None, None
        providers = (info.get("tracking") or {}).get("providers") or []
        for p in providers:
            prov = p.get("provider") or {}
            pname = prov.get("name") or prov.get("alias")
            if carrier is None and pname:
                carrier, carrier_code = pname, str(prov.get("key") or "")
            for ev in p.get("events") or []:
                desc = ev.get("description") or ev.get("description_translation", {}).get("description")
                if not desc:
                    continue
                events.append(TrackEvent(
                    time=ev.get("time_iso") or ev.get("time_utc"),
                    description=desc.strip(),
                    location=_loc(ev),
                    status=_map_status(ev.get("stage"), ev.get("sub_status")) if ev.get("stage") else None,
                    carrier=pname,
                ))
        return TrackResult(
            status=status,
            sub_status=latest.get("sub_status"),
            carrier=carrier,
            carrier_code=carrier_code,
            eta_from=eta.get("from"),
            eta_to=eta.get("to"),
            origin_country=origin,
            dest_country=dest,
            events=events,
            pending=status == S.PENDING,
        )

    def quota(self):
        try:
            d = self._post("getquota", {})
        except ProviderError:
            return None
        return {"used": d.get("quota_used"), "remaining": d.get("quota_remain"), "total": d.get("quota_total")}
