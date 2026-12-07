from dataclasses import dataclass, field


class ProviderError(Exception):
    pass


@dataclass
class TrackEvent:
    time: str | None          # ISO 8601
    description: str
    location: str | None = None
    status: str | None = None
    carrier: str | None = None


@dataclass
class TrackResult:
    status: str
    sub_status: str | None = None
    carrier: str | None = None
    carrier_code: str | None = None
    eta_from: str | None = None
    eta_to: str | None = None
    origin_country: str | None = None
    dest_country: str | None = None
    events: list[TrackEvent] = field(default_factory=list)
    pending: bool = False     # provider accepted the number but has no data yet


class TrackingProvider:
    name = "base"
    # True if a number must be registered once before it can be fetched.
    needs_register = False

    def register(self, numbers: list[str]) -> dict[str, str | None]:
        """Returns {number: error_or_None}."""
        return {n: None for n in numbers}

    def fetch(self, numbers: list[str]) -> dict[str, TrackResult]:
        raise NotImplementedError

    def quota(self) -> dict | None:
        return None
