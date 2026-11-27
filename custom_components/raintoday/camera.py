"""Radar camera for RainToday: latest radar frame rendered on a map around the location."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.camera import Camera
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import RadarFrame, RainTodayError
from .const import ATTRIBUTION
from .coordinator import RainTodayConfigEntry
from .entity import device_info
from .radar import RadarService

_LOGGER = logging.getLogger(__name__)
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: RainTodayConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    if (service := entry.runtime_data.radar) is not None:
        async_add_entities([RadarCamera(entry, service)])


class RadarCamera(Camera):
    """Latest radar observation, on a map centered on the configured location."""

    _attr_has_entity_name = True
    _attr_translation_key = "radar"
    _attr_attribution = ATTRIBUTION
    _attr_frame_interval = 60

    def __init__(self, entry: RainTodayConfigEntry, service: RadarService) -> None:
        super().__init__()
        self.content_type = "image/jpeg"
        self._entry_id = entry.entry_id
        self._service = service
        self._attr_unique_id = f"{entry.entry_id}_radar"
        self._attr_device_info = device_info(entry)
        self._frame: RadarFrame | None = None
        self._image: bytes | None = None

    async def async_camera_image(self, width: int | None = None, height: int | None = None) -> bytes | None:
        try:
            frame = await self._service.async_latest_observation()
            if frame is not None and (self._frame is None or frame.image_url != self._frame.image_url):
                self._image = await self._service.async_map_image(frame)
                self._frame = frame
                self.async_write_ha_state()
        except RainTodayError as err:
            _LOGGER.debug("Radar image update failed: %s", err)
        return self._image

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        product = self._service.product
        attrs: dict[str, Any] = {
            "product": product.id,
            "description": product.description,
            "map": self._service.supports_map,
            "zoom": self._service.zoom,
            "latitude": self._service.latitude,
            "longitude": self._service.longitude,
        }
        if self._service.supports_map:
            attrs["frames_api"] = f"raintoday/{self._entry_id}/frames"
        if self._frame is not None:
            attrs["radar_time"] = self._frame.time.isoformat()
            attrs["image_url"] = self._frame.image_url
        return attrs
