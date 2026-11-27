"""Base entity for RainToday."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator

from .const import ATTRIBUTION, DOMAIN, MANUFACTURER
from .coordinator import RainTodayConfigEntry


def device_info(entry: RainTodayConfigEntry) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer=MANUFACTURER,
        model="RainToday",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url="https://www.meteogroup.com",
    )


class RainTodayEntity[T: DataUpdateCoordinator](CoordinatorEntity[T]):
    """Common entity attributes."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: T, entry: RainTodayConfigEntry, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = device_info(entry)
