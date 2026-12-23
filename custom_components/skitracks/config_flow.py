"""Config and options flow: follow a location, or pick tracks by hand."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import homeassistant.helpers.config_validation as cv
import voluptuous as vol

from . import api, tracks
from .const import (
    CONF_LOCATION, CONF_MODE, CONF_NETWORKS, CONF_RADIUS, DEFAULT_LOCATION, DEFAULT_RADIUS,
    DOMAIN, MAX_RADIUS, MODE_NEARBY, MODE_SELECTED,
)


def _area_schema(entity: str, radius: float) -> vol.Schema:
    return vol.Schema({
        vol.Required(CONF_LOCATION, default=entity): selector.EntitySelector(
            selector.EntitySelectorConfig(domain=["zone", "person", "device_tracker"])
        ),
        vol.Required(CONF_RADIUS, default=radius): selector.NumberSelector(
            selector.NumberSelectorConfig(min=2, max=MAX_RADIUS, step=1, unit_of_measurement="km")
        ),
    })


async def _search(hass: HomeAssistant, entity: str, radius: float) -> list[dict]:
    """Networks around the entity, nearest first, without their geometry."""
    state = hass.states.get(entity)
    lat = state.attributes.get("latitude") if state else None
    lon = state.attributes.get("longitude") if state else None
    if lat is None or lon is None:
        lat, lon = hass.config.latitude, hass.config.longitude
    raw = await api.networks_in_area(async_get_clientsession(hass), tracks.bounding_box(lat, lon, radius), False)
    found = [
        {
            "id": n["RouteNetworkID"], "name": (n.get("Name") or "").strip(),
            "lat": n["Latitude"], "lon": n["Longitude"],
            "km": tracks.distance_km(lat, lon, n["Latitude"], n["Longitude"]),
        }
        for n in raw
    ]
    return sorted(found, key=lambda n: n["km"])


def _pick_schema(found: list[dict], chosen: list[str]) -> vol.Schema:
    options = {str(n["id"]): f"{n['name']} ({n['km']:.0f} km)" for n in found}
    return vol.Schema({
        vol.Required(CONF_NETWORKS, default=[c for c in chosen if c in options]): cv.multi_select(options)
    })


def _stored(found: list[dict], ids: list[str]) -> list[dict]:
    return [{k: n[k] for k in ("id", "name", "lat", "lon")} for n in found if str(n["id"]) in ids]


class _Steps:
    """Steps shared by setup and options."""

    hass: HomeAssistant
    _found: list[dict]
    _data: dict[str, Any]

    def _current(self) -> dict[str, Any]:
        return {}

    async def async_step_nearby(self, user_input=None):
        errors: dict[str, str] = {}
        if user_input is not None:
            return self._finish({CONF_MODE: MODE_NEARBY, **user_input})
        now = self._current()
        return self.async_show_form(
            step_id="nearby", errors=errors,
            data_schema=_area_schema(
                now.get(CONF_LOCATION, DEFAULT_LOCATION), now.get(CONF_RADIUS, DEFAULT_RADIUS)
            ),
        )

    async def async_step_selected(self, user_input=None):
        errors: dict[str, str] = {}
        now = self._current()
        if user_input is not None:
            try:
                self._found = await _search(self.hass, user_input[CONF_LOCATION], user_input[CONF_RADIUS])
            except api.SkitracksError:
                errors["base"] = "cannot_connect"
            else:
                # Keep already chosen tracks selectable even when outside this search.
                ids = {n["id"] for n in self._found}
                self._found += [{**n, "km": 0} for n in now.get(CONF_NETWORKS, []) if n["id"] not in ids]
                if self._found:
                    self._data = {CONF_MODE: MODE_SELECTED, **user_input}
                    return await self.async_step_pick()
                errors["base"] = "no_tracks"
        return self.async_show_form(
            step_id="selected", errors=errors,
            data_schema=_area_schema(
                now.get(CONF_LOCATION, DEFAULT_LOCATION), now.get(CONF_RADIUS, DEFAULT_RADIUS)
            ),
        )

    async def async_step_pick(self, user_input=None):
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input[CONF_NETWORKS]:
                return self._finish({**self._data, CONF_NETWORKS: _stored(self._found, user_input[CONF_NETWORKS])})
            errors["base"] = "choose_one"
        chosen = [str(n["id"]) for n in self._current().get(CONF_NETWORKS, [])]
        return self.async_show_form(step_id="pick", errors=errors, data_schema=_pick_schema(self._found, chosen))


class SkitracksConfigFlow(_Steps, ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="user", menu_options=["nearby", "selected"])

    def _finish(self, data: dict[str, Any]) -> ConfigFlowResult:
        state = self.hass.states.get(data[CONF_LOCATION])
        place = state.name if state else data[CONF_LOCATION]
        if data[CONF_MODE] == MODE_NEARBY:
            title = f"Ski tracks near {place}"
        else:
            names = [n["name"] for n in data[CONF_NETWORKS]]
            title = names[0] if len(names) == 1 else f"{names[0]} +{len(names) - 1}"
        return self.async_create_entry(title=title, data=data)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return SkitracksOptionsFlow()


class SkitracksOptionsFlow(_Steps, OptionsFlow):
    def _current(self) -> dict[str, Any]:
        return {**self.config_entry.data, **self.config_entry.options}

    async def async_step_init(self, user_input=None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=["nearby", "selected"])

    def _finish(self, data: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(data=data)
