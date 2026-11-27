"""Sensors for RainToday."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

from . import nowcast
from .api import RainChart
from .coordinator import RainCoordinator, RainTodayConfigEntry
from .entity import RainTodayEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class RainSensorDescription(SensorEntityDescription):
    value_fn: Callable[[RainChart, datetime], Any]
    attrs_fn: Callable[[RainChart, datetime], dict[str, Any]] | None = None


SENSORS: tuple[RainSensorDescription, ...] = (
    RainSensorDescription(
        key="precipitation_intensity",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=nowcast.current_intensity,
        attrs_fn=lambda chart, now: {
            "forecast": nowcast.forecast_attribute(chart, now),
            "area_id": chart.area_id,
            "radar_time": chart.start_time.isoformat(),
            "computed_at": chart.created_at.isoformat(),
            "scale_max": chart.domain_max,
        },
    ),
    RainSensorDescription(
        key="max_precipitation_intensity",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=nowcast.max_intensity,
    ),
    RainSensorDescription(
        key="minutes_until_rain",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=nowcast.minutes_until_rain,
    ),
    RainSensorDescription(
        key="rain_start",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=nowcast.next_rain_start,
    ),
    RainSensorDescription(
        key="rain_end",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=nowcast.next_rain_end,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: RainTodayConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data.rain
    async_add_entities(RainSensor(coordinator, entry, d) for d in SENSORS)


class MinuteTickMixin(RainTodayEntity[RainCoordinator]):
    """Re-evaluate the state every minute: values are relative to "now"."""

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_track_time_interval(self.hass, self._tick, timedelta(minutes=1)))

    @callback
    def _tick(self, _now: datetime) -> None:
        self.async_write_ha_state()


class RainSensor(MinuteTickMixin, SensorEntity):
    entity_description: RainSensorDescription

    def __init__(
        self, coordinator: RainCoordinator, entry: RainTodayConfigEntry, description: RainSensorDescription
    ) -> None:
        super().__init__(coordinator, entry, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data, dt_util.utcnow())

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data, dt_util.utcnow())
