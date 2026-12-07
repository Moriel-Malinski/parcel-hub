"""Tracking data providers. Each one turns a tracking number into a TrackResult."""
from .base import ProviderError, TrackEvent, TrackResult, TrackingProvider
from .demo import DemoProvider
from .seventeentrack import SeventeenTrackProvider
from .ship24 import Ship24Provider

from .. import settings


def get_providers() -> list[TrackingProvider]:
    """Aggregators in the order to try them. The first is the main one; the next ones are
    used when it fails (for example when the 17TRACK quota runs out)."""
    choice = settings.get("provider") or "auto"
    k17 = settings.get("seventeentrack_key")
    k24 = settings.get("ship24_key")
    if choice == "demo":
        return [DemoProvider()]
    order = []
    if choice in ("auto", "17track") and k17:
        order.append(SeventeenTrackProvider(k17))
    if choice in ("auto", "ship24", "17track") and k24:
        order.append(Ship24Provider(k24))
    if choice == "ship24" and k17:
        order.append(SeventeenTrackProvider(k17))
    return order or [DemoProvider()]


def get_provider() -> TrackingProvider:
    choice = settings.get("provider") or "auto"
    k17 = settings.get("seventeentrack_key")
    k24 = settings.get("ship24_key")
    if choice == "17track" and k17:
        return SeventeenTrackProvider(k17)
    if choice == "ship24" and k24:
        return Ship24Provider(k24)
    if choice == "demo":
        return DemoProvider()
    if choice == "auto":
        if k17:
            return SeventeenTrackProvider(k17)
        if k24:
            return Ship24Provider(k24)
    return DemoProvider()


__all__ = ["get_provider", "get_providers", "ProviderError", "TrackEvent", "TrackResult", "TrackingProvider"]
