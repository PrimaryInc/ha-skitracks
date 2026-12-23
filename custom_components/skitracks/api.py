"""Client for the public ViaTracks API used by skiappen.no. No account needed."""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import quote

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import API_URL, PLACES_URL

TIMEOUT = ClientTimeout(total=60)


class SkitracksError(Exception):
    """The API could not be read."""


async def _request(session: ClientSession, method: str, path: str, body: dict | None = None) -> Any:
    try:
        async with session.request(method, f"{API_URL}/{path}", json=body, timeout=TIMEOUT) as response:
            response.raise_for_status()
            return await response.json(content_type=None)
    except (ClientError, asyncio.TimeoutError, ValueError) as err:
        raise SkitracksError(f"{path}: {err}") from err


async def networks_in_area(session: ClientSession, box: dict[str, float], segments: bool) -> list[dict]:
    """Every network touching the box. Networks come whole, not clipped."""
    data = await _request(session, "POST", "Route/NetworksInArea", {**box, "IncludeSegments": segments})
    if not isinstance(data, dict) or not isinstance(data.get("RouteNetworks"), list):
        raise SkitracksError("Unexpected answer from Route/NetworksInArea")
    return [n for n in data["RouteNetworks"] if n.get("IsActive", True)]


async def search_networks(session: ClientSession, query: str) -> list[dict]:
    """Networks anywhere whose name matches, without geometry."""
    data = await _request(
        session, "GET", f"Route/Web/SearchNetworks?excludeSegments=true&query={quote(query, safe='')}"
    )
    return (data or {}).get("data") or []


async def search_places(session: ClientSession, query: str) -> list[dict]:
    """Norwegian place names starting with the query."""
    params = {"sok": f"{query}*", "fuzzy": "false", "treffPerSide": "30", "utkoordsys": "4258"}
    try:
        async with session.get(PLACES_URL, params=params, timeout=TIMEOUT) as response:
            response.raise_for_status()
            data = await response.json(content_type=None)
    except (ClientError, asyncio.TimeoutError, ValueError) as err:
        raise SkitracksError(f"place search: {err}") from err
    return (data or {}).get("navn") or []


async def maintainers(session: ClientSession) -> list[dict]:
    data = await _request(session, "GET", "Route/Maintainers")
    return (data or {}).get("RouteNetworkMaintainers") or []
