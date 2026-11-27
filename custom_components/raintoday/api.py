"""Async client for the (unofficial) RainToday / MeteoGroup APIs.

Python port of https://github.com/cldt-fr/typescript-raintoday-api.
Only depends on aiohttp, so it can be used outside Home Assistant.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import aiohttp

WEATHERPRO_URL = "https://weatherpro.consumer.meteogroup.com/weatherpro"
ALERTSPRO_URL = "https://feed.alertspro.meteogroup.com/AlertsPro"
MAPSERVICE_URL = "https://mapservice.weatherpro.meteogroup.de"
RADAR_CDN_URL = "https://cdn.meteogroup.de/images/mapengine/rain2.0"
MAP_PRODUCT_ID = "de.meteogroup.RainToday"

DEFAULT_TIMEOUT = 15
USER_AGENT = "home-assistant-raintoday (+https://github.com/cldt-fr/home-assistant-raintoday)"


class RainTodayError(Exception):
    """Base error."""


class RainTodayConnectionError(RainTodayError):
    """Network error, timeout or non-2xx response."""


class RainTodayNotFoundError(RainTodayError):
    """Unknown area, location outside coverage, no data."""


class RainTodayParseError(RainTodayError):
    """Unexpected payload."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n


def _int(value: Any) -> int | None:
    n = _num(value)
    return None if n is None else int(n)


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def parse_date(value: str) -> datetime:
    """Parse `YYYY-MM-DD HH:mm:ss` (UTC) or ISO-8601 (`+0000` / `+00:00`) into an aware datetime."""
    text = value.strip()
    if len(text) == 19 and text[10] in " T":
        return datetime.fromisoformat(text.replace(" ", "T")).replace(tzinfo=UTC)
    if len(text) >= 5 and text[-5] in "+-" and text[-3] != ":":
        text = f"{text[:-2]}:{text[-2:]}"
    parsed = datetime.fromisoformat(text)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class Location:
    """Search result (city or point of interest)."""

    kind: str
    id: str
    name: str
    latitude: float
    longitude: float
    country_code: str
    country_name: str
    province_name: str | None = None
    timezone: str | None = None
    inhabitants: int | None = None

    @property
    def label(self) -> str:
        parts = [self.name, self.province_name, self.country_name]
        return ", ".join(p for p in parts if p)


@dataclass(slots=True)
class RainChartPoint:
    time: datetime
    offset_minutes: float
    avg: float
    min: float
    max: float


@dataclass(slots=True)
class RainChart:
    """Minute-by-minute rain nowcast (~60 min) for an area."""

    area_id: str
    start_time: datetime
    created_at: datetime
    interval: timedelta
    domain_min: float
    domain_max: float
    points: list[RainChartPoint]
    rain_starts_at: datetime | None
    rain_ends_at: datetime | None
    intensity: int | None
    wind_direction: float
    precipitation_angle: float
    raw: dict[str, Any] = field(repr=False)

    @property
    def has_rain(self) -> bool:
        return any(p.max > 0 or p.avg > 0 for p in self.points)

    def point_at(self, when: datetime) -> RainChartPoint | None:
        """Point covering `when`, None when outside the chart."""
        if not self.points or when < self.start_time:
            return None
        index = int((when - self.start_time) / self.interval)
        return self.points[index] if index < len(self.points) else None

    def upcoming(self, now: datetime) -> list[RainChartPoint]:
        """Points from the one covering `now` onwards."""
        return [p for p in self.points if p.time + self.interval > now]


@dataclass(slots=True)
class WeatherPeriod:
    """Observation or forecast period, with readable field names."""

    time: datetime
    interval_seconds: int | None = None
    temperature: float | None = None
    max_temperature: float | None = None
    min_temperature: float | None = None
    dew_point: float | None = None
    wind_bearing: float | None = None
    wind_speed: float | None = None
    wind_gust: float | None = None
    precipitation: float | None = None
    precipitation_probability: float | None = None
    cloud_cover: float | None = None
    weather_code: int | None = None
    symbol: int | None = None
    pressure: float | None = None
    sunshine_hours: float | None = None
    uv_index: float | None = None
    night: WeatherPeriod | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)


@dataclass(slots=True)
class Weather:
    location_id: str
    observation: WeatherPeriod | None
    days: list[WeatherPeriod]
    hours: list[WeatherPeriod]
    intervals: list[WeatherPeriod]
    raw: dict[str, Any] = field(repr=False)


@dataclass(slots=True)
class RadarProduct:
    id: str
    name: str
    description: str
    north: float
    south: float
    east: float
    west: float
    country_codes: list[str]
    width: int
    height: int
    proj4: str = ""
    pixel_width_m: float = 0.0
    pixel_height_m: float = 0.0
    offset_x: float = 0.0
    offset_y: float = 0.0

    def covers(self, latitude: float, longitude: float) -> bool:
        return self.south <= latitude <= self.north and self.west <= longitude <= self.east

    @property
    def size(self) -> float:
        return (self.north - self.south) * (self.east - self.west)


@dataclass(slots=True)
class RadarFrame:
    product_id: str
    time: datetime
    modified_at: datetime
    is_forecast: bool
    image_url: str
    velocity_url: str | None


# ---------------------------------------------------------------------------
# Parsers
# ---------------------------------------------------------------------------


def parse_search(xml_text: str) -> list[Location]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as err:
        raise RainTodayParseError("Invalid search XML") from err
    results: list[Location] = []
    for tag, kind in (("city", "city"), ("poi", "poi")):
        for el in root.iter(tag):
            a = el.attrib
            results.append(
                Location(
                    kind=kind,
                    id=a.get("id", ""),
                    name=a.get("name", ""),
                    latitude=_num(a.get("latitude")) or 0.0,
                    longitude=_num(a.get("longitude")) or 0.0,
                    country_code=a.get("country", ""),
                    country_name=a.get("country-name", ""),
                    province_name=a.get("province-name") or None,
                    timezone=a.get("timezone") or None,
                    inhabitants=_int(a.get("inhabitants")),
                )
            )
    return results


def parse_area_lookup(data: Any) -> list[str]:
    """Return area ids, UWZ areas first."""
    areas = [a for a in _as_list(data) if isinstance(a, dict) and a.get("AREA_ID")]
    areas.sort(key=lambda a: a.get("AREA_TYPE") != "UWZ")
    return [str(a["AREA_ID"]) for a in areas]


def parse_rain_chart(raw: dict[str, Any]) -> RainChart:
    try:
        start = parse_date(raw["startdtg"])
        created = parse_date(raw.get("creationdtg") or raw["startdtg"])
    except (KeyError, ValueError, TypeError) as err:
        raise RainTodayParseError("Invalid rain chart dates") from err

    interval_ms = _num(raw.get("interval")) or 60_000
    interval = timedelta(milliseconds=interval_ms)
    avg, mins, maxs = (list(raw.get(k) or []) for k in ("avg", "min", "max"))
    length = max(len(avg), len(mins), len(maxs))

    def at(values: list[Any], i: int) -> float:
        return (_num(values[i]) or 0.0) if i < len(values) else 0.0

    points = [
        RainChartPoint(
            time=start + i * interval,
            offset_minutes=i * interval_ms / 60_000,
            avg=at(avg, i),
            min=at(mins, i),
            max=at(maxs, i),
        )
        for i in range(length)
    ]

    def minutes_to_time(value: Any) -> datetime | None:
        n = _num(value)
        return None if n is None or n < 0 else start + timedelta(minutes=n)

    intensity = _int(raw.get("intensity"))
    return RainChart(
        area_id=str(raw.get("uwzid", "")),
        start_time=start,
        created_at=created,
        interval=interval,
        domain_min=_num(raw.get("domainMin")) or 0.0,
        domain_max=_num(raw.get("domainMax")) or 100.0,
        points=points,
        rain_starts_at=minutes_to_time(raw.get("startMin")),
        rain_ends_at=minutes_to_time(raw.get("endMin")),
        intensity=None if intensity is None or intensity < 0 else intensity,
        wind_direction=_num(raw.get("winddir")) or 0.0,
        precipitation_angle=_num(raw.get("precAngle")) or 0.0,
        raw=raw,
    )


_FIELDS: tuple[tuple[str, str, type], ...] = (
    ("tt", "temperature", float),
    ("tx", "max_temperature", float),
    ("tn", "min_temperature", float),
    ("td", "dew_point", float),
    ("dd", "wind_bearing", float),
    ("ff", "wind_speed", float),
    ("ffg", "wind_gust", float),
    ("rrr", "precipitation", float),
    ("prrr", "precipitation_probability", float),
    ("n", "cloud_cover", float),
    ("ww", "weather_code", int),
    ("symbol", "symbol", int),
    ("ppp", "pressure", float),
    ("sun", "sunshine_hours", float),
    ("uvi", "uv_index", float),
)


def _period(entry: dict[str, Any], time: datetime, suffix: str = "") -> WeatherPeriod:
    period = WeatherPeriod(time=time)
    for raw_key, attr, cast in _FIELDS:
        n = _num(entry.get(raw_key + suffix))
        if n is not None:
            setattr(period, attr, cast(n))
    return period


def _forecast_period(entry: dict[str, Any]) -> WeatherPeriod:
    time = parse_date(entry["dtg"])
    period = _period(entry, time)
    period.interval_seconds = _int(entry.get("interval"))
    period.raw = entry
    if any(k.endswith("_n") for k in entry):
        period.night = _period(entry, time, "_n")
    return period


def parse_weather(raw: dict[str, Any], location_id: str) -> Weather:
    try:
        observations = [
            _period(o, parse_date(o["dtg"]))
            for o in _as_list(((raw.get("observation") or {}).get("obse") or {}).get("obs"))
            if isinstance(o, dict) and o.get("dtg")
        ]
        forecast = raw.get("forecast") or {}

        def section(name: str, item: str) -> list[WeatherPeriod]:
            entries = _as_list((forecast.get(name) or {}).get(item))
            return [_forecast_period(e) for e in entries if isinstance(e, dict) and e.get("dtg")]

        return Weather(
            location_id=location_id,
            observation=max(observations, key=lambda o: o.time) if observations else None,
            days=section("days", "day"),
            hours=section("hours", "hour"),
            intervals=section("intervals", "interval"),
            raw=raw,
        )
    except (KeyError, ValueError, TypeError) as err:
        raise RainTodayParseError("Invalid weather payload") from err


def parse_radar_products(xml_text: str) -> list[RadarProduct]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as err:
        raise RainTodayParseError("Invalid radar parameters XML") from err
    products: list[RadarProduct] = []
    for d in root.iter("MapParameterDescriptor"):
        rect = d.find("./MapArea/BoundingRect")
        proj = d.find("./Projection")
        r = rect.attrib if rect is not None else {}
        p = proj.attrib if proj is not None else {}
        lats = [_num(r.get("latitude1")) or 0.0, _num(r.get("latitude2")) or 0.0]
        lons = [_num(r.get("longitude1")) or 0.0, _num(r.get("longitude2")) or 0.0]
        products.append(
            RadarProduct(
                id=d.get("id", ""),
                name=d.get("name", ""),
                description=d.get("description", ""),
                north=max(lats),
                south=min(lats),
                east=max(lons),
                west=min(lons),
                country_codes=[c.get("code", "") for c in d.iter("Country")],
                width=_int(p.get("pixelCountWidth")) or 0,
                height=_int(p.get("pixelCountHeight")) or 0,
                proj4=(proj.text or "").strip() if proj is not None else "",
                pixel_width_m=_num(p.get("geoPixelWidthMeter")) or 0.0,
                pixel_height_m=_num(p.get("geoPixelHeightMeter")) or 0.0,
                offset_x=_num(p.get("pixelOffsetX")) or 0.0,
                offset_y=_num(p.get("pixelOffsetY")) or 0.0,
            )
        )
    return products


def parse_radar_frames(xml_text: str, base_url: str, fallback_product: str) -> list[RadarFrame]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as err:
        raise RainTodayParseError("Invalid radar frames XML") from err
    product_id = root.get("parameter") or fallback_product
    base = f"{base_url.rstrip('/')}/{product_id}/"
    frames: list[RadarFrame] = []
    for t in root.iter("Time"):
        image = t.get("imageFilename")
        if not image or not t.get("dtg"):
            continue
        velocity = t.get("velocityFilename") or None
        frames.append(
            RadarFrame(
                product_id=product_id,
                time=parse_date(t.get("dtg", "")),
                modified_at=parse_date(t.get("mtime") or t.get("dtg", "")),
                is_forecast=t.get("forecast") == "1",
                image_url=base + image,
                velocity_url=base + velocity if velocity else None,
            )
        )
    frames.sort(key=lambda f: f.time)
    return frames


def pick_radar_product(
    products: list[RadarProduct], latitude: float, longitude: float, country_code: str | None = None
) -> RadarProduct | None:
    """Best product covering the point: matching country first, then the smallest area."""
    covering = [p for p in products if p.covers(latitude, longitude)]
    covering.sort(key=lambda p: (not (country_code and country_code in p.country_codes), p.size))
    return covering[0] if covering else None


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


class RainTodayClient:
    """Async RainToday client."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        *,
        lang: str = "fr_FR",
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self._session = session
        self._lang = lang
        self._timeout = aiohttp.ClientTimeout(total=timeout)

    async def _get(self, url: str, params: dict[str, Any] | None = None) -> bytes:
        headers = {"Accept": "*/*", "User-Agent": USER_AGENT, "Accept-Language": self._lang.replace("_", "-")}
        try:
            async with self._session.get(url, params=params, headers=headers, timeout=self._timeout) as resp:
                if resp.status >= 400:
                    raise RainTodayConnectionError(f"HTTP {resp.status} for {resp.url}")
                return await resp.read()
        except (TimeoutError, aiohttp.ClientError) as err:
            raise RainTodayConnectionError(f"Error requesting {url}: {err}") from err

    async def _get_text(self, url: str, params: dict[str, Any] | None = None) -> str:
        return (await self._get(url, params)).decode("utf-8", errors="replace")

    async def _get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        text = await self._get_text(url, params)
        try:
            return json.loads(text)
        except ValueError as err:
            raise RainTodayParseError(f"Invalid JSON from {url}") from err

    async def search(self, query: str, limit: int = 20, lang: str | None = None) -> list[Location]:
        text = await self._get_text(
            f"{WEATHERPRO_URL}/SearchFeed.php",
            {"search": query, "limit": limit, "lang": lang or self._lang},
        )
        return parse_search(text)

    async def lookup_area_id(self, latitude: float, longitude: float) -> str | None:
        data = await self._get_json(
            f"{ALERTSPRO_URL}/AlertsProPollService.php",
            {"method": "lookupCoord", "lat": round(latitude, 6), "lon": round(longitude, 6)},
        )
        ids = parse_area_lookup(data)
        return ids[0] if ids else None

    async def get_rain_chart(self, area_id: str) -> RainChart:
        raw = await self._get_json(f"{WEATHERPRO_URL}/RainService.php", {"method": "getRainChart", "areaID": area_id})
        if not isinstance(raw, dict) or not isinstance(raw.get("avg"), list):
            raise RainTodayNotFoundError(f"No rain chart for area {area_id}")
        return parse_rain_chart(raw)

    async def get_weather(self, location_id: str, mode: str = "forecast") -> Weather:
        raw = await self._get_json(
            f"{WEATHERPRO_URL}/WeatherServiceFeed.php",
            {"format": "json", "lid": location_id, "mode": mode},
        )
        if not isinstance(raw, dict) or not (raw.get("observation") or raw.get("forecast")):
            raise RainTodayNotFoundError(f"No weather data for location {location_id}")
        return parse_weather(raw, str(location_id))

    async def get_radar_products(self) -> list[RadarProduct]:
        text = await self._get_text(
            f"{MAPSERVICE_URL}/MapService.php",
            {"method": "getParameters", "productid": MAP_PRODUCT_ID, "version": "2.0"},
        )
        return parse_radar_products(text)

    async def get_radar_frames(self, product_id: str) -> list[RadarFrame]:
        text = await self._get_text(f"{RADAR_CDN_URL}/{product_id}/images.xml")
        return parse_radar_frames(text, RADAR_CDN_URL, product_id)

    async def fetch_image(self, url: str) -> bytes:
        return await self._get(url)
