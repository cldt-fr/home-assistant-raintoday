"""The RainToday integration."""

from __future__ import annotations

import logging

from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import RainTodayClient, RainTodayError, pick_radar_product
from .const import CONF_AREA_ID, CONF_COUNTRY_CODE, CONF_LOCATION_ID
from .coordinator import RainCoordinator, RainTodayConfigEntry, RainTodayRuntimeData, WeatherCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.CAMERA, Platform.SENSOR, Platform.WEATHER]


async def async_setup_entry(hass: HomeAssistant, entry: RainTodayConfigEntry) -> bool:
    """Set up RainToday from a config entry."""
    client = RainTodayClient(async_get_clientsession(hass), lang=_lang(hass))

    rain = RainCoordinator(hass, entry, client, entry.data[CONF_AREA_ID])
    await rain.async_config_entry_first_refresh()

    weather: WeatherCoordinator | None = None
    if location_id := entry.data.get(CONF_LOCATION_ID):
        weather = WeatherCoordinator(hass, entry, client, location_id)
        await weather.async_config_entry_first_refresh()

    radar_product = None
    try:
        radar_product = pick_radar_product(
            await client.get_radar_products(),
            entry.data[CONF_LATITUDE],
            entry.data[CONF_LONGITUDE],
            entry.data.get(CONF_COUNTRY_CODE),
        )
    except RainTodayError as err:
        _LOGGER.warning("Could not load radar products, radar camera disabled: %s", err)

    entry.runtime_data = RainTodayRuntimeData(client, rain, weather, radar_product)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RainTodayConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


def _lang(hass: HomeAssistant) -> str:
    language = (hass.config.language or "en").split("-")[0]
    country = hass.config.country or {"fr": "FR", "de": "DE", "nl": "NL", "en": "GB"}.get(language, "GB")
    return f"{language}_{country}"
