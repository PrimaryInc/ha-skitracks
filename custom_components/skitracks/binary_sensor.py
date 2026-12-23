"""One "being prepared" sensor per favourite track."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SkitracksConfigEntry
from .favorites import Favorites

PREFIX = f"{DOMAIN}_favorite_"


async def async_setup_entry(
    hass: HomeAssistant, entry: SkitracksConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    favorites: Favorites = hass.data[DOMAIN]
    if favorites.owner not in (None, entry.entry_id):
        return  # another entry already carries them
    favorites.owner = entry.entry_id
    added: set[int] = set()

    @callback
    def _sync() -> None:
        wanted = {i["id"]: i for i in favorites.items}
        registry = er.async_get(hass)
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
            if entity.unique_id.startswith(PREFIX) and int(entity.unique_id[len(PREFIX):]) not in wanted:
                registry.async_remove(entity.entity_id)
        added.intersection_update(wanted)
        new = [FavoritePreparing(favorites, wanted[i]) for i in wanted if i not in added]
        added.update(wanted)
        if new:
            async_add_entities(new)

    @callback
    def _release() -> None:
        favorites.owner = None

    entry.async_on_unload(favorites.async_add_listener(_sync))
    entry.async_on_unload(_release)
    _sync()


class FavoritePreparing(CoordinatorEntity[Favorites], BinarySensorEntity):
    """On while a grooming machine is working on the track."""

    _attr_has_entity_name = True
    _attr_translation_key = "preparing"
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_attribution = "Data from ViaTracks (skiappen.no)"

    def __init__(self, favorites: Favorites, item: dict) -> None:
        super().__init__(favorites)
        self._id = item["id"]
        self._attr_unique_id = f"{PREFIX}{item['id']}"
        self._attr_translation_placeholders = {"track": item["name"]}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, "favorites")}, name="Ski track favourites",
            entry_type=DeviceEntryType.SERVICE, manufacturer="ViaTracks",
        )

    @property
    def available(self) -> bool:
        return super().available and self._id in self.coordinator.data

    @property
    def is_on(self) -> bool:
        machine = self.coordinator.data.get(self._id, {}).get("machine")
        return bool(machine and machine["state"] == "active")

    @property
    def extra_state_attributes(self):
        net = self.coordinator.data.get(self._id)
        if not net:
            return None
        return {
            "track": net["name"], "club": net["club"], "last_groomed": net["last_groomed"],
            "machine": (net["machine"] or {}).get("name"),
        }
