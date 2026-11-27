"""Config flow for RainToday."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_LATITUDE, CONF_LOCATION, CONF_LONGITUDE, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    LocationSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .api import Location, RainTodayClient, RainTodayError
from .const import (
    CONF_AREA_ID,
    CONF_COUNTRY_CODE,
    CONF_LOCATION_ID,
    CONF_LOCATION_NAME,
    CONF_RADAR_ZOOM,
    CONF_WEATHER_SEARCH,
    COUNTRY_CODES,
    DEFAULT_RADAR_ZOOM,
    DOMAIN,
    MAX_RADAR_ZOOM,
    MIN_RADAR_ZOOM,
    NO_WEATHER,
)

_LOGGER = logging.getLogger(__name__)


class RainTodayConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for RainToday."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> RainTodayOptionsFlow:
        return RainTodayOptionsFlow()

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._title = ""
        self._results: dict[str, Location] = {}

    def _client(self) -> RainTodayClient:
        return RainTodayClient(async_get_clientsession(self.hass))

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            latitude = float(user_input[CONF_LOCATION][CONF_LATITUDE])
            longitude = float(user_input[CONF_LOCATION][CONF_LONGITUDE])
            await self.async_set_unique_id(f"{latitude:.4f}_{longitude:.4f}")
            self._abort_if_unique_id_configured()

            try:
                area_id = await self._client().lookup_area_id(latitude, longitude)
            except RainTodayError:
                _LOGGER.exception("Area lookup failed")
                errors["base"] = "cannot_connect"
            else:
                if area_id is None:
                    errors["base"] = "outside_coverage"
                else:
                    self._title = user_input[CONF_NAME]
                    self._data = {
                        CONF_LATITUDE: latitude,
                        CONF_LONGITUDE: longitude,
                        CONF_AREA_ID: area_id,
                        CONF_COUNTRY_CODE: COUNTRY_CODES.get((self.hass.config.country or "").upper()),
                    }
                    if search := (user_input.get(CONF_WEATHER_SEARCH) or "").strip():
                        return await self._async_search(search)
                    return self._create()

        defaults = user_input or {
            CONF_NAME: self.hass.config.location_name,
            CONF_LOCATION: {CONF_LATITUDE: self.hass.config.latitude, CONF_LONGITUDE: self.hass.config.longitude},
        }
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): TextSelector(),
                vol.Required(CONF_LOCATION): LocationSelector(),
                vol.Optional(CONF_WEATHER_SEARCH): TextSelector(),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, defaults),
            errors=errors,
        )

    async def _async_search(self, query: str) -> ConfigFlowResult:
        try:
            results = await self._client().search(query, limit=10)
        except RainTodayError:
            _LOGGER.exception("Location search failed")
            results = []
        self._results = {loc.id: loc for loc in results if loc.kind == "city"} or {loc.id: loc for loc in results}
        return await self.async_step_weather_location()

    async def async_step_weather_location(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            choice = user_input[CONF_LOCATION_ID]
            if choice != NO_WEATHER and (location := self._results.get(choice)):
                self._data[CONF_LOCATION_ID] = location.id
                self._data[CONF_LOCATION_NAME] = location.label
                self._data[CONF_COUNTRY_CODE] = location.country_code or self._data.get(CONF_COUNTRY_CODE)
            return self._create()

        options = [SelectOptionDict(value=loc.id, label=loc.label) for loc in self._results.values()]
        options.append(SelectOptionDict(value=NO_WEATHER, label="—"))
        return self.async_show_form(
            step_id="weather_location",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_LOCATION_ID, default=options[0]["value"]): SelectSelector(
                        SelectSelectorConfig(options=options, mode=SelectSelectorMode.LIST)
                    )
                }
            ),
            description_placeholders={"count": str(len(self._results))},
        )

    def _create(self) -> ConfigFlowResult:
        return self.async_create_entry(title=self._title, data=self._data)


class RainTodayOptionsFlow(OptionsFlow):
    """Options: radar map zoom."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data={CONF_RADAR_ZOOM: int(user_input[CONF_RADAR_ZOOM])})
        current = self.config_entry.options.get(CONF_RADAR_ZOOM, DEFAULT_RADAR_ZOOM)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_RADAR_ZOOM, default=current): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_RADAR_ZOOM, max=MAX_RADAR_ZOOM, step=1, mode=NumberSelectorMode.SLIDER
                        )
                    )
                }
            ),
        )
