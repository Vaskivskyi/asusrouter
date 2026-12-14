"""Aura backend of the `ledg_*` nvram."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from asusrouter.modules.aura.effect import (
    apply_brightness,
    apply_color,
    default_colors,
    fit_zones,
    summarize,
)
from asusrouter.modules.aura.enums import (
    AURA_COLOR_SCHEMES,
    AURA_READ_ONLY_SCHEMES,
    ARAuraField,
    ARAuraScheme,
)
from asusrouter.modules.aura.support import night_mode_supported, zone_count
from asusrouter.modules.common.status import STATUS_CODE_OK, read_status_code
from asusrouter.modules.endpoint import AREndpoint, get_endpoint_request_type
from asusrouter.modules.nvram import (
    ARNvramIndexSource,
    ARNvramIndexType,
    ARNvramItem,
    ARNvramType,
    nvram_arguments,
)
from asusrouter.tools.color import (
    COLOR_SCALE_ASUS_DAY,
    Color,
    dump_colors,
    parse_colors,
)
from asusrouter.tools.converters.raw import raw_to_bool, raw_to_int
from asusrouter.tools.writers import dict_to_request

if TYPE_CHECKING:
    from asusrouter.modules.aura.action import ARAuraAction
    from asusrouter.modules.device.identity import ARDeviceIdentity
    from asusrouter.tools.types import ARCallbackType

# Scheme codes that carry stored colors in nvram
_SCHEME_CODES = tuple(
    int(scheme)
    for scheme in ARAuraScheme
    if ARAuraScheme.OFF <= scheme <= ARAuraScheme.BLINKING
)

# Per-scheme day color sources (`ledg_rgb<code>`)
_COLOR_SOURCES: tuple[ARNvramIndexSource, ...] = tuple(
    ARNvramIndexSource(ARNvramIndexType.AURA_RGB, code)
    for code in _SCHEME_CODES
)

# Full NVRAM request for the Aura state, built once
REQUEST: tuple[ARNvramItem, ...] = (
    ARNvramType.AURA,
    ARNvramType.AURA_SCHEME,
    ARNvramType.AURA_SCHEME_PREV,
    ARNvramType.AURA_COUNT,
    ARNvramType.AURA_NIGHT_MODE,
    *_COLOR_SOURCES,
)

# Schemes the device can be set to
SCHEMES: tuple[ARAuraScheme, ...] = tuple(
    scheme
    for scheme in ARAuraScheme
    if ARAuraScheme.OFF < scheme <= ARAuraScheme.BLINKING
    and scheme not in AURA_READ_ONLY_SCHEMES
)


def _scheme(raw: Any) -> ARAuraScheme:
    """Read a `ledg_scheme` code, legacy-only values are unknown here."""

    scheme = ARAuraScheme.from_value(raw)
    return scheme if scheme <= ARAuraScheme.BLINKING else ARAuraScheme.UNKNOWN


def _parse_scheme_colors(
    data: dict[Any, Any], scale: int
) -> dict[ARAuraScheme, list[Color]]:
    """Parse per-scheme colors from the indexed color sources."""

    colors: dict[ARAuraScheme, list[Color]] = {}
    for source in _COLOR_SOURCES:
        parsed = parse_colors(data.get(source), scale=scale)
        if parsed:
            colors[ARAuraScheme(int(source.index))] = parsed

    return colors


def translate(
    data: dict[Any, Any], identity: ARDeviceIdentity | None
) -> dict[ARAuraField, Any]:
    """Translate the `ledg_*` nvram into the Aura data."""

    scheme = _scheme(data.get(ARNvramType.AURA_SCHEME))
    scheme_prev = _scheme(data.get(ARNvramType.AURA_SCHEME_PREV))

    state = raw_to_bool(data.get(ARNvramType.AURA)) or False
    if scheme is ARAuraScheme.OFF:
        state = False

    day_colors = _parse_scheme_colors(data, COLOR_SCALE_ASUS_DAY)

    zones = (
        raw_to_int(data.get(ARNvramType.AURA_COUNT))
        or zone_count(identity)
        or len(day_colors.get(ARAuraScheme.STATIC, []))
    )

    result: dict[ARAuraField, Any] = {
        ARAuraField.STATE: state,
        ARAuraField.SCHEME: scheme,
        ARAuraField.SCHEME_PREV: scheme_prev,
        ARAuraField.ZONES: zones,
        ARAuraField.COLORS: day_colors,
    }

    if night_mode_supported(identity):
        result[ARAuraField.NIGHT_MODE] = (
            raw_to_bool(data.get(ARNvramType.AURA_NIGHT_MODE)) or False
        )

    active = day_colors.get(scheme) if scheme in AURA_COLOR_SCHEMES else None
    return result | summarize(active, zones)


def _build_color_payload(
    action: ARAuraAction,
    current: dict[ARAuraField, Any],
    scheme: ARAuraScheme,
) -> dict[str, str]:
    """Build the ledg_rgb payload for a color scheme."""

    zones = current.get(ARAuraField.ZONES) or 0
    if zones < 1:
        # No zones to color; avoid sending an empty ledg_rgb that wipes colors
        return {}

    stored = current.get(ARAuraField.COLORS, {}).get(scheme)
    colors = fit_zones(list(stored or default_colors(zones)), zones)
    colors = apply_color(colors, action.color, action.zone)
    colors = apply_brightness(colors, action.brightness, action.zone)

    return {
        ARNvramType.AURA_RGB: dump_colors(colors, scale=COLOR_SCALE_ASUS_DAY)
    }


def build_payload(
    action: ARAuraAction,
    current: dict[ARAuraField, Any],
    scheme: ARAuraScheme,
) -> dict[ARNvramType | str, Any]:
    """Build the `ledg_*` values applying the action."""

    payload: dict[ARNvramType | str, Any] = {
        ARNvramType.AURA_SCHEME: int(scheme)
    }

    if action.night_mode is not None and ARAuraField.NIGHT_MODE in current:
        payload[ARNvramType.AURA_NIGHT_MODE] = action.night_mode

    editing_colors = action.color is not None or action.brightness is not None
    if scheme in AURA_COLOR_SCHEMES and editing_colors:
        payload.update(_build_color_payload(action, current, scheme))

    return payload


async def async_apply(
    callback: ARCallbackType,
    payload: dict[ARNvramType | str, Any],
    fetch_raw_callback: ARCallbackType | None = None,
) -> bool:
    """Post the values to the Aura endpoint, True when applied."""

    request = dict_to_request(
        nvram_arguments(payload),
        request_type=get_endpoint_request_type(AREndpoint.SET_AURA),
    )

    # Post raw: async_fetch returns None on failure and the body on success,
    # while async_read would collapse a failed fetch to {} and hide it
    poster = fetch_raw_callback or callback
    data = await poster(endpoint=AREndpoint.SET_AURA, request=request)
    # The CGI answers every request; only `200` means it was applied
    return read_status_code(data) == STATUS_CODE_OK


__all__ = [
    "REQUEST",
    "SCHEMES",
    "async_apply",
    "build_payload",
    "translate",
]
