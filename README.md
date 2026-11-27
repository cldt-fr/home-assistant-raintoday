# RainToday for Home Assistant

[![Validate](https://github.com/cldt-fr/home-assistant-raintoday/actions/workflows/validate.yml/badge.svg)](https://github.com/cldt-fr/home-assistant-raintoday/actions/workflows/validate.yml)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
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
| Radar | `camera` | Latest radar observation for the country (FR, DE, UK/IE, NL, CH). |
| Weather | `weather` | *Optional.* Current conditions plus daily and 3-hourly forecasts. |

The nowcast is refreshed every 5 minutes (radar cadence). Its values are re-evaluated every minute, so "minutes until rain" counts down between refreshes.
The weather forecast is refreshed every 30 minutes.

## Installation

### HACS (recommended)

1. In HACS, open the menu ⋮ → **Custom repositories**.
2. Add `https://github.com/cldt-fr/home-assistant-raintoday` with category **Integration**.
3. Install **RainToday** and restart Home Assistant.

### Manual

Copy `custom_components/raintoday` into your `config/custom_components/` folder and restart Home Assistant.

## Configuration

**Settings → Devices & services → Add integration → RainToday**

1. **Name** and **Location**: defaults to your home. The location must be covered by the radar network (mainly Western Europe).
2. **City for weather forecast** *(optional)*: type a city name to also create a `weather` entity, then pick the matching result.
   Leave it empty to only get the rain nowcast.

You can add the integration several times for different locations.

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
