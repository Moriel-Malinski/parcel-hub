"""TEMPLATE for a new carrier. Copy this file, rename it to <carrier_id>.py, and fill it in.

Files starting with "_" are not loaded, so this template is ignored.

Put it in:
  server/carriers/   to share it with everyone (open a pull request on GitHub)
  custom_carriers/   to keep it just for yourself (kept on updates)

Then test it:
  python -m server.carriers <a real tracking number>
"""
import httpx

from server import statuses as S
from server.providers.base import TrackEvent, TrackResult

CARRIER = {
    "id": "example_post",                 # lowercase, unique; also the file name
    "name": "Example Post",
    "countries": ["XX"],                  # ISO country codes it delivers in, or ["*"]
    "patterns": [r"^EX\d{10}$"],          # regexes matched against the number (uppercase, no spaces)
    "website": "https://example.com/track",
    "needs_key": False,                   # True if the API needs a key
    "key_url": None,                      # where people get the key
    "notes": "How you found the API, limits, anything useful",
}

# Map the carrier's own status words to ParcelHub's statuses (server/statuses.py):
# pending, not_found, info_received, in_transit, customs, out_for_delivery,
# ready_for_pickup, delivered, exception, expired
STATUS_MAP = {
    "created": S.INFO_RECEIVED,
    "in_transit": S.IN_TRANSIT,
    "customs": S.CUSTOMS,
    "out_for_delivery": S.OUT_FOR_DELIVERY,
    "at_pickup_point": S.READY_FOR_PICKUP,
    "delivered": S.DELIVERED,
    "problem": S.EXCEPTION,
}


def track(number: str, key: str | None) -> TrackResult | None:
    """Return a TrackResult, or None if the carrier doesn't know this number.

    Raise an exception for real errors (network down, bad key): ParcelHub logs it
    and falls back to 17TRACK / Ship24 for this package.
    """
    r = httpx.get(f"https://api.example.com/track/{number}", timeout=20,
                  headers={"Authorization": f"Bearer {key}"} if key else {})
    if r.status_code == 404:
        return None
    r.raise_for_status()
    data = r.json()

    events = [
        TrackEvent(
            time=e.get("time"),                      # ISO 8601, e.g. 2026-12-03T07:51:56Z
            description=e.get("text", "Update"),
            location=e.get("place"),
            status=STATUS_MAP.get(e.get("code")),
            carrier=CARRIER["name"],
        )
        for e in data.get("events", [])
    ]
    return TrackResult(
        status=STATUS_MAP.get(data.get("status"), S.IN_TRANSIT if events else S.NOT_FOUND),
        carrier=CARRIER["name"],
        eta_from=data.get("eta"),
        eta_to=data.get("eta"),
        events=events,
        pending=not events,
    )
