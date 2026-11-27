"""Helpers deriving "now"-relative values from a rain chart."""

from __future__ import annotations

from datetime import datetime

from .api import RainChart, RainChartPoint


def current_point(chart: RainChart, now: datetime) -> RainChartPoint | None:
    return chart.point_at(now)


def current_intensity(chart: RainChart, now: datetime) -> float | None:
    point = chart.point_at(now)
    return None if point is None else point.avg


def max_intensity(chart: RainChart, now: datetime) -> float | None:
    upcoming = chart.upcoming(now)
    return max((p.avg for p in upcoming), default=None)


def is_raining(chart: RainChart, now: datetime) -> bool | None:
    point = chart.point_at(now)
    return None if point is None else point.avg > 0


def rain_expected(chart: RainChart, now: datetime) -> bool:
    return any(p.avg > 0 for p in chart.upcoming(now))


def next_rain_start(chart: RainChart, now: datetime) -> datetime | None:
    """Start of the next (or current) rain episode within the chart."""
    for point in chart.upcoming(now):
        if point.avg > 0:
            return point.time
    return None


def next_rain_end(chart: RainChart, now: datetime) -> datetime | None:
    """End of the next (or current) rain episode, None if it lasts beyond the chart."""
    raining = False
    for point in chart.upcoming(now):
        if point.avg > 0:
            raining = True
        elif raining:
            return point.time
    return None


def minutes_until_rain(chart: RainChart, now: datetime) -> int | None:
    start = next_rain_start(chart, now)
    if start is None:
        return None
    return max(0, round((start - now).total_seconds() / 60))


def forecast_attribute(chart: RainChart, now: datetime) -> list[dict[str, object]]:
    return [{"datetime": p.time.isoformat(), "avg": p.avg, "min": p.min, "max": p.max} for p in chart.upcoming(now)]
