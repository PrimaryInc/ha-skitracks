"""Sensors: area summary, plus one per hand-picked network."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, MODE_SELECTED
from .coordinator import SkitracksConfigEntry, SkitracksCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry: SkitracksConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [LastGroomed(coordinator), Groomed24h(coordinator)]
    # With a single chosen track the two summary sensors already describe it.
    if coordinator.mode == MODE_SELECTED and len(coordinator.selected) > 1:
        entities += [NetworkGroomed(coordinator, n) for n in coordinator.selected]
    async_add_entities(entities)


def _summary(network: dict[str, Any]) -> dict[str, Any]:
    return {k: network[k] for k in ("name", "club", "distance_km", "last_groomed", "total_km", "groomed_24h_km")}


class _Base(CoordinatorEntity[SkitracksCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_attribution = "Data from ViaTracks (skiappen.no)"

    def __init__(self, coordinator: SkitracksCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name=entry.title,
            entry_type=DeviceEntryType.SERVICE, manufacturer="ViaTracks",
        )


class LastGroomed(_Base):
    """Most recent grooming among all networks in this entry."""

    _attr_translation_key = "last_groomed"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _unrecorded_attributes = frozenset({"tracks"})

    def __init__(self, coordinator: SkitracksCoordinator) -> None:
        super().__init__(coordinator, "last_groomed")

    def _latest(self) -> dict | None:
        groomed = [n for n in self.coordinator.data["networks"] if n["last_groomed"]]
        return max(groomed, key=lambda n: n["last_groomed"], default=None)

    @property
    def native_value(self):
        latest = self._latest()
        return dt_util.parse_datetime(latest["last_groomed"]) if latest else None

    @property
    def extra_state_attributes(self):
        latest = self._latest()
        return {
            "track": latest["name"] if latest else None,
            "tracks": [_summary(n) for n in self.coordinator.data["networks"][:15]],
        }


class Groomed24h(_Base):
    """Kilometres of track groomed in the last 24 hours."""

    _attr_translation_key = "groomed_24h"
    _attr_device_class = SensorDeviceClass.DISTANCE
    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: SkitracksCoordinator) -> None:
        super().__init__(coordinator, "groomed_24h")

    @property
    def native_value(self):
        return round(sum(n["groomed_24h_km"] for n in self.coordinator.data["networks"]), 1)


class NetworkGroomed(_Base):
    """Last grooming of one hand-picked network, on a device named after the track."""

    _attr_translation_key = "last_groomed"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: SkitracksCoordinator, chosen: dict) -> None:
        super().__init__(coordinator, f"network_{chosen['id']}")
        self._id = chosen["id"]
        entry_id = coordinator.config_entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_{chosen['id']}")}, name=chosen["name"],
            entry_type=DeviceEntryType.SERVICE, manufacturer="ViaTracks",
        )

    def _network(self) -> dict | None:
        return next((n for n in self.coordinator.data["networks"] if n["id"] == self._id), None)

    @property
    def available(self) -> bool:
        return super().available and self._network() is not None

    @property
    def native_value(self):
        network = self._network()
        return dt_util.parse_datetime(network["last_groomed"]) if network and network["last_groomed"] else None

    @property
    def extra_state_attributes(self):
        network = self._network()
        return _summary(network) if network else None
