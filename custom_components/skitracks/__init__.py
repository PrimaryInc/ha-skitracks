"""Skitracks: grooming status for cross-country ski tracks."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import websocket_api
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.typing import ConfigType
import homeassistant.helpers.config_validation as cv
import voluptuous as vol

from . import tracks
from .const import DOMAIN, MODE_NEARBY, MOVE_THRESHOLD_KM
from .coordinator import SkitracksConfigEntry, SkitracksCoordinator

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.SENSOR]
CARD_URL = f"/{DOMAIN}_static/skitracks-card.js"
CARD_VERSION = "0.1.0"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the dashboard card and register its data commands."""
    card = Path(__file__).parent / "frontend" / "skitracks-card.js"
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(card), False)])
    add_extra_js_url(hass, f"{CARD_URL}?v={CARD_VERSION}")
    websocket_api.async_register_command(hass, ws_entries)
    websocket_api.async_register_command(hass, ws_data)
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
@callback
def ws_data(hass: HomeAssistant, connection, msg: dict) -> None:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if wanted := msg.get("entry_id"):
        entries = [e for e in entries if e.entry_id == wanted]
    if not entries or not entries[0].runtime_data.data:
        connection.send_error(msg["id"], "not_found", "No Skitracks entry loaded")
        return
    connection.send_result(msg["id"], {"title": entries[0].title, **entries[0].runtime_data.data})


async def async_setup_entry(hass: HomeAssistant, entry: SkitracksConfigEntry) -> bool:
    coordinator = SkitracksCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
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
