"""Binary sensors for RainToday."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import nowcast
from .api import RainChart
from .coordinator import RainCoordinator, RainTodayConfigEntry
from .sensor import MinuteTickMixin

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class RainBinaryDescription(BinarySensorEntityDescription):
    value_fn: Callable[[RainChart, datetime], bool | None]


BINARY_SENSORS: tuple[RainBinaryDescription, ...] = (
    RainBinaryDescription(
        key="raining",
        device_class=BinarySensorDeviceClass.MOISTURE,
        value_fn=nowcast.is_raining,
    ),
    RainBinaryDescription(
        key="rain_expected",
        value_fn=nowcast.rain_expected,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: RainTodayConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data.rain
    async_add_entities(RainBinarySensor(coordinator, entry, d) for d in BINARY_SENSORS)


class RainBinarySensor(MinuteTickMixin, BinarySensorEntity):
    entity_description: RainBinaryDescription

    def __init__(
        self, coordinator: RainCoordinator, entry: RainTodayConfigEntry, description: RainBinaryDescription
    ) -> None:
        super().__init__(coordinator, entry, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.value_fn(self.coordinator.data, dt_util.utcnow())
