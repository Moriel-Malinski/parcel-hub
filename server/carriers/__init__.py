"""Direct carrier connectors: one small file per carrier.

ParcelHub asks a carrier directly when a tracking number matches that
carrier's patterns (free, no aggregator quota). If the carrier has no answer,
the package falls back to the aggregator (17TRACK / Ship24).

Where carriers live:
  server/carriers/<id>.py   built in, shared on GitHub (send a pull request!)
  custom_carriers/<id>.py   your own; kept on updates, ignored by git

A carrier file defines:

    CARRIER = {
        "id": "dhl",                       # unique, lowercase
        "name": "DHL",
        "countries": ["*"],                # where it delivers, "*" = worldwide
        "patterns": [r"^\\d{10}$"],          # regexes on the normalized number
        "website": "https://www.dhl.com",
        "needs_key": True,                 # needs a (free) API key?
        "key_url": "https://developer.dhl.com",
        "notes": "Free key: 250 calls/day",
    }

    def track(number: str, key: str | None) -> TrackResult | None:
        ...  # return None when the carrier doesn't know the number

Test one:  python -m server.carriers RR123456785IL
List all:  python -m server.carriers --list
See _template.py for a full example.
"""
import importlib.util
import logging
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

log = logging.getLogger("parcelhub")

BUILTIN_DIR = Path(__file__).resolve().parent
CUSTOM_DIR = Path(os.environ.get("PARCELHUB_CUSTOM_CARRIERS",
                                 BUILTIN_DIR.parent.parent / "custom_carriers"))

REQUIRED = {"id", "name", "patterns"}


@dataclass
class Carrier:
    id: str
    name: str
    patterns: list[re.Pattern]
    module: ModuleType
    countries: list[str] = field(default_factory=lambda: ["*"])
    website: str | None = None
    needs_key: bool = False
    key_url: str | None = None
    notes: str | None = None
    custom: bool = False

    def matches(self, number: str) -> bool:
        return any(p.search(number) for p in self.patterns)

    def info(self) -> dict:
        return {"id": self.id, "name": self.name, "countries": self.countries, "website": self.website,
                "needs_key": self.needs_key, "key_url": self.key_url, "notes": self.notes,
                "custom": self.custom, "patterns": [p.pattern for p in self.patterns]}


_cache: dict[str, Carrier] | None = None
_errors: list[str] = []


def _load_file(path: Path, custom: bool) -> Carrier | None:
    name = f"parcelhub_carrier_{'custom_' if custom else ''}{path.stem}"
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as e:  # a broken carrier file must never break the app
        _errors.append(f"{path.name}: {e}")
        log.warning("Carrier %s failed to load: %s", path.name, e)
        return None
    meta = getattr(mod, "CARRIER", None)
    if not isinstance(meta, dict) or not REQUIRED <= set(meta) or not callable(getattr(mod, "track", None)):
        _errors.append(f"{path.name}: needs a CARRIER dict with id/name/patterns and a track() function")
        return None
    return Carrier(
        id=str(meta["id"]).lower(), name=meta["name"],
        patterns=[re.compile(p, re.IGNORECASE) for p in meta["patterns"]],
        module=mod, countries=meta.get("countries", ["*"]), website=meta.get("website"),
        needs_key=bool(meta.get("needs_key")), key_url=meta.get("key_url"), notes=meta.get("notes"),
        custom=custom,
    )


def all_carriers(reload: bool = False) -> dict[str, Carrier]:
    global _cache
    if _cache is not None and not reload:
        return _cache
    _errors.clear()
    found: dict[str, Carrier] = {}
    for folder, custom in ((BUILTIN_DIR, False), (CUSTOM_DIR, True)):
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.py")):
            if path.name.startswith("_"):
                continue
            c = _load_file(path, custom)
            if c:
                found[c.id] = c  # a custom carrier with the same id replaces the built-in one
    _cache = found
    return found


def load_errors() -> list[str]:
    all_carriers()
    return list(_errors)


def key_for(carrier: Carrier) -> str | None:
    from .. import settings
    env = os.environ.get(f"CARRIER_{carrier.id.upper()}_KEY")
    if env:
        return env
    return (settings.get("carrier_keys") or {}).get(carrier.id) or None


def matching(number: str) -> list[Carrier]:
    """Carriers that can be asked about this number right now (pattern matches, key present if needed)."""
    out = []
    for c in all_carriers().values():
        if c.matches(number) and (not c.needs_key or key_for(c)):
            out.append(c)
    return out


def track_direct(number: str):
    """Ask matching carriers in turn. Returns (carrier, TrackResult) or (None, None)."""
    for c in matching(number):
        try:
            res = c.module.track(number, key_for(c))
        except Exception as e:
            log.warning("Carrier %s failed for %s: %s", c.id, number, e)
            continue
        if res is not None and (res.events or not res.pending):
            if not res.carrier:
                res.carrier = c.name
            return c, res
    return None, None


def _cli(argv: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    carriers = all_carriers()
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "--list":
        for c in carriers.values():
            key = "key needed" if c.needs_key else "no key"
            print(f"{c.id:16} {c.name:24} {key:11} {'custom' if c.custom else 'built-in'}  {', '.join(c.countries)}")
        for e in load_errors():
            print("ERROR", e)
        return 0
    from ..detect import guess_carrier, normalize
    number = normalize(argv[0])
    print(f"Number: {number}   (format guess: {guess_carrier(number) or 'unknown'})")
    hits = [c for c in carriers.values() if c.matches(number)]
    if not hits:
        print("No direct carrier matches this number. ParcelHub will use 17TRACK / Ship24 for it.")
        return 0
    for c in hits:
        if c.needs_key and not key_for(c):
            print(f"- {c.name}: matches, but needs a key (set CARRIER_{c.id.upper()}_KEY or add it in Settings)")
            continue
        try:
            res = c.module.track(number, key_for(c))
        except Exception as e:
            print(f"- {c.name}: ERROR {e}")
            continue
        if res is None:
            print(f"- {c.name}: no data for this number")
            continue
        print(f"- {c.name}: status={res.status} eta={res.eta_from or '-'} events={len(res.events)}")
        for ev in res.events[:10]:
            print(f"    {ev.time or '':25} {ev.description}  {('@ ' + ev.location) if ev.location else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
