"""Weather entity for RainToday."""

from __future__ import annotations

import math
from datetime import datetime

from homeassistant.components.weather import (
    ATTR_CONDITION_CLEAR_NIGHT,
    ATTR_CONDITION_CLOUDY,
    ATTR_CONDITION_FOG,
    ATTR_CONDITION_HAIL,
    ATTR_CONDITION_LIGHTNING,
    ATTR_CONDITION_LIGHTNING_RAINY,
    ATTR_CONDITION_PARTLYCLOUDY,
    ATTR_CONDITION_POURING,
    ATTR_CONDITION_RAINY,
    ATTR_CONDITION_SNOWY,
    ATTR_CONDITION_SNOWY_RAINY,
    ATTR_CONDITION_SUNNY,
    Forecast,
    SingleCoordinatorWeatherEntity,
    WeatherEntityFeature,
)
from homeassistant.const import UnitOfPrecipitationDepth, UnitOfPressure, UnitOfSpeed, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.sun import is_up
from homeassistant.util import dt as dt_util

from .api import WeatherPeriod
from .const import ATTRIBUTION
from .coordinator import RainTodayConfigEntry, WeatherCoordinator
from .entity import device_info

PARALLEL_UPDATES = 0


def condition(code: int | None, cloud_cover: float | None, daytime: bool = True) -> str | None:
    """Map a MeteoGroup `ww` code (+ cloud cover in octas) to a Home Assistant condition.

    Codes >= 10 follow the WMO present-weather table; codes below 10 are used by the
    feed for dry weather and are resolved from cloud cover.
    """
    if code is None and cloud_cover is None:
        return None
    ww = code if code is not None else 0
    if ww >= 10:
        if ww in (17, 29) or 91 <= ww <= 99:
            return ATTR_CONDITION_LIGHTNING_RAINY if ww != 17 else ATTR_CONDITION_LIGHTNING
        if ww in (10, 11, 12) or 40 <= ww <= 49:
            return ATTR_CONDITION_FOG
        if ww in (87, 88, 89, 90, 27):
            return ATTR_CONDITION_HAIL
        if ww in (66, 67, 68, 69, 83, 84, 23, 26):
            return ATTR_CONDITION_SNOWY_RAINY
        if 70 <= ww <= 79 or ww in (85, 86, 22, 36, 37, 38, 39):
            return ATTR_CONDITION_SNOWY
        if ww in (65, 81, 82):
            return ATTR_CONDITION_POURING
        if 50 <= ww <= 64 or ww == 80 or ww in (14, 15, 16, 20, 21, 24, 25):
            return ATTR_CONDITION_RAINY
    octas = cloud_cover if cloud_cover is not None else 0
    if octas <= 2:
        return ATTR_CONDITION_SUNNY if daytime else ATTR_CONDITION_CLEAR_NIGHT
    if octas <= 6:
        return ATTR_CONDITION_PARTLYCLOUDY
    return ATTR_CONDITION_CLOUDY


def relative_humidity(temperature: float | None, dew_point: float | None) -> float | None:
    """Relative humidity (%) from temperature and dew point (Magnus formula)."""
    if temperature is None or dew_point is None:
        return None
    a, b = 17.625, 243.04
    rh = 100 * math.exp(a * dew_point / (b + dew_point)) / math.exp(a * temperature / (b + temperature))
    return round(min(100.0, max(0.0, rh)), 1)


async def async_setup_entry(
    hass: HomeAssistant, entry: RainTodayConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data.weather
    if coordinator is not None:
        async_add_entities([RainTodayWeather(coordinator, entry)])


class RainTodayWeather(SingleCoordinatorWeatherEntity[WeatherCoordinator]):
    """Current conditions and forecast."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_attribution = ATTRIBUTION
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_wind_speed_unit = UnitOfSpeed.KILOMETERS_PER_HOUR
    _attr_native_precipitation_unit = UnitOfPrecipitationDepth.MILLIMETERS
    _attr_supported_features = WeatherEntityFeature.FORECAST_DAILY | WeatherEntityFeature.FORECAST_HOURLY

    def __init__(self, coordinator: WeatherCoordinator, entry: RainTodayConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_weather"
        self._attr_device_info = device_info(entry)

    @property
    def _obs(self) -> WeatherPeriod | None:
        data = self.coordinator.data
        if data.observation is not None:
            return data.observation
        now = dt_util.utcnow()
        return next((h for h in data.hours if h.time >= now), None)

    def _daytime(self, when: datetime) -> bool:
        return is_up(self.hass, when)

    @property
    def condition(self) -> str | None:
        obs = self._obs
        return None if obs is None else condition(obs.weather_code, obs.cloud_cover, self._daytime(dt_util.utcnow()))

    @property
    def native_temperature(self) -> float | None:
        return None if self._obs is None else self._obs.temperature

    @property
    def native_dew_point(self) -> float | None:
        return None if self._obs is None else self._obs.dew_point

    @property
    def humidity(self) -> float | None:
        obs = self._obs
        return None if obs is None else relative_humidity(obs.temperature, obs.dew_point)

    @property
    def native_pressure(self) -> float | None:
        return None if self._obs is None else self._obs.pressure

    @property
    def native_wind_speed(self) -> float | None:
        return None if self._obs is None else self._obs.wind_speed

    @property
    def native_wind_gust_speed(self) -> float | None:
        return None if self._obs is None else self._obs.wind_gust

    @property
    def wind_bearing(self) -> float | None:
        return None if self._obs is None else self._obs.wind_bearing

    @property
    def cloud_coverage(self) -> int | None:
        obs = self._obs
        return None if obs is None or obs.cloud_cover is None else round(obs.cloud_cover / 8 * 100)

    def _forecast(self, period: WeatherPeriod, daily: bool) -> Forecast:
        forecast: Forecast = {
            "datetime": period.time.isoformat(),
            "condition": condition(
                period.weather_code, period.cloud_cover, True if daily else self._daytime(period.time)
            ),
            "native_precipitation": period.precipitation,
            "precipitation_probability": period.precipitation_probability,
            "wind_bearing": period.wind_bearing,
            "native_wind_speed": period.wind_speed,
            "native_wind_gust_speed": period.wind_gust,
        }
        if daily:
            forecast["native_temperature"] = period.max_temperature
            forecast["native_templow"] = period.min_temperature
            forecast["uv_index"] = period.uv_index
        else:
            forecast["native_temperature"] = period.temperature
            forecast["native_dew_point"] = period.dew_point
            forecast["native_pressure"] = period.pressure
            forecast["humidity"] = relative_humidity(period.temperature, period.dew_point)
        if period.cloud_cover is not None:
            forecast["cloud_coverage"] = round(period.cloud_cover / 8 * 100)
        return forecast

    def _async_forecast_daily(self) -> list[Forecast] | None:
        today = dt_util.start_of_local_day()
        return [self._forecast(d, daily=True) for d in self.coordinator.data.days if d.time.date() >= today.date()]

    def _async_forecast_hourly(self) -> list[Forecast] | None:
        now = dt_util.utcnow()
        return [
            self._forecast(h, daily=False)
            for h in self.coordinator.data.hours
            if h.time.timestamp() + (h.interval_seconds or 3600) > now.timestamp()
        ]
