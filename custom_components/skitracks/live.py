"""Tracks being prepared right now, anywhere."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import time
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from . import api, tracks

MAX_MACHINES = 40  # nearest first; each needs one lookup
CACHE_SECONDS = 180

_cache: dict[tuple[float, float], tuple[float, list[dict[str, Any]]]] = {}
_lock = asyncio.Lock()  # so several open dashboards share one lookup


async def async_live(hass: HomeAssistant, lat: float, lon: float) -> list[dict[str, Any]]:
    async with _lock:
        key = (round(lat, 2), round(lon, 2))
        if key in _cache and time.monotonic() - _cache[key][0] < CACHE_SECONDS:
            return _cache[key][1]
        session = async_get_clientsession(hass)
        now = datetime.now(timezone.utc)
        machines = [
            m for m in tracks.active_groomers(await api.maintainers(session), lat, lon, 40000, now)
            if m["state"] == "active"
        ]
        machines.sort(key=lambda m: tracks.distance_km(lat, lon, m["lat"], m["lon"]))
        machines = machines[:MAX_MACHINES]
        limit = asyncio.Semaphore(6)

        async def around(machine):
            async with limit:
                box = tracks.bounding_box(machine["lat"], machine["lon"], 1.5)
                found = await api.networks_in_area(session, box, True)
            return [n for n in found if n.get("CustomerID") == machine["customer"]]

        answers = await asyncio.gather(*(around(m) for m in machines), return_exceptions=True)
        good = [a for a in answers if not isinstance(a, BaseException)]
        if machines and not good:
            raise api.SkitracksError("Could not look up any grooming machine")
        raw = {n["RouteNetworkID"]: n for found in good for n in found}
        result = await hass.async_add_executor_job(
            lambda: tracks.live_list([tracks.build_network(n, lat, lon, now) for n in raw.values()], machines)
        )
        _cache[key] = (time.monotonic(), result)
        return result
