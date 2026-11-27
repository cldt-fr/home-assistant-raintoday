"""Data update coordinators for RainToday."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import RadarProduct, RainChart, RainTodayClient, RainTodayError, Weather
from .const import DOMAIN, RAIN_UPDATE_INTERVAL, WEATHER_UPDATE_INTERVAL
from .radar import RadarService

_LOGGER = logging.getLogger(__name__)


@dataclass
class RainTodayRuntimeData:
    client: RainTodayClient
    rain: RainCoordinator
    weather: WeatherCoordinator | None
    radar_product: RadarProduct | None
    radar: RadarService | None = None


type RainTodayConfigEntry = ConfigEntry[RainTodayRuntimeData]


class RainCoordinator(DataUpdateCoordinator[RainChart]):
    """Fetch the minute-by-minute nowcast."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: RainTodayClient, area_id: str) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} rain {area_id}",
            update_interval=RAIN_UPDATE_INTERVAL,
        )
        self.client = client
        self.area_id = area_id

    async def _async_update_data(self) -> RainChart:
        try:
            return await self.client.get_rain_chart(self.area_id)
        except RainTodayError as err:
            raise UpdateFailed(str(err)) from err


class WeatherCoordinator(DataUpdateCoordinator[Weather]):
    """Fetch observation and forecast."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: RainTodayClient, location_id: str) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} weather {location_id}",
            update_interval=WEATHER_UPDATE_INTERVAL,
        )
        self.client = client
        self.location_id = location_id

    async def _async_update_data(self) -> Weather:
        try:
            return await self.client.get_weather(self.location_id)
        except RainTodayError as err:
            raise UpdateFailed(str(err)) from err
