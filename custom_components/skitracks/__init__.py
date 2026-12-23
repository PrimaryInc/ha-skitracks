"""Skitracks: grooming status for cross-country ski tracks."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path

from homeassistant.components import websocket_api
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.typing import ConfigType
import homeassistant.helpers.config_validation as cv
import voluptuous as vol

from . import api, tracks
from .const import DOMAIN, MODE_NEARBY, MOVE_THRESHOLD_KM
from .coordinator import SkitracksConfigEntry, SkitracksCoordinator
from .favorites import Favorites
from .live import async_live

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]
CARD_URL = f"/{DOMAIN}_static/skitracks-card.js"
CARD_VERSION = "0.6.0"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the dashboard card and register its data commands."""
    favorites = hass.data[DOMAIN] = Favorites(hass)
    await favorites.async_load()
    websocket_api.async_register_command(hass, ws_favorites)
    websocket_api.async_register_command(hass, ws_set_favorite)
    card = Path(__file__).parent / "frontend" / "skitracks-card.js"
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(card), False)])
    add_extra_js_url(hass, f"{CARD_URL}?v={CARD_VERSION}")
    websocket_api.async_register_command(hass, ws_entries)
    websocket_api.async_register_command(hass, ws_data)
    websocket_api.async_register_command(hass, ws_search)
    websocket_api.async_register_command(hass, ws_area)
    websocket_api.async_register_command(hass, ws_live)
    return True


@websocket_api.websocket_command({vol.Required("type"): "skitracks/entries"})
@callback
def ws_entries(hass: HomeAssistant, connection, msg: dict) -> None:
    connection.send_result(msg["id"], [
        {"entry_id": e.entry_id, "title": e.title}
        for e in hass.config_entries.async_loaded_entries(DOMAIN)
    ])


@websocket_api.websocket_command(
    {vol.Required("type"): "skitracks/data", vol.Optional("entry_id"): str}
)
@websocket_api.async_response
async def ws_data(hass: HomeAssistant, connection, msg: dict) -> None:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if wanted := msg.get("entry_id"):
        entries = [e for e in entries if e.entry_id == wanted]
    if not entries or not entries[0].runtime_data.data:
        connection.send_error(msg["id"], "not_found", "No Skitracks entry loaded")
        return
    data = entries[0].runtime_data.data
    groomers = data["groomers"]
    try:
        machines = await api.maintainers(async_get_clientsession(hass))
    except api.SkitracksError:
        pass  # keep the positions from the last scheduled update
    else:
        now = datetime.now(timezone.utc)
        lat, lon = data["center"]
        groomers = tracks.active_groomers(machines, lat, lon, 1000, now)
        ours = {n["customer"] for n in data["networks"]}
        groomers = [g for g in groomers if g["customer"] in ours]
    networks = await hass.async_add_executor_job(tracks.with_machines, data["networks"], groomers)
    connection.send_result(
        msg["id"], {**data, "title": entries[0].title, "networks": networks, "groomers": groomers}
    )


def _favorites(hass: HomeAssistant, machines: list[dict] | None = None) -> list[dict]:
    now = datetime.now(timezone.utc)
    recent = None if machines is None else tracks.active_groomers(machines, 0, 0, 40000, now)
    return hass.data[DOMAIN].listing(recent)


@websocket_api.websocket_command({vol.Required("type"): "skitracks/favorites"})
@websocket_api.async_response
async def ws_favorites(hass: HomeAssistant, connection, msg: dict) -> None:
    try:
        machines = await api.maintainers(async_get_clientsession(hass))
    except api.SkitracksError:
        machines = None
    connection.send_result(msg["id"], _favorites(hass, machines))


@websocket_api.websocket_command({
    vol.Required("type"): "skitracks/favorites/set",
    vol.Required("favorite"): bool,
    vol.Required("network_id"): int,
    vol.Required("name"): vol.All(str, vol.Length(max=100)),
    vol.Required("lat"): vol.All(vol.Coerce(float), vol.Range(-90, 90)),
    vol.Required("lon"): vol.All(vol.Coerce(float), vol.Range(-180, 180)),
})
@websocket_api.async_response
async def ws_set_favorite(hass: HomeAssistant, connection, msg: dict) -> None:
    item = {"id": msg["network_id"], "name": msg["name"], "lat": msg["lat"], "lon": msg["lon"]}
    try:
        await hass.data[DOMAIN].async_set(item, msg["favorite"])
    except ValueError as err:
        connection.send_error(msg["id"], "too_many", str(err))
        return
    connection.send_result(msg["id"], _favorites(hass))


@websocket_api.websocket_command(
    {vol.Required("type"): "skitracks/live", vol.Optional("entry_id"): str}
)
@websocket_api.async_response
async def ws_live(hass: HomeAssistant, connection, msg: dict) -> None:
    lat, lon = _home(hass, msg.get("entry_id"))
    try:
        connection.send_result(msg["id"], await async_live(hass, lat, lon))
    except api.SkitracksError as err:
        connection.send_error(msg["id"], "cannot_connect", str(err))


def _home(hass: HomeAssistant, entry_id: str | None) -> tuple[float, float]:
    """Where distances are measured from: the chosen entry's location, else home."""
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        if entry_id in (None, entry.entry_id):
            return entry.runtime_data.center()
    return hass.config.latitude, hass.config.longitude


@websocket_api.websocket_command({
    vol.Required("type"): "skitracks/search",
    vol.Required("query"): vol.All(str, vol.Strip, vol.Length(min=2, max=60)),
    vol.Optional("entry_id"): str,
})
@websocket_api.async_response
async def ws_search(hass: HomeAssistant, connection, msg: dict) -> None:
    session = async_get_clientsession(hass)
    found, places = await asyncio.gather(
        api.search_networks(session, msg["query"]),
        api.search_places(session, msg["query"]),
        return_exceptions=True,
    )
    if isinstance(found, BaseException):
        connection.send_error(msg["id"], "cannot_connect", str(found))
        return
    if isinstance(places, BaseException):
        places = []  # track names still work without the place register
    lat, lon = _home(hass, msg.get("entry_id"))
    connection.send_result(
        msg["id"],
        [tracks.search_hit(n, lat, lon) for n in found[:20]] + tracks.place_hits(places, lat, lon),
    )


@websocket_api.websocket_command({
    vol.Required("type"): "skitracks/area",
    vol.Required("min_lat"): vol.All(vol.Coerce(float), vol.Range(-90, 90)),
    vol.Required("max_lat"): vol.All(vol.Coerce(float), vol.Range(-90, 90)),
    vol.Required("min_lon"): vol.All(vol.Coerce(float), vol.Range(-180, 180)),
    vol.Required("max_lon"): vol.All(vol.Coerce(float), vol.Range(-180, 180)),
    vol.Optional("entry_id"): str,
})
@websocket_api.async_response
async def ws_area(hass: HomeAssistant, connection, msg: dict) -> None:
    """Tracks in any part of the map, fetched on demand and not stored."""
    session = async_get_clientsession(hass)
    box = tracks.clamp_box(
        {"MinLat": msg["min_lat"], "MaxLat": msg["max_lat"], "MinLon": msg["min_lon"], "MaxLon": msg["max_lon"]}
    )
    try:
        raw = await api.networks_in_area(session, box, True)
    except api.SkitracksError as err:
        connection.send_error(msg["id"], "cannot_connect", str(err))
        return
    try:
        machines = await api.maintainers(session)
    except api.SkitracksError:
        machines = []
    lat, lon = _home(hass, msg.get("entry_id"))
    now = datetime.now(timezone.utc)
    networks = await hass.async_add_executor_job(
        lambda: [tracks.build_network(n, lat, lon, now) for n in raw]
    )
    networks.sort(key=lambda n: n["distance_km"])
    mid_lat, mid_lon = (box["MinLat"] + box["MaxLat"]) / 2, (box["MinLon"] + box["MaxLon"]) / 2
    radius = tracks.distance_km(mid_lat, mid_lon, box["MaxLat"], box["MaxLon"])
    groomers = tracks.active_groomers(machines, mid_lat, mid_lon, radius, now)
    networks = await hass.async_add_executor_job(tracks.with_machines, networks, groomers)
    connection.send_result(msg["id"], {"center": [lat, lon], "networks": networks, "groomers": groomers})


async def async_setup_entry(hass: HomeAssistant, entry: SkitracksConfigEntry) -> bool:
    coordinator = SkitracksCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.data[DOMAIN].async_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))

    if coordinator.mode == MODE_NEARBY:
        @callback
        def _moved(_event: Event) -> None:
            last = coordinator.fetched_center
            if last and tracks.distance_km(*last, *coordinator.center()) >= MOVE_THRESHOLD_KM:
                hass.async_create_task(coordinator.async_request_refresh())

        entry.async_on_unload(
            async_track_state_change_event(hass, [coordinator.location_entity], _moved)
        )
    return True


async def _reload(hass: HomeAssistant, entry: SkitracksConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SkitracksConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
