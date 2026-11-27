"""Fixtures for RainToday tests."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def rainy_chart(start: datetime, rain_from: int = 10, rain_to: int = 40) -> dict:
    values = lambda v: [v if rain_from <= i < rain_to else 0 for i in range(61)]
    return {
        "precAngle": 250,
        "domainMax": 100,
        "domainMin": 0,
        "avg": values(30),
        "min": values(10),
        "max": values(55),
        "startMin": rain_from,
        "endMin": rain_to,
        "intensity": 2,
        "uwzid": "UWZFR4916",
        "winddir": "250",
        "startdtg": start.strftime("%Y-%m-%d %H:%M:%S"),
        "creationdtg": (start + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S"),
        "interval": "60000",
    }


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations in all tests."""
    return


@pytest.fixture
def mock_api(aioclient_mock):
    """Mock every RainToday endpoint with recorded fixtures (rain starting in ~5 min)."""
    start = datetime.now(UTC).replace(second=0, microsecond=0) - timedelta(minutes=5)
    aioclient_mock.get(re.compile(r"lookupCoord"), text=load("lookup.json"))
    aioclient_mock.get(re.compile(r"getRainChart"), text=json.dumps(rainy_chart(start)))
    aioclient_mock.get(re.compile(r"SearchFeed\.php"), text=load("search.xml"))
    aioclient_mock.get(re.compile(r"WeatherServiceFeed\.php"), text=load("weather.json"))
    aioclient_mock.get(re.compile(r"MapService\.php"), text=load("parameters.xml"))
    aioclient_mock.get(re.compile(r"images\.xml"), text=load("images.xml"))
    aioclient_mock.get(re.compile(r"\.jpg"), content=(FIXTURES / "radar.jpg").read_bytes())
    aioclient_mock.get(re.compile(r"tile\.openstreetmap\.org"), content=(FIXTURES / "tile.png").read_bytes())
    return aioclient_mock
