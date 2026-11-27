"""Constants for the RainToday integration."""

from datetime import timedelta
from typing import Final

DOMAIN: Final = "raintoday"
ATTRIBUTION: Final = "Data provided by MeteoGroup (RainToday)"
MANUFACTURER: Final = "MeteoGroup"

CONF_AREA_ID: Final = "area_id"
CONF_LOCATION_ID: Final = "location_id"
CONF_LOCATION_NAME: Final = "location_name"
CONF_COUNTRY_CODE: Final = "country_code"
CONF_WEATHER_SEARCH: Final = "weather_search"

RAIN_UPDATE_INTERVAL: Final = timedelta(minutes=5)
WEATHER_UPDATE_INTERVAL: Final = timedelta(minutes=30)
RADAR_FRAMES_TTL: Final = timedelta(minutes=5)

NO_WEATHER: Final = "__none__"

# ISO 3166 country (Home Assistant) -> MeteoGroup country code (used by radar products).
COUNTRY_CODES: Final = {
    "FR": "33",
    "DE": "49",
    "GB": "44",
    "IE": "353",
    "NL": "31",
    "CH": "41",
    "BE": "32",
    "LU": "352",
    "AT": "43",
}

CARD_URL_BASE: Final = "/raintoday_static"
CARD_FILENAME: Final = "raintoday-card.js"

CONF_RADAR_ZOOM: Final = "radar_zoom"
DEFAULT_RADAR_ZOOM: Final = 9
MIN_RADAR_ZOOM: Final = 5
MAX_RADAR_ZOOM: Final = 11
