"""Radar camera for RainToday: latest radar frame rendered on a map around the location."""

from __future__ import annotations

import logging
from datetime import datetime
from functools import partial
from typing import Any

from homeassistant.components.camera import Camera
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .api import RadarFrame, RadarProduct, RainTodayClient, RainTodayError
from .const import ATTRIBUTION, CONF_RADAR_ZOOM, DEFAULT_RADAR_ZOOM, RADAR_FRAMES_TTL
from .coordinator import RainTodayConfigEntry
from .entity import device_info
from .radar_map import RadarMapRenderer, supports

_LOGGER = logging.getLogger(__name__)
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: RainTodayConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    data = entry.runtime_data
    if data.radar_product is not None:
        async_add_entities([RadarCamera(entry, data.client, data.radar_product)])


class RadarCamera(Camera):
    """Latest radar observation, on a map centered on the configured location."""

    _attr_has_entity_name = True
    _attr_translation_key = "radar"
    _attr_attribution = ATTRIBUTION
    _attr_frame_interval = 60

    def __init__(self, entry: RainTodayConfigEntry, client: RainTodayClient, product: RadarProduct) -> None:
        super().__init__()
        self.content_type = "image/jpeg"
        self._client = client
        self._product = product
        self._latitude = float(entry.data[CONF_LATITUDE])
        self._longitude = float(entry.data[CONF_LONGITUDE])
        self._zoom = int(entry.options.get(CONF_RADAR_ZOOM, DEFAULT_RADAR_ZOOM))
        self._attr_unique_id = f"{entry.entry_id}_radar"
        self._attr_device_info = device_info(entry)
        self._frames: list[RadarFrame] = []
        self._frames_fetched: datetime | None = None
        self._frame: RadarFrame | None = None
        self._image: bytes | None = None
        self._renderer: RadarMapRenderer | None = None
        self._map_ready = False

    async def _latest_frame(self) -> RadarFrame | None:
        now = dt_util.utcnow()
        if self._frames_fetched is None or now - self._frames_fetched > RADAR_FRAMES_TTL:
            self._frames = await self._client.get_radar_frames(self._product.id)
            self._frames_fetched = now
        observed = [f for f in self._frames if not f.is_forecast]
        return (observed or self._frames or [None])[-1]

    async def _ensure_map(self) -> RadarMapRenderer | None:
        """Build the renderer and download the basemap once."""
        if self._map_ready:
            return self._renderer
        self._map_ready = True
        if not supports(self._product):
            _LOGGER.debug("Map rendering not available for %s, using the raw radar image", self._product.id)
            return None
        renderer = await self.hass.async_add_executor_job(
            partial(RadarMapRenderer, self._product, self._latitude, self._longitude, zoom=self._zoom)
        )
        tiles = []
        for tile in renderer.tiles():
            try:
                tiles.append((tile, await self._client.fetch_image(renderer.tile_url(tile))))
            except RainTodayError as err:
                _LOGGER.debug("Basemap tile %s failed: %s", tile, err)
                tiles.append((tile, None))
        await self.hass.async_add_executor_job(renderer.set_basemap, tiles)
        self._renderer = renderer
        return renderer

    async def async_camera_image(self, width: int | None = None, height: int | None = None) -> bytes | None:
        try:
            frame = await self._latest_frame()
            if frame is None:
                return self._image
            if self._frame is None or frame.image_url != self._frame.image_url or self._image is None:
                raw = await self._client.fetch_image(frame.image_url)
                renderer = await self._ensure_map()
                self._image = raw
                if renderer is not None:
                    try:
                        self._image = await self.hass.async_add_executor_job(renderer.render, raw)
                    except (OSError, ValueError) as err:
                        _LOGGER.warning("Could not render the radar map, using the raw image: %s", err)
                self._frame = frame
                self.async_write_ha_state()
        except RainTodayError as err:
            _LOGGER.debug("Radar image update failed: %s", err)
        return self._image

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs: dict[str, Any] = {
            "product": self._product.id,
            "description": self._product.description,
            "map": self._renderer is not None,
            "zoom": self._zoom,
        }
        if self._frame is not None:
            attrs["radar_time"] = self._frame.time.isoformat()
            attrs["image_url"] = self._frame.image_url
        return attrs
