"""HTTP endpoints used by the dashboard card's interactive radar map."""

from __future__ import annotations

from http import HTTPStatus

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .api import RainTodayError
from .const import DOMAIN
from .radar import RadarService, frame_key


def _service(hass: HomeAssistant, entry_id: str) -> RadarService | None:
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
        return None
    return entry.runtime_data.radar


class RadarFramesView(HomeAssistantView):
    """List radar frames (observation + forecast) with their overlay URLs."""

    url = "/api/raintoday/{entry_id}/frames"
    name = "api:raintoday:frames"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request, entry_id: str) -> web.Response:
        service = _service(self.hass, entry_id)
        if service is None:
            return self.json_message("Unknown RainToday entry", HTTPStatus.NOT_FOUND)
        overlay = await service.async_overlay_renderer()
        if overlay is None:
            return self.json_message("Interactive map not available for this radar", HTTPStatus.NOT_FOUND)
        try:
            frames = await service.async_frames()
        except RainTodayError as err:
            return self.json_message(str(err), HTTPStatus.BAD_GATEWAY)
        return self.json(
            {
                "product": service.product.id,
                "center": [service.latitude, service.longitude],
                "zoom": service.zoom,
                "bounds": overlay.bounds,
                "frames": [
                    {
                        "time": f.time.isoformat(),
                        "forecast": f.is_forecast,
                        "path": f"/api/raintoday/{entry_id}/overlay/{frame_key(f)}.png",
                    }
                    for f in frames
                ],
            }
        )


class RadarOverlayView(HomeAssistantView):
    """Transparent radar overlay (PNG) for one frame."""

    url = "/api/raintoday/{entry_id}/overlay/{key}.png"
    name = "api:raintoday:overlay"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request, entry_id: str, key: str) -> web.Response:
        service = _service(self.hass, entry_id)
        if service is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        try:
            frame = await service.async_frame(key)
            if frame is None:
                return web.Response(status=HTTPStatus.NOT_FOUND)
            image = await service.async_overlay_image(frame)
        except RainTodayError:
            return web.Response(status=HTTPStatus.BAD_GATEWAY)
        if image is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        return web.Response(body=image, content_type="image/png", headers={"Cache-Control": "private, max-age=3600"})
