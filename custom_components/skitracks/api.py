"""Client for the public ViaTracks API used by skiappen.no. No account needed."""

from __future__ import annotations

import asyncio
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import API_URL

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


async def maintainers(session: ClientSession) -> list[dict]:
    data = await _request(session, "GET", "Route/Maintainers")
    return (data or {}).get("RouteNetworkMaintainers") or []
