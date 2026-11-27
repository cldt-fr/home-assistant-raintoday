"""Tests for the RainToday config flow."""

from __future__ import annotations

import re

from homeassistant import config_entries
from homeassistant.const import CONF_LATITUDE, CONF_LOCATION, CONF_LONGITUDE, CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.raintoday.const import (
    CONF_AREA_ID,
    CONF_LOCATION_ID,
    CONF_WEATHER_SEARCH,
    DOMAIN,
    NO_WEATHER,
)

PARIS = {CONF_LATITUDE: 48.8566, CONF_LONGITUDE: 2.3522}


async def _start(hass: HomeAssistant):
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})


async def test_rain_only(hass: HomeAssistant, mock_api) -> None:
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Home", CONF_LOCATION: PARIS}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Home"
    assert result["data"][CONF_AREA_ID] == "UWZFR4916"
    assert CONF_LOCATION_ID not in result["data"]


async def test_with_weather(hass: HomeAssistant, mock_api) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Home", CONF_LOCATION: PARIS, CONF_WEATHER_SEARCH: "Paris"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "weather_location"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_LOCATION_ID: "1841939"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_LOCATION_ID] == "1841939"
    assert result["data"]["country_code"] == "33"


async def test_weather_skipped(hass: HomeAssistant, mock_api) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Home", CONF_LOCATION: PARIS, CONF_WEATHER_SEARCH: "Paris"}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_LOCATION_ID: NO_WEATHER})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert CONF_LOCATION_ID not in result["data"]


async def test_outside_coverage(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(re.compile("lookupCoord"), text="[]")
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "NYC", CONF_LOCATION: {CONF_LATITUDE: 40.7, CONF_LONGITUDE: -74.0}}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "outside_coverage"}


async def test_cannot_connect(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(re.compile("lookupCoord"), status=500)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Home", CONF_LOCATION: PARIS}
    )
    assert result["errors"] == {"base": "cannot_connect"}


async def test_already_configured(hass: HomeAssistant, mock_api) -> None:
    for _ in range(2):
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_NAME: "Home", CONF_LOCATION: PARIS}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options_flow_zoom(hass: HomeAssistant, mock_api) -> None:
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.raintoday.const import CONF_RADAR_ZOOM

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Home",
        data={**PARIS, CONF_AREA_ID: "UWZFR4916", "country_code": "33"},
        unique_id="x",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_RADAR_ZOOM: 10})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options[CONF_RADAR_ZOOM] == 10
