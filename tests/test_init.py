"""Tests for setup and entities."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.raintoday.const import CONF_AREA_ID, CONF_COUNTRY_CODE, CONF_LOCATION_ID, DOMAIN


def _entry(with_weather: bool = True) -> MockConfigEntry:
    data = {CONF_LATITUDE: 48.8566, CONF_LONGITUDE: 2.3522, CONF_AREA_ID: "UWZFR4916", CONF_COUNTRY_CODE: "33"}
    if with_weather:
        data[CONF_LOCATION_ID] = "1841939"
    return MockConfigEntry(domain=DOMAIN, title="Home", data=data, unique_id="48.8566_2.3522")


async def test_setup_and_entities(hass: HomeAssistant, mock_api) -> None:
    hass.config.language = "en"
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    registry = er.async_get(hass)
    entities = {
        e.unique_id.removeprefix(f"{entry.entry_id}_"): e.entity_id
        for e in er.async_entries_for_config_entry(registry, entry.entry_id)
    }
    assert set(entities) == {
        "precipitation_intensity",
        "max_precipitation_intensity",
        "minutes_until_rain",
        "rain_start",
        "rain_end",
        "raining",
        "rain_expected",
        "radar",
        "weather",
    }

    # Mocked chart: radar time = now - 5 min, rain from +10 to +40 min after radar time.
    assert hass.states.get(entities["raining"]).state == "off"
    assert hass.states.get(entities["rain_expected"]).state == "on"
    assert hass.states.get(entities["minutes_until_rain"]).state in {"4", "5"}
    assert hass.states.get(entities["max_precipitation_intensity"]).state == "30.0"
    intensity = hass.states.get(entities["precipitation_intensity"])
    assert intensity.state == "0.0"
    assert len(intensity.attributes["forecast"]) > 50
    assert hass.states.get(entities["rain_start"]).state not in ("unknown", "unavailable")

    camera = hass.states.get(entities["radar"])
    assert camera.attributes["product"] == "rad_fr"

    weather = hass.states.get(entities["weather"])
    assert weather.state not in ("unknown", "unavailable")
    assert weather.attributes["temperature"] is not None

    forecast = await hass.services.async_call(
        "weather",
        "get_forecasts",
        {"entity_id": entities["weather"], "type": "daily"},
        blocking=True,
        return_response=True,
    )
    assert forecast[entities["weather"]]["forecast"]

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_camera_image(hass: HomeAssistant, mock_api) -> None:
    from homeassistant.components.camera import async_get_image

    entry = _entry(with_weather=False)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("weather.home") is None

    camera_id = next(
        e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if e.domain == "camera"
    )
    image = await async_get_image(hass, camera_id)
    assert image.content.startswith(b"\xff\xd8")
    await hass.async_block_till_done()
    state = hass.states.get(camera_id)
    assert state.attributes["map"] is True
    assert state.attributes["radar_time"]


async def test_card_registered(hass: HomeAssistant, mock_api) -> None:
    """The card is served and added to the frontend when frontend/http are loaded."""
    from unittest.mock import AsyncMock, MagicMock, patch

    from homeassistant.setup import async_setup_component

    hass.http = MagicMock(async_register_static_paths=AsyncMock())
    hass.config.components.add("frontend")
    with patch("homeassistant.components.frontend.add_extra_js_url") as add_js:
        assert await async_setup_component(hass, DOMAIN, {})
    add_js.assert_called_once()
    assert add_js.call_args.args[1].startswith("/raintoday_static/raintoday-card.js?v=")
    hass.http.async_register_static_paths.assert_awaited_once()


async def test_radar_endpoints(hass: HomeAssistant, mock_api, hass_client) -> None:
    """Frames list and per-frame overlays used by the interactive map."""
    from homeassistant.setup import async_setup_component

    assert await async_setup_component(hass, "http", {})
    entry = _entry(with_weather=False)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    client = await hass_client()
    resp = await client.get(f"/api/raintoday/{entry.entry_id}/frames")
    assert resp.status == 200
    data = await resp.json()
    assert data["product"] == "rad_fr"
    assert len(data["frames"]) > 10
    assert any(f["forecast"] for f in data["frames"]) and any(not f["forecast"] for f in data["frames"])
    (south, west), (north, east) = data["bounds"]
    assert south < 48.85 < north and west < 2.35 < east

    resp = await client.get(data["frames"][0]["path"])
    assert resp.status == 200
    assert resp.headers["Content-Type"] == "image/png"
    assert (await resp.read()).startswith(b"\x89PNG")

    assert (await client.get(f"/api/raintoday/{entry.entry_id}/overlay/000000000000.png")).status == 404
    assert (await client.get("/api/raintoday/unknown/frames")).status == 404
