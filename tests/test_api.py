"""Tests for the API parsers and nowcast helpers (no Home Assistant needed)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from custom_components.raintoday import nowcast
from custom_components.raintoday.api import (
    parse_area_lookup,
    parse_date,
    parse_radar_frames,
    parse_radar_products,
    parse_rain_chart,
    parse_search,
    parse_weather,
    pick_radar_product,
)
from custom_components.raintoday.weather import condition, relative_humidity

from .conftest import FIXTURES, load, rainy_chart

START = datetime(2026, 11, 27, 8, 20, tzinfo=UTC)


def test_parse_date() -> None:
    assert parse_date("2026-11-27 08:20:00") == START
    assert parse_date("2026-11-27T08:20:00+0000") == START
    assert parse_date("2026-11-27T08:20:00+00:00") == START


def test_parse_search() -> None:
    results = parse_search(load("search.xml"))
    paris = results[0]
    assert (paris.kind, paris.id, paris.name, paris.country_code) == ("city", "1841939", "Paris", "33")
    assert paris.label == "Paris, Ile-de-France, France"
    assert any(r.kind == "poi" for r in results)


def test_parse_area_lookup() -> None:
    assert parse_area_lookup(json.loads(load("lookup.json"))) == ["UWZFR4916"]
    assert parse_area_lookup([]) == []
    assert parse_area_lookup(None) == []


def test_dry_chart() -> None:
    chart = parse_rain_chart(json.loads(load("rainchart.json")))
    assert len(chart.points) == 61
    assert chart.interval == timedelta(minutes=1)
    assert not chart.has_rain
    assert chart.rain_starts_at is None
    assert chart.intensity is None


def test_rainy_chart_and_nowcast() -> None:
    chart = parse_rain_chart(rainy_chart(START))
    assert chart.rain_starts_at == START + timedelta(minutes=10)
    assert chart.rain_ends_at == START + timedelta(minutes=40)

    now = START + timedelta(minutes=5, seconds=30)
    assert nowcast.current_intensity(chart, now) == 0
    assert nowcast.is_raining(chart, now) is False
    assert nowcast.rain_expected(chart, now) is True
    assert nowcast.next_rain_start(chart, now) == START + timedelta(minutes=10)
    assert nowcast.minutes_until_rain(chart, now) == 4
    assert nowcast.next_rain_end(chart, now) == START + timedelta(minutes=40)
    assert nowcast.max_intensity(chart, now) == 30
    assert len(nowcast.forecast_attribute(chart, now)) == 56

    during = START + timedelta(minutes=20)
    assert nowcast.is_raining(chart, during) is True
    assert nowcast.minutes_until_rain(chart, during) == 0

    after = START + timedelta(minutes=45)
    assert nowcast.rain_expected(chart, after) is False
    assert nowcast.minutes_until_rain(chart, after) is None

    assert nowcast.current_intensity(chart, START + timedelta(hours=2)) is None


def test_parse_weather() -> None:
    weather = parse_weather(json.loads(load("weather.json")), "1841939")
    assert weather.observation is not None
    assert weather.observation.temperature is not None
    assert weather.days and weather.hours and weather.intervals
    day = weather.days[0]
    assert day.max_temperature is not None and day.min_temperature is not None
    assert day.night is not None
    assert weather.hours[0].interval_seconds == 10800


def test_parse_weather_single_object() -> None:
    weather = parse_weather({"observation": {"obse": {"obs": {"dtg": "2026-11-27T08:00:00+00:00", "tt": 4.2}}}}, "1")
    assert weather.observation is not None and weather.observation.temperature == 4.2
    assert weather.days == []


def test_radar() -> None:
    products = parse_radar_products(load("parameters.xml"))
    assert [p.id for p in products] == ["rad_de", "rad_uk", "rad_nl", "rad_ch", "rad_fr"]
    # Annecy is covered by both CH and FR radars
    assert pick_radar_product(products, 45.9, 6.12).id == "rad_ch"
    assert pick_radar_product(products, 45.9, 6.12, "33").id == "rad_fr"
    assert pick_radar_product(products, 40.7, -74.0) is None

    frames = parse_radar_frames(load("images.xml"), "https://cdn.example/rain2.0", "x")
    assert frames[0].product_id == "rad_fr"
    assert frames[0].image_url.startswith("https://cdn.example/rain2.0/rad_fr/observation/rad_")
    assert frames == sorted(frames, key=lambda f: f.time)
    assert any(f.is_forecast for f in frames) and any(not f.is_forecast for f in frames)


def test_condition_mapping() -> None:
    assert condition(1, 1) == "sunny"
    assert condition(1, 1, daytime=False) == "clear-night"
    assert condition(5, 5) == "partlycloudy"
    assert condition(7, 8) == "cloudy"
    assert condition(61, 8) == "rainy"
    assert condition(65, 8) == "pouring"
    assert condition(71, 8) == "snowy"
    assert condition(95, 8) == "lightning-rainy"
    assert condition(45, 8) == "fog"
    assert condition(None, None) is None


def test_relative_humidity() -> None:
    assert relative_humidity(10, 10) == 100
    assert 58 < relative_humidity(20, 12) < 62
    assert relative_humidity(None, 1) is None


def test_radar_map_projection() -> None:
    from custom_components.raintoday.radar_map import PolarStereographic, RadarMapRenderer, supports

    products = {p.id: p for p in parse_radar_products(load("parameters.xml"))}
    fr = products["rad_fr"]
    assert supports(fr) and supports(products["rad_de"]) and supports(products["rad_nl"])
    assert not supports(products["rad_uk"]) and not supports(products["rad_ch"])

    # Paris must land inside the French radar grid
    proj = PolarStereographic.from_proj4(fr.proj4)
    x, y = proj.forward(48.8566, 2.3522)
    col = (float(x) - fr.offset_x) / fr.pixel_width_m
    row = (fr.offset_y - float(y)) / fr.pixel_height_m
    assert 0 < col < fr.width and 0 < row < fr.height

    renderer = RadarMapRenderer(fr, 48.8566, 2.3522, width=320, height=240)
    assert renderer.tiles()
    renderer.set_basemap([(t, None) for t in renderer.tiles()])
    out = renderer.render((FIXTURES / "radar.jpg").read_bytes())
    assert out[:2] == b"\xff\xd8"
