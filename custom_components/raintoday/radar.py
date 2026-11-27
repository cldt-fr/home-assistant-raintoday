"""Radar frames, images and caches shared by the camera and the HTTP views."""

from __future__ import annotations

import asyncio
import logging
import zlib
from datetime import datetime
from functools import partial

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .api import RadarFrame, RadarProduct, RainTodayClient, RainTodayError
from .const import RADAR_FRAMES_TTL
from .radar_map import RadarMapRenderer, RadarOverlay, supports

_LOGGER = logging.getLogger(__name__)


def frame_key(frame: RadarFrame) -> str:
    """Stable per image: a new forecast run for the same time gets a new key (no stale browser cache)."""
    return f"{frame.time.strftime('%Y%m%d%H%M')}-{zlib.crc32(frame.image_url.encode()):08x}"


class RadarService:
    """Fetch radar frames once and render them for every consumer."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: RainTodayClient,
        product: RadarProduct,
        latitude: float,
        longitude: float,
        zoom: int,
    ) -> None:
        self.hass = hass
        self.client = client
        self.product = product
        self.latitude = latitude
        self.longitude = longitude
        self.zoom = zoom
        self.supports_map = supports(product)
        self._frames: list[RadarFrame] = []
        self._frames_fetched: datetime | None = None
        self._lock = asyncio.Lock()
        self._raw: dict[str, bytes] = {}
        self._overlays: dict[str, bytes] = {}
        self._maps: dict[str, bytes] = {}
        self._map_renderer: RadarMapRenderer | None = None
        self._overlay_renderer: RadarOverlay | None = None
        self._map_lock = asyncio.Lock()
        self._overlay_lock = asyncio.Lock()

    # -- frames ---------------------------------------------------------------

    async def async_frames(self) -> list[RadarFrame]:
        async with self._lock:
            now = dt_util.utcnow()
            if self._frames_fetched is None or now - self._frames_fetched > RADAR_FRAMES_TTL:
                self._frames = await self.client.get_radar_frames(self.product.id)
                self._frames_fetched = now
                urls = {f.image_url for f in self._frames}
                for cache in (self._raw, self._overlays, self._maps):
                    for url in [u for u in cache if u not in urls]:
                        del cache[url]
            return self._frames

    async def async_latest_observation(self) -> RadarFrame | None:
        frames = await self.async_frames()
        observed = [f for f in frames if not f.is_forecast]
        return (observed or frames or [None])[-1]

    async def async_frame(self, key: str) -> RadarFrame | None:
        return next((f for f in await self.async_frames() if frame_key(f) == key), None)

    async def _async_raw(self, frame: RadarFrame) -> bytes:
        if (data := self._raw.get(frame.image_url)) is None:
            data = await self.client.fetch_image(frame.image_url)
            self._raw[frame.image_url] = data
        return data

    # -- static map (camera) --------------------------------------------------

    async def _async_map_renderer(self) -> RadarMapRenderer | None:
        if not self.supports_map:
            return None
        async with self._map_lock:
            if self._map_renderer is None:
                renderer = await self.hass.async_add_executor_job(
                    partial(RadarMapRenderer, self.product, self.latitude, self.longitude, zoom=self.zoom)
                )
                tiles = []
                for tile in renderer.tiles():
                    try:
                        tiles.append((tile, await self.client.fetch_image(renderer.tile_url(tile))))
                    except RainTodayError as err:
                        _LOGGER.debug("Basemap tile %s failed: %s", tile, err)
                        tiles.append((tile, None))
                await self.hass.async_add_executor_job(renderer.set_basemap, tiles)
                self._map_renderer = renderer
        return self._map_renderer

    async def async_map_image(self, frame: RadarFrame) -> bytes:
        """JPEG of the frame on the basemap (raw radar image when unsupported)."""
        raw = await self._async_raw(frame)
        renderer = await self._async_map_renderer()
        if renderer is None:
            return raw
        if (image := self._maps.get(frame.image_url)) is None:
            try:
                image = await self.hass.async_add_executor_job(renderer.render, raw)
            except (OSError, ValueError) as err:
                _LOGGER.warning("Could not render the radar map, using the raw image: %s", err)
                return raw
            self._maps[frame.image_url] = image
        return image

    # -- overlay (interactive map) --------------------------------------------

    async def async_overlay_renderer(self) -> RadarOverlay | None:
        if not self.supports_map:
            return None
        async with self._overlay_lock:
            if self._overlay_renderer is None:
                self._overlay_renderer = await self.hass.async_add_executor_job(RadarOverlay, self.product)
        return self._overlay_renderer

    async def async_overlay_image(self, frame: RadarFrame) -> bytes | None:
        renderer = await self.async_overlay_renderer()
        if renderer is None:
            return None
        if (image := self._overlays.get(frame.image_url)) is None:
            raw = await self._async_raw(frame)
            image = await self.hass.async_add_executor_job(renderer.render, raw)
            self._overlays[frame.image_url] = image
        return image
