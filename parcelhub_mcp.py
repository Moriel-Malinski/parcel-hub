"""ParcelHub plugin for AI agents (an MCP server).

Lets Claude, ChatGPT, Cursor and any other MCP-capable assistant answer
questions like "when is my AliExpress order coming?" from your own ParcelHub.

It talks to your ParcelHub over HTTP with an agent token, so ParcelHub can be
on this computer or on another one in your Tailscale network.

Settings (environment variables):
  PARCELHUB_URL    where ParcelHub runs, default http://localhost:8787
  PARCELHUB_TOKEN  agent token from ParcelHub > Settings > AI agents

Run:  python parcelhub_mcp.py          (stdio, for Claude Desktop / Claude Code / Cursor)
      python parcelhub_mcp.py --http   (Streamable HTTP on port 8788)
"""
import logging
import os
import sys
from datetime import datetime, timezone

import httpx

try:  # MCP Python SDK 2.x
    from mcp.server import MCPServer as _Server
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # SDK 1.x
    from mcp.server.fastmcp import FastMCP as _Server
    from mcp.server.fastmcp.exceptions import ToolError

logging.getLogger("httpx").setLevel(logging.WARNING)

URL = os.environ.get("PARCELHUB_URL", "http://localhost:8787").rstrip("/")
TOKEN = os.environ.get("PARCELHUB_TOKEN", "")

STATUS_TEXT = {
    "pending": "checking", "not_found": "no carrier info yet", "info_received": "label created, not shipped yet",
    "in_transit": "in transit", "customs": "in customs", "out_for_delivery": "out for delivery today",
    "ready_for_pickup": "READY FOR PICKUP", "delivered": "delivered", "exception": "PROBLEM (see events)",
    "expired": "tracking ended",
}

mcp = _Server(
    "ParcelHub",
    instructions=(
        "ParcelHub is the user's personal package tracker. Use find_packages to look up an order by store "
        "(e.g. AliExpress, Temu, Amazon), item name or tracking number, then get_package for the full journey. "
        "Answer with the status, where it is now and the estimated arrival. Times are ISO 8601 (UTC unless an "
        "offset is given). Only call add_package when the user asks to track a number."
    ),
)


def _api(method: str, path: str, **kw):
    if not TOKEN:
        raise ToolError("PARCELHUB_TOKEN is not set. Create one in ParcelHub > Settings > AI agents.")
    try:
        r = httpx.request(method, URL + path, headers={"Authorization": f"Bearer {TOKEN}"}, timeout=60, **kw)
    except httpx.HTTPError as e:
        raise ToolError(f"Can't reach ParcelHub at {URL}. Is it running? ({e})") from e
    if r.status_code == 401:
        raise ToolError("ParcelHub rejected the token. Create a new one in Settings > AI agents.")
    if r.status_code >= 400:
        try:
            detail = r.json().get("detail")
        except Exception:
            detail = r.text[:200]
        raise ToolError(f"ParcelHub error: {detail}")
    return r.json()


def _days_since(iso: str | None) -> int | None:
    if not iso:
        return None
    try:
        d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - d).days
    except ValueError:
        return None


def _summary(p: dict) -> dict:
    eta = p.get("eta_to") or p.get("eta_from")
    if p.get("eta_from") and p.get("eta_to") and p["eta_from"][:10] != p["eta_to"][:10]:
        eta = f"{p['eta_from'][:10]} to {p['eta_to'][:10]}"
    return {
        "id": p["id"],
        "name": p.get("title") or p.get("store") or p["tracking_number"],
        "store": p.get("store"),
        "tracking_number": p["tracking_number"],
        "carrier": p.get("carrier"),
        "status": p["status"],
        "status_text": STATUS_TEXT.get(p["status"], p["status"]),
        "latest_event": p.get("last_event"),
        "latest_location": p.get("last_location"),
        "latest_event_time": p.get("last_event_time"),
        "estimated_arrival": eta[:10] if eta and " to " not in eta else eta,
        "days_since_order": _days_since(p.get("order_date") or p.get("created_at")),
        "delivered_at": p.get("delivered_at"),
        "archived": bool(p.get("archived")),
    }


def _resolve(ref: str) -> dict:
    ref = (ref or "").strip()
    if ref.isdigit():
        try:
            return _api("GET", f"/api/packages/{ref}")["package"]
        except ToolError:
            pass
    hits = _api("GET", "/api/search", params={"q": ref})["packages"]
    exact = [p for p in hits if p["tracking_number"].upper() == ref.replace(" ", "").upper()]
    pick = exact or hits
    if not pick:
        raise ToolError(f"No package matches '{ref}'. Try find_packages first.")
    if len(pick) > 1:
        names = ", ".join(f"{_summary(p)['name']} ({p['tracking_number']})" for p in pick[:8])
        raise ToolError(f"'{ref}' matches several packages: {names}. Ask which one, or pass its tracking number.")
    return _api("GET", f"/api/packages/{pick[0]['id']}")["package"]


@mcp.tool()
def list_packages(include_delivered: bool = False, include_archived: bool = False) -> dict:
    """List the user's tracked packages with status, latest event and estimated arrival.

    By default only packages that haven't been delivered yet are returned.
    """
    data = _api("GET", "/api/packages", params={"archived": "false"})
    pkgs = data["packages"]
    if include_archived:
        pkgs += _api("GET", "/api/packages", params={"archived": "true"})["packages"]
    if not include_delivered:
        pkgs = [p for p in pkgs if p["status"] != "delivered"]
    return {"count": len(pkgs), "tracking_source": data.get("provider"),
            "last_refresh": data.get("last_refresh"), "packages": [_summary(p) for p in pkgs]}


@mcp.tool()
def find_packages(query: str) -> dict:
    """Search packages by store (e.g. "AliExpress"), item name, tracking number, carrier or email subject.

    Use this first when the user asks about a specific order, e.g. "when is my AliExpress order coming?".
    """
    pkgs = _api("GET", "/api/search", params={"q": query})["packages"]
    return {"query": query, "count": len(pkgs), "packages": [_summary(p) for p in pkgs]}


@mcp.tool()
def get_package(package: str, max_events: int = 15) -> dict:
    """Full details and journey (newest event first) for one package.

    `package` can be a tracking number, a package id from list/find, or a search term that matches one package.
    """
    p = _resolve(package)
    out = _summary(p)
    out.update({
        "origin_country": p.get("origin_country"),
        "destination_country": p.get("dest_country"),
        "source": p.get("source"),
        "email_subject": p.get("email_subject"),
        "last_checked": p.get("last_checked"),
        "error": p.get("last_error"),
        "events": p.get("events", [])[:max(1, min(max_events, 100))],
    })
    return out


@mcp.tool()
def add_package(tracking_number: str, name: str = "", store: str = "") -> dict:
    """Start tracking a new package. Only use when the user asks to add/track a number."""
    r = _api("POST", "/api/packages", json={"tracking_number": tracking_number, "title": name or None,
                                            "store": store or None})
    out = _summary(r["package"])
    out["already_tracked"] = not r.get("created", True)
    return out


@mcp.tool()
def refresh_packages(package: str = "") -> dict:
    """Ask ParcelHub to fetch fresh tracking data now: one package (tracking number / id / search term) or all."""
    if package:
        p = _resolve(package)
        r = _api("POST", f"/api/packages/{p['id']}/refresh")
        return _summary(r["package"])
    return _api("POST", "/api/refresh")


def main():
    if "--http" in sys.argv:
        port = int(os.environ.get("PARCELHUB_MCP_PORT", "8788"))
        host = os.environ.get("PARCELHUB_MCP_HOST", "127.0.0.1")
        try:
            mcp.run(transport="streamable-http", host=host, port=port)
        except TypeError:  # SDK 1.x takes host/port in the constructor settings
            mcp.settings.host, mcp.settings.port = host, port
            mcp.run(transport="streamable-http")
    else:
        mcp.run()


if __name__ == "__main__":
    main()
