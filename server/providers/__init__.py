"""Tracking data providers. Each one turns a tracking number into a TrackResult."""
from .base import ProviderError, TrackEvent, TrackResult, TrackingProvider
from .demo import DemoProvider
from .seventeentrack import SeventeenTrackProvider
from .ship24 import Ship24Provider

from .. import settings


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


__all__ = ["get_provider", "ProviderError", "TrackEvent", "TrackResult", "TrackingProvider"]
