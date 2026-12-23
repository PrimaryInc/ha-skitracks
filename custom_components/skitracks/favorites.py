"""Favourite tracks: stored in Home Assistant, watched for grooming machines."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from . import api, tracks
from .const import DOMAIN, EVENT_PREPARING, FAVORITES_INTERVAL, MAX_FAVORITES

_LOGGER = logging.getLogger(__name__)


class Favorites(DataUpdateCoordinator[dict[int, dict[str, Any]]]):
    """The favourite list and the latest status of each, shared by all users."""

    def __init__(self, hass: HomeAssistant) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=None, name=f"{DOMAIN} favorites", update_interval=FAVORITES_INTERVAL
        )
        self.items: list[dict[str, Any]] = []
        self.owner: str | None = None  # config entry that carries the favourite entities
        self.data = {}
        self._store: Store = Store(hass, 1, f"{DOMAIN}.favorites")
        self._last_active: dict[int, datetime | None] = {}

    async def async_load(self) -> None:
        self.items = (await self._store.async_load() or {}).get("items", [])

    async def async_set(self, item: dict[str, Any], favorite: bool) -> None:
        items = [i for i in self.items if i["id"] != item["id"]]
        if favorite:
            if len(items) >= MAX_FAVORITES:
                raise ValueError(f"At most {MAX_FAVORITES} favourites")
            items.append(item)
        self.items = items
        await self._store.async_save({"items": items})
        await self.async_refresh()

    async def _fetch_one(self, session, item: dict[str, Any], now: datetime) -> dict[str, Any] | None:
        box = tracks.bounding_box(item["lat"], item["lon"], 5)
        try:
            found = await api.networks_in_area(session, box, True)
        except api.SkitracksError as err:
            _LOGGER.debug("Could not fetch favourite %s: %s", item["name"], err)
            return None
        raw = next((n for n in found if n["RouteNetworkID"] == item["id"]), None)
        if raw is None:
            return None
        lat, lon = self.hass.config.latitude, self.hass.config.longitude
        return await self.hass.async_add_executor_job(tracks.build_network, raw, lat, lon, now)

    async def _async_update_data(self) -> dict[int, dict[str, Any]]:
        session = async_get_clientsession(self.hass)
        now = datetime.now(timezone.utc)
        items = list(self.items)
        fetched = await asyncio.gather(*(self._fetch_one(session, i, now) for i in items))
        try:
            machines = await api.maintainers(session) if items else []
        except api.SkitracksError as err:
            _LOGGER.debug("Could not fetch grooming machines: %s", err)
            machines = []
        recent = tracks.active_groomers(machines, 0, 0, 40000, now)
        # Keep the previous answer for a track that could not be read this time.
        networks = [n or (self.data or {}).get(i["id"]) for i, n in zip(items, fetched)]
        networks = await self.hass.async_add_executor_job(
            tracks.with_machines, [n for n in networks if n], recent
        )
        for net in tracks.newly_active(self._last_active, networks, now):
            self.hass.bus.async_fire(EVENT_PREPARING, {
                "network_id": net["id"], "name": net["name"], "club": net["club"],
                "machine": net["machine"]["name"],
            })
        return {n["id"]: n for n in networks}

    def listing(self, machines: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        """The favourites with their status, for the card."""
        out = []
        for item in self.items:
            net = (self.data or {}).get(item["id"])
            if net and machines is not None:
                net = tracks.with_machines([net], machines)[0]
            out.append({
                **item,
                "last_groomed": net["last_groomed"] if net else None,
                "machine": net["machine"] if net else None,
            })
        return out
