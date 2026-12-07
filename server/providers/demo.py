"""Demo provider: no API key, fake but realistic journeys.

Used until you add a 17TRACK or Ship24 key, so you can try the app.
Each demo package moves one step forward every few hours.
"""
import hashlib
from datetime import datetime, timedelta, timezone

from .. import db
from .. import statuses as S
from ..detect import guess_carrier
from .base import TrackEvent, TrackResult, TrackingProvider

JOURNEY = [
    (S.INFO_RECEIVED, "Shipping label created, seller is preparing the parcel", "Shenzhen, CN"),
    (S.IN_TRANSIT, "Parcel picked up by carrier", "Shenzhen, CN"),
    (S.IN_TRANSIT, "Arrived at sorting center", "Guangzhou, CN"),
    (S.IN_TRANSIT, "Departed from origin country", "Guangzhou, CN"),
    (S.IN_TRANSIT, "Arrived at destination country", "Ben Gurion Airport, IL"),
    (S.CUSTOMS, "Customs clearance in progress", "Modiin, IL"),
    (S.IN_TRANSIT, "Released from customs, handed to local carrier", "Modiin, IL"),
    (S.OUT_FOR_DELIVERY, "Out for delivery", "Tel Aviv, IL"),
    (S.READY_FOR_PICKUP, "Arrived at pickup point: locker near you", "Tel Aviv, IL"),
    (S.DELIVERED, "Collected from pickup point", "Tel Aviv, IL"),
]
STEP_HOURS = 6


class DemoProvider(TrackingProvider):
    name = "demo"

    def fetch(self, numbers):
        out = {}
        now = datetime.now(timezone.utc)
        for n in numbers:
            key = f"demo_start:{n}"
            start = db.kv_get(key)
            if not start:
                # Start each package somewhere along the journey so the demo looks lived-in.
                offset = int(hashlib.sha1(n.encode()).hexdigest(), 16) % (len(JOURNEY) - 2)
                start = (now - timedelta(hours=offset * STEP_HOURS + 1)).isoformat()
                db.kv_set(key, start)
            started = datetime.fromisoformat(start)
            steps = min(len(JOURNEY), int((now - started).total_seconds() // (STEP_HOURS * 3600)) + 1)
            events = []
            for i in range(steps):
                st, desc, loc = JOURNEY[i]
                events.append(TrackEvent(
                    time=(started + timedelta(hours=i * STEP_HOURS)).replace(microsecond=0).isoformat(),
                    description=desc, location=loc, status=st, carrier="Demo Post",
                ))
            status = events[-1].status
            remaining = len(JOURNEY) - steps
            eta = (now + timedelta(hours=remaining * STEP_HOURS)).date().isoformat()
            out[n] = TrackResult(
                status=status,
                carrier=f"Demo ({guess_carrier(n) or 'auto'})",
                eta_from=None if status == S.DELIVERED else eta,
                eta_to=None if status == S.DELIVERED else eta,
                origin_country="CN", dest_country="IL",
                events=events,
            )
        return out
