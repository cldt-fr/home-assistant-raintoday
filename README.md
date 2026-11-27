# RainToday for Home Assistant

[![Validate](https://github.com/cldt-fr/home-assistant-raintoday/actions/workflows/validate.yml/badge.svg)](https://github.com/cldt-fr/home-assistant-raintoday/actions/workflows/validate.yml)
[![Marketplace](https://img.shields.io/badge/Home%20Assistant-Marketplace-41BDF5.svg)](#installation)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](./LICENSE)

**Unofficial** Home Assistant integration for the data behind the **RainToday** app (MeteoGroup / WeatherPro):
a minute-by-minute rain nowcast for the next hour, the live radar image, and optionally the current weather and forecast.

No account or API key required.

## Features

| Entity | Type | Description |
| --- | --- | --- |
| Precipitation intensity | `sensor` | Current intensity (0–100 scale). The `forecast` attribute holds the minute-by-minute values for the next hour (`datetime`, `avg`, `min`, `max`). |
| Max precipitation intensity next hour | `sensor` | Highest expected intensity over the remaining nowcast. |
| Minutes until rain | `sensor` | Minutes before the next rain (`0` while it rains, `unknown` if none is expected). |
| Rain start / Rain end | `sensor` (timestamp) | Start and end of the next (or current) rain episode. |
| Raining | `binary_sensor` | `on` while it rains at the location. |
| Rain expected next hour | `binary_sensor` | `on` if rain is expected within the nowcast. |
| Radar | `camera` | Latest radar observation rendered on a map centered on your location, with a marker (FR, DE, NL). UK/IE and CH radars are shown as the raw radar image. |
| Weather | `weather` | *Optional.* Current conditions plus daily and 3-hourly forecasts. |
| RainToday card | dashboard | Bundled card: nowcast chart, radar and forecast. See [Dashboard card](#dashboard-card). |

The nowcast is refreshed every 5 minutes (radar cadence). Its values are re-evaluated every minute, so "minutes until rain" counts down between refreshes.
The weather forecast is refreshed every 30 minutes.

## Installation

### Marketplace (Home Assistant 2026.11+)

1. Go to **Settings → Marketplace**.
2. Open the menu ⋮ → **Custom repositories**, add `https://github.com/cldt-fr/home-assistant-raintoday` with type **Integration**.
   (Adding a custom repository requires connecting a GitHub account once.)
3. Search for **RainToday**, select **Install**.
4. Go to **Settings → Devices & services → Add integration → RainToday**. No restart is needed for a first install.

### HACS (Home Assistant before 2026.11)

HACS → ⋮ → **Custom repositories** → add the repository URL with category **Integration**, install **RainToday**, then restart Home Assistant.

### Manual

Copy `custom_components/raintoday` into your `config/custom_components/` folder and restart Home Assistant.

## Configuration

**Settings → Devices & services → Add integration → RainToday**

1. **Name** and **Location**: defaults to your home. The location must be covered by the radar network (mainly Western Europe).
2. **City for weather forecast** *(optional)*: type a city name to also create a `weather` entity, then pick the matching result.
   Leave it empty to only get the rain nowcast.

You can add the integration several times for different locations.

**Options** (integration → *Configure*): radar map zoom, from 5 (whole country) to 11 (neighbourhood). Default: 9, about 150 km around the location.

## Dashboard card

The integration ships its own card and registers it automatically: there is no resource to add.
Edit a dashboard → **Add card** → search for **RainToday**, then pick your precipitation intensity sensor.

![RainToday card](docs/card.png)

- Plain-language headline: *Rain in 12 min*, *Raining now · moderate, until 09:40*, *No rain in the next hour*
- Minute-by-minute chart for the next hour, colored by intensity. Hover or drag on it to read any minute.
- Interactive radar map: zoom and pan over an OpenStreetMap basemap, with a smooth, cross-faded timeline (last hour observed + next hour forecast) and a play button. Hovering the nowcast chart moves the radar to that time.
- Current weather with a 5-day forecast
- The radar camera and weather entity from the same location are detected automatically
- Follows your theme (light / dark), English and French, visual editor included
- Uses [Leaflet](https://leafletjs.com) (bundled, BSD-2-Clause); map tiles are loaded by your browser from OpenStreetMap

```yaml
type: custom:raintoday-card
entity: sensor.home_precipitation_intensity
# all optional
name: Home
show_radar: true        # radar section (camera auto-detected)
radar_open: false       # expand the radar by default
camera: camera.home_radar
weather: weather.home   # auto-detected when the weather entity exists
forecast_days: 5        # 0 hides the weather row
```

## Examples

### Notify before rain

```yaml
automation:
  - alias: "Rain in 15 minutes"
    triggers:
      - trigger: numeric_state
        entity_id: sensor.home_minutes_until_rain
        below: 15
    conditions:
      - condition: state
        entity_id: binary_sensor.home_raining
        state: "off"
    actions:
      - action: notify.mobile_app_phone
        data:
          message: "Rain expected in {{ states('sensor.home_minutes_until_rain') }} min ☔"
```

### Nowcast chart ([ApexCharts card](https://github.com/RomRider/apexcharts-card))

```yaml
type: custom:apexcharts-card
header:
  show: true
  title: Rain next hour
graph_span: 1h
span:
  start: minute
series:
  - entity: sensor.home_precipitation_intensity
    type: area
    data_generator: |
      return entity.attributes.forecast.map(p => [new Date(p.datetime).getTime(), p.avg]);
```

## Notes

- The intensity is MeteoGroup's 0–100 scale, not mm/h.
- The radar map uses [OpenStreetMap](https://www.openstreetmap.org/copyright) tiles (© OpenStreetMap contributors). The ~10 tiles around your location are downloaded once at startup and kept in memory.
- The weather feed does not document its wind speed unit; it is exposed as km/h, which matches observed values.
- The weather condition is derived from the feed's weather code and cloud cover, so it is a best-effort mapping.

## Related

- [`raintoday-api`](https://github.com/cldt-fr/typescript-raintoday-api): the TypeScript client for the same APIs. This integration ships a Python port of it (`custom_components/raintoday/api.py`).

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt ruff
ruff check custom_components tests
pytest
```

## Disclaimer

This project is not affiliated with, endorsed by or supported by MeteoGroup, DTN or the RainToday app.
The APIs are not publicly documented and may change or disappear without notice.
Respect the service's terms of use.

## License

[MIT](./LICENSE)
