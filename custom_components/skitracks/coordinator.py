"""Data update coordinator."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import api, tracks
from .const import (
    CONF_LOCATION, CONF_MODE, CONF_NETWORKS, CONF_RADIUS, DEFAULT_LOCATION, DEFAULT_RADIUS,
    DOMAIN, MODE_NEARBY, SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

type SkitracksConfigEntry = ConfigEntry["SkitracksCoordinator"]


class SkitracksCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetches the networks near a location, or the hand-picked ones."""

    config_entry: SkitracksConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SkitracksConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=SCAN_INTERVAL)
        conf = {**entry.data, **entry.options}
        self.mode: str = conf[CONF_MODE]
        self.location_entity: str = conf.get(CONF_LOCATION) or DEFAULT_LOCATION
        self.radius: float = conf.get(CONF_RADIUS, DEFAULT_RADIUS)
        self.selected: list[dict] = conf.get(CONF_NETWORKS, [])
        self.fetched_center: tuple[float, float] | None = None

    def center(self) -> tuple[float, float]:
        """Position of the followed entity, falling back to the last one and then home."""
        state = self.hass.states.get(self.location_entity)
        if state:
            lat, lon = state.attributes.get("latitude"), state.attributes.get("longitude")
            if lat is not None and lon is not None:
                return lat, lon
        return self.fetched_center or (self.hass.config.latitude, self.hass.config.longitude)

    async def _async_update_data(self) -> dict[str, Any]:
        session = async_get_clientsession(self.hass)
        lat, lon = self.center()
        try:
            raw = await self._fetch(session, lat, lon)
        except api.SkitracksError as err:
            raise UpdateFailed(str(err)) from err
        try:
            machines = await api.maintainers(session)
        except api.SkitracksError as err:
            _LOGGER.debug("Could not fetch grooming machines: %s", err)
            machines = []
        now = datetime.now(timezone.utc)
        networks = await self.hass.async_add_executor_job(
            lambda: [tracks.build_network(n, lat, lon, now) for n in raw]
        )
        if self.mode == MODE_NEARBY:
            networks = [n for n in networks if n["distance_km"] <= self.radius]
            groomers = tracks.active_groomers(machines, lat, lon, self.radius, now)
        else:
            groomers = []
            for n in networks:
                for found in tracks.active_groomers(machines, n["lat"], n["lon"], 8, now):
                    if found not in groomers:
                        groomers.append(found)
        networks.sort(key=lambda n: n["distance_km"])
        self.fetched_center = (lat, lon)
        return {"center": [lat, lon], "networks": networks, "groomers": groomers, "updated": now.isoformat()}

    async def _fetch(self, session, lat: float, lon: float) -> list[dict]:
        if self.mode == MODE_NEARBY:
            return await api.networks_in_area(session, tracks.bounding_box(lat, lon, self.radius), True)
        wanted = {n["id"]: n for n in self.selected}
        found: dict[int, dict] = {}
        for item in self.selected:
            if item["id"] in found:
                continue
            box = tracks.bounding_box(item["lat"], item["lon"], 5)
            for network in await api.networks_in_area(session, box, True):
                if network["RouteNetworkID"] in wanted:
                    found[network["RouteNetworkID"]] = network
        return list(found.values())
