"""Render the radar image on top of a basemap, centered on a location.

The MeteoGroup radar images are grayscale JPEGs in a polar stereographic grid.
Each output pixel (Web Mercator) is mapped to a radar pixel once; rendering a
new frame is then a single numpy lookup.
"""

from __future__ import annotations

import io
import itertools
import math
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .api import RadarProduct

TILE_SIZE = 256
TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
ATTRIBUTION = "© OpenStreetMap contributors"

# Gray level -> color, shared with the dashboard card.
RADAR_STOPS: tuple[tuple[int, tuple[int, int, int]], ...] = (
    (28, (125, 196, 250)),
    (90, (59, 130, 246)),
    (150, (124, 58, 237)),
    (210, (219, 39, 119)),
    (255, (250, 204, 21)),
)
THRESHOLD = 28


def _palette() -> np.ndarray:
    """RGBA lookup table for gray levels 0..255."""
    lut = np.zeros((256, 4), dtype=np.uint8)
    for v in range(THRESHOLD, 256):
        for (v0, c0), (v1, c1) in itertools.pairwise(RADAR_STOPS):
            if v <= v1:
                f = (v - v0) / (v1 - v0)
                lut[v, :3] = [round(a + (b - a) * f) for a, b in zip(c0, c1, strict=True)]
                break
        lut[v, 3] = min(205, 105 + v // 2)
    return lut


LUT = _palette()


# ---------------------------------------------------------------------------
# Projections
# ---------------------------------------------------------------------------


def parse_proj4(definition: str) -> dict[str, str]:
    params: dict[str, str] = {}
    for token in definition.split():
        if token.startswith("+"):
            key, _, value = token[1:].partition("=")
            params[key] = value
    return params


class UnsupportedProjection(ValueError):
    """Projection not implemented (only polar stereographic is)."""


@dataclass(slots=True)
class PolarStereographic:
    """Polar stereographic projection (north pole), ellipsoidal or spherical."""

    a: float
    e: float
    lat_ts: float
    lon_0: float
    x_0: float
    y_0: float

    @classmethod
    def from_proj4(cls, definition: str) -> PolarStereographic:
        p = parse_proj4(definition)
        if p.get("proj") != "stere" or float(p.get("lat_0", "0")) != 90:
            raise UnsupportedProjection(definition)
        if "a" in p:
            a = float(p["a"])
            b = float(p.get("b", p["a"]))
        else:  # WGS84 (the only datum used by the feed)
            a, b = 6378137.0, 6356752.314245179
        e = math.sqrt(max(0.0, 1 - (b * b) / (a * a)))
        return cls(
            a=a,
            e=e,
            lat_ts=math.radians(float(p.get("lat_ts", "90"))),
            lon_0=math.radians(float(p.get("lon_0", "0"))),
            x_0=float(p.get("x_0", "0")),
            y_0=float(p.get("y_0", "0")),
        )

    def _t(self, phi: np.ndarray | float) -> np.ndarray | float:
        es = self.e * np.sin(phi)
        return np.tan(np.pi / 4 - phi / 2) / ((1 - es) / (1 + es)) ** (self.e / 2)

    def forward(self, lat: np.ndarray, lon: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        phi = np.radians(lat)
        lam = np.radians(lon) - self.lon_0
        t = self._t(phi)
        e = self.e
        if abs(self.lat_ts - np.pi / 2) < 1e-10:
            rho = 2 * self.a * t / math.sqrt((1 + e) ** (1 + e) * (1 - e) ** (1 - e))
        else:
            m_c = math.cos(self.lat_ts) / math.sqrt(1 - (e * math.sin(self.lat_ts)) ** 2)
            rho = self.a * m_c * t / self._t(self.lat_ts)
        return self.x_0 + rho * np.sin(lam), self.y_0 - rho * np.cos(lam)


def supports(product: RadarProduct) -> bool:
    try:
        PolarStereographic.from_proj4(product.proj4)
    except (UnsupportedProjection, ValueError):
        return False
    return product.pixel_width_m > 0 and product.pixel_height_m > 0


# ---------------------------------------------------------------------------
# Web Mercator helpers
# ---------------------------------------------------------------------------


def lonlat_to_world(lat: float, lon: float, zoom: int) -> tuple[float, float]:
    scale = TILE_SIZE * 2**zoom
    x = (lon + 180) / 360 * scale
    s = math.sin(math.radians(lat))
    y = (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * scale
    return x, y


def world_to_lonlat(x: np.ndarray, y: np.ndarray, zoom: int) -> tuple[np.ndarray, np.ndarray]:
    scale = TILE_SIZE * 2**zoom
    lon = x / scale * 360 - 180
    lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * y / scale))))
    return lat, lon


# ---------------------------------------------------------------------------
# Renderer
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class TileRequest:
    z: int
    x: int
    y: int
    left: int
    top: int


class RadarMapRenderer:
    """Compose radar frames on a basemap around a location."""

    def __init__(
        self,
        product: RadarProduct,
        latitude: float,
        longitude: float,
        *,
        zoom: int = 9,
        width: int = 800,
        height: int = 600,
    ) -> None:
        self.product = product
        self.latitude = latitude
        self.longitude = longitude
        self.zoom = zoom
        self.width = width
        self.height = height
        cx, cy = lonlat_to_world(latitude, longitude, zoom)
        self.origin_x = cx - width / 2
        self.origin_y = cy - height / 2
        self._base: Image.Image | None = None
        self._grid = self._sampling_grid()

    # -- geometry -------------------------------------------------------------

    def _sampling_grid(self) -> tuple[np.ndarray, ...]:
        """Bilinear sampling grid: 4 radar indices + weights per output pixel."""
        proj = PolarStereographic.from_proj4(self.product.proj4)
        xs = self.origin_x + np.arange(self.width) + 0.5
        ys = self.origin_y + np.arange(self.height) + 0.5
        wx, wy = np.meshgrid(xs, ys)
        lat, lon = world_to_lonlat(wx, wy, self.zoom)
        px, py = proj.forward(lat, lon)
        w, h = self.product.width, self.product.height
        colf = (px - self.product.offset_x) / self.product.pixel_width_m - 0.5
        rowf = (self.product.offset_y - py) / self.product.pixel_height_m - 0.5
        valid = (colf >= -0.5) & (colf < w - 0.5) & (rowf >= -0.5) & (rowf < h - 0.5)
        c0 = np.floor(colf)
        r0 = np.floor(rowf)
        fx = (colf - c0).astype(np.float32)
        fy = (rowf - r0).astype(np.float32)
        c0 = np.clip(c0, 0, w - 1).astype(np.int64)
        r0 = np.clip(r0, 0, h - 1).astype(np.int64)
        c1 = np.clip(c0 + 1, 0, w - 1)
        r1 = np.clip(r0 + 1, 0, h - 1)
        return (r0 * w + c0, r0 * w + c1, r1 * w + c0, r1 * w + c1, fx, fy, valid)

    def tiles(self) -> list[TileRequest]:
        """Basemap tiles needed to cover the output image."""
        n = 2**self.zoom
        x0 = math.floor(self.origin_x / TILE_SIZE)
        y0 = math.floor(self.origin_y / TILE_SIZE)
        x1 = math.floor((self.origin_x + self.width - 1) / TILE_SIZE)
        y1 = math.floor((self.origin_y + self.height - 1) / TILE_SIZE)
        return [
            TileRequest(
                z=self.zoom,
                x=tx % n,
                y=ty,
                left=round(tx * TILE_SIZE - self.origin_x),
                top=round(ty * TILE_SIZE - self.origin_y),
            )
            for ty in range(y0, y1 + 1)
            for tx in range(x0, x1 + 1)
            if 0 <= ty < n
        ]

    def tile_url(self, tile: TileRequest) -> str:
        return TILE_URL.format(z=tile.z, x=tile.x, y=tile.y)

    # -- drawing --------------------------------------------------------------

    def set_basemap(self, tiles: list[tuple[TileRequest, bytes | None]]) -> None:
        base = Image.new("RGB", (self.width, self.height), (236, 238, 241))
        for tile, data in tiles:
            if not data:
                continue
            try:
                img = Image.open(io.BytesIO(data)).convert("RGB")
            except OSError:
                continue
            base.paste(img, (tile.left, tile.top))
        # Muted, light basemap so the radar stands out.
        gray = base.convert("L").convert("RGB")
        self._base = Image.blend(gray, Image.new("RGB", base.size, (246, 247, 249)), 0.35)

    def render(self, radar_jpeg: bytes) -> bytes:
        radar = np.asarray(Image.open(io.BytesIO(radar_jpeg)).convert("L"))
        if radar.shape != (self.product.height, self.product.width):
            radar = np.asarray(
                Image.fromarray(radar).resize((self.product.width, self.product.height), Image.Resampling.NEAREST)
            )
        i00, i01, i10, i11, fx, fy, valid = self._grid
        flat = radar.reshape(-1).astype(np.float32)
        top = flat[i00] * (1 - fx) + flat[i01] * fx
        bottom = flat[i10] * (1 - fx) + flat[i11] * fx
        values = np.where(valid, top * (1 - fy) + bottom * fy, 0)
        values = np.clip(np.rint(values), 0, 255).astype(np.uint8)
        overlay = Image.fromarray(LUT[values], "RGBA")

        base = self._base or Image.new("RGB", (self.width, self.height), (236, 238, 241))
        out = base.convert("RGBA")
        out.alpha_composite(overlay)
        self._draw_marker(out)
        self._draw_attribution(out)

        buffer = io.BytesIO()
        out.convert("RGB").save(buffer, format="JPEG", quality=88, optimize=True)
        return buffer.getvalue()

    def _draw_marker(self, image: Image.Image) -> None:
        draw = ImageDraw.Draw(image)
        cx, cy = self.width / 2, self.height / 2
        draw.ellipse((cx - 11, cy - 11, cx + 11, cy + 11), fill=(17, 24, 39, 60))
        draw.ellipse((cx - 7, cy - 7, cx + 7, cy + 7), fill=(255, 255, 255, 255))
        draw.ellipse((cx - 4.5, cy - 4.5, cx + 4.5, cy + 4.5), fill=(37, 99, 235, 255))

    def _draw_attribution(self, image: Image.Image) -> None:
        draw = ImageDraw.Draw(image)
        try:
            font = ImageFont.load_default(size=11)
        except TypeError:  # Pillow < 10.1
            font = ImageFont.load_default()
        left, top, right, bottom = draw.textbbox((0, 0), ATTRIBUTION, font=font)
        w, h = right - left, bottom - top
        x, y = self.width - w - 8, self.height - h - 8
        overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
        ImageDraw.Draw(overlay).rounded_rectangle((x - 5, y - 3, x + w + 5, y + h + 5), 4, fill=(255, 255, 255, 190))
        image.alpha_composite(overlay)
        draw.text((x - left, y - top), ATTRIBUTION, fill=(75, 85, 99, 255), font=font)


class RadarOverlay:
    """Radar-only transparent image in Web Mercator, covering the whole product.

    Used as an image overlay on an interactive map. Rendered at a zoom level close
    to the radar's native resolution; the browser smooths it when zooming in.
    """

    def __init__(self, product: RadarProduct, *, zoom: int = 7, upsample: int = 2) -> None:
        self.product = product
        self.zoom = zoom
        # The radar grid is upsampled (bilinear) before sampling, for smooth echo edges.
        self.upsample = upsample
        self._grid_w = product.width * upsample
        self._grid_h = product.height * upsample
        proj = PolarStereographic.from_proj4(product.proj4)
        x0, y0 = lonlat_to_world(product.north, product.west, zoom)
        x1, y1 = lonlat_to_world(product.south, product.east, zoom)
        self.origin_x, self.origin_y = math.floor(x0), math.floor(y0)
        self.width = math.ceil(x1) - self.origin_x
        self.height = math.ceil(y1) - self.origin_y

        xs = self.origin_x + np.arange(self.width) + 0.5
        ys = self.origin_y + np.arange(self.height) + 0.5
        wx, wy = np.meshgrid(xs, ys)
        lat, lon = world_to_lonlat(wx, wy, zoom)
        px, py = proj.forward(lat, lon)
        col = np.floor((px - product.offset_x) / product.pixel_width_m * upsample).astype(np.int64)
        row = np.floor((product.offset_y - py) / product.pixel_height_m * upsample).astype(np.int64)
        valid = (col >= 0) & (col < self._grid_w) & (row >= 0) & (row < self._grid_h)
        self._index = np.where(valid, row * self._grid_w + col, 0).astype(np.int32)
        self._valid = valid

        north, west = world_to_lonlat(np.array(self.origin_x, float), np.array(self.origin_y, float), zoom)
        south, east = world_to_lonlat(
            np.array(self.origin_x + self.width, float), np.array(self.origin_y + self.height, float), zoom
        )
        # Leaflet order: [[south, west], [north, east]]
        self.bounds = [[float(south), float(west)], [float(north), float(east)]]

    def render(self, radar_jpeg: bytes) -> bytes:
        image = Image.open(io.BytesIO(radar_jpeg)).convert("L")
        radar = np.asarray(image.resize((self._grid_w, self._grid_h), Image.Resampling.BILINEAR))
        values = np.where(self._valid, radar.reshape(-1)[self._index], 0).astype(np.uint8)
        values[values < THRESHOLD] = 0
        image = Image.fromarray(values, "P")
        image.putpalette(LUT[:, :3].reshape(-1).tolist())
        image.info["transparency"] = bytes(LUT[:, 3].tolist())
        buffer = io.BytesIO()
        image.save(buffer, format="PNG", optimize=False, compress_level=6, transparency=bytes(LUT[:, 3].tolist()))
        return buffer.getvalue()
