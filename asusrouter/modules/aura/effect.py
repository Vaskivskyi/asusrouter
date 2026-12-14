"""Aura effect color helpers for AsusRouter."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.aura.enums import ARAuraField
from asusrouter.tools.color import COLOR_SCALE_ASUS_DAY, Color

# Default color pattern, repeated across zones when no colors are stored
_DEFAULT_PATTERN = (
    Color.from_asus(20, 0, 128, scale=COLOR_SCALE_ASUS_DAY),
    Color.from_asus(110, 0, 100, scale=COLOR_SCALE_ASUS_DAY),
    Color.from_asus(128, 0, 80, scale=COLOR_SCALE_ASUS_DAY),
    Color.from_asus(110, 0, 100, scale=COLOR_SCALE_ASUS_DAY),
)


def default_colors(zones: int) -> list[Color]:
    """Return the default color for each zone."""

    length = len(_DEFAULT_PATTERN)
    return [_DEFAULT_PATTERN[index % length] for index in range(max(zones, 0))]


def fit_zones(colors: list[Color], zones: int) -> list[Color]:
    """Fit the color list to the zone count, padding from defaults."""

    if zones <= 0:
        return list(colors)

    fitted = list(colors[:zones])
    if len(fitted) < zones:
        fitted.extend(default_colors(zones)[len(fitted) :])

    return fitted


def _targets(count: int, zone: int | None) -> range:
    """Zones to change: all without a zone, none when out of range."""

    if zone is None:
        return range(count)
    return range(zone, zone + 1) if 0 <= zone < count else range(0)


def apply_color(
    colors: list[Color],
    color: Color | list[Color] | None,
    zone: int | None = None,
) -> list[Color]:
    """Apply new color(s) to the zones, preserving each zone's brightness."""

    if color is None:
        return colors

    result = list(colors)

    if isinstance(color, Color):
        # A single color goes to one zone or, without a zone, to all of them
        for index in _targets(len(result), zone):
            result[index] = color.with_brightness(result[index].brightness)
        return result

    # A list of colors is applied cyclically across the zones
    if color:
        for index in range(len(result)):
            source = color[index % len(color)]
            result[index] = source.with_brightness(result[index].brightness)

    return result


def apply_brightness(
    colors: list[Color],
    brightness: int | None,
    zone: int | None = None,
) -> list[Color]:
    """Apply a brightness to one zone or to all of them."""

    if brightness is None:
        return colors

    result = list(colors)
    for index in _targets(len(result), zone):
        result[index] = result[index].with_brightness(brightness)
    return result


def summarize(
    active: list[Color] | None, zones: int
) -> dict[ARAuraField, Any]:
    """Summarize the colors the active scheme shows in each zone."""

    summary: dict[ARAuraField, Any] = {
        ARAuraField.ZONE_COLORS: [
            active[zone] if active and zone < len(active) else None
            for zone in range(zones)
        ]
    }
    if active:
        color = Color.blend(active)
        summary[ARAuraField.COLOR] = color
        summary[ARAuraField.BRIGHTNESS] = color.brightness

    return summary


__all__ = [
    "apply_brightness",
    "apply_color",
    "default_colors",
    "fit_zones",
    "summarize",
]
