"""The RainToday integration."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import RainTodayClient, RainTodayError, pick_radar_product
from .const import (
    CARD_FILENAME,
    CARD_URL_BASE,
    CONF_AREA_ID,
    CONF_COUNTRY_CODE,
    CONF_LOCATION_ID,
    CONF_RADAR_ZOOM,
    DEFAULT_RADAR_ZOOM,
    DOMAIN,
)
from .coordinator import RainCoordinator, RainTodayConfigEntry, RainTodayRuntimeData, WeatherCoordinator
from .radar import RadarService
from .views import RadarFramesView, RadarOverlayView

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.CAMERA, Platform.SENSOR, Platform.WEATHER]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the dashboard card, register it in the frontend and add the radar endpoints."""
    if hass.http is not None:
        hass.http.register_view(RadarFramesView(hass))
        hass.http.register_view(RadarOverlayView(hass))
    await _async_register_card(hass)
    return True


async def _async_register_card(hass: HomeAssistant) -> None:
    if hass.http is None or "frontend" not in hass.config.components:
        return
    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    root = Path(__file__).parent
    version = await hass.async_add_executor_job(lambda: json.loads((root / "manifest.json").read_text())["version"])
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL_BASE, str(root / "frontend"), cache_headers=False)]
    )
    add_extra_js_url(hass, f"{CARD_URL_BASE}/{CARD_FILENAME}?v={version}")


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

    radar = None
    if radar_product is not None:
        radar = RadarService(
            hass,
            client,
            radar_product,
            entry.data[CONF_LATITUDE],
            entry.data[CONF_LONGITUDE],
            int(entry.options.get(CONF_RADAR_ZOOM, DEFAULT_RADAR_ZOOM)),
        )
    entry.runtime_data = RainTodayRuntimeData(client, rain, weather, radar_product, radar)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: RainTodayConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: RainTodayConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


def _lang(hass: HomeAssistant) -> str:
    language = (hass.config.language or "en").split("-")[0]
    country = hass.config.country or {"fr": "FR", "de": "DE", "nl": "NL", "en": "GB"}.get(language, "GB")
    return f"{language}_{country}"
