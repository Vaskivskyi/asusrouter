"""Aura backend of the `aurargb_*` nvram of older devices."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, NamedTuple

from asusrouter.modules.aura.effect import (
    apply_brightness,
    apply_color,
    summarize,
)
from asusrouter.modules.aura.enums import ARAuraField, ARAuraScheme
from asusrouter.modules.common.command import ARService
from asusrouter.modules.nvram import ARNvramItem, ARNvramType
from asusrouter.modules.service.action import ARServiceInput
from asusrouter.tools.color import COLOR_SCALE, Color
from asusrouter.tools.converters.raw import raw_to_bool

if TYPE_CHECKING:
    from asusrouter.modules.aura.action import ARAuraAction
    from asusrouter.modules.device.identity import ARDeviceIdentity

REQUEST: tuple[ARNvramItem, ...] = (
    ARNvramType.AURA_LEGACY,
    ARNvramType.AURA_LEGACY_VALUE,
)

SERVICE: ARServiceInput = ARService.AURA_RGB_START

# Device mode codes of the schemes, as the web panel sets them
_MODES: dict[int, ARAuraScheme] = {
    0: ARAuraScheme.EVENT,
    1: ARAuraScheme.STATIC,
    2: ARAuraScheme.BREATHING,
    3: ARAuraScheme.FLASH,
    4: ARAuraScheme.COLOR_CYCLE,
    5: ARAuraScheme.RAINBOW,
    6: ARAuraScheme.STROBING,
    8: ARAuraScheme.COMET,
    11: ARAuraScheme.WAVE,
    12: ARAuraScheme.YOYO,
    13: ARAuraScheme.STARRY_NIGHT,
}
_CODES: dict[ARAuraScheme, int] = {
    scheme: code for code, scheme in _MODES.items()
}

# Schemes showing the stored color
COLOR_SCHEMES = frozenset(
    {
        ARAuraScheme.BREATHING,
        ARAuraScheme.FLASH,
        ARAuraScheme.STATIC,
    }
)

# Speeds the web panel sets, 0 for every other scheme
_SPEEDS: dict[ARAuraScheme, int] = {ARAuraScheme.COLOR_CYCLE: 2}

# The web panel offers the event scheme only on this model
_EVENT_MODEL = "GT-AC2900"

# Color of the web panel when none is stored
_DEFAULT_COLOR = Color(COLOR_SCALE, 0, 0)

# Fields of `R,G,B,mode,speed,direction`
_FIELDS = 6


class _Value(NamedTuple):
    """The parsed `aurargb_val`."""

    color: Color
    mode: int
    direction: int


def _read_value(raw: Any) -> _Value | None:
    """Parse `R,G,B,mode,speed,direction`, None when malformed."""

    if not isinstance(raw, str):
        return None
    parts = raw.split(",")
    if len(parts) != _FIELDS:
        return None
    try:
        red, green, blue, mode, _, direction = (int(part) for part in parts)
    except ValueError:
        return None
    color = Color.from_asus(red, green, blue, scale=COLOR_SCALE)
    return _Value(color, mode, direction)


def schemes(identity: ARDeviceIdentity | None) -> tuple[ARAuraScheme, ...]:
    """Get the schemes the device can be set to."""

    model = identity.model if identity is not None else None
    return tuple(
        scheme
        for scheme in _MODES.values()
        if scheme is not ARAuraScheme.EVENT or model == _EVENT_MODEL
    )


def translate(
    data: dict[Any, Any], identity: ARDeviceIdentity | None
) -> dict[ARAuraField, Any]:
    """Translate the `aurargb_*` nvram into the Aura data."""

    value = _read_value(data.get(ARNvramType.AURA_LEGACY_VALUE))
    stored = (
        _MODES.get(value.mode, ARAuraScheme.UNKNOWN)
        if value is not None
        else ARAuraScheme.UNKNOWN
    )
    state = bool(raw_to_bool(data.get(ARNvramType.AURA_LEGACY)))

    # One color for every scheme showing it, a single zone
    color = value.color if value is not None else None
    colors = (
        {scheme: [color] for scheme in COLOR_SCHEMES}
        if color is not None
        else {}
    )
    active = colors.get(stored) if state else None

    return {
        ARAuraField.STATE: state,
        ARAuraField.SCHEME: stored if state else ARAuraScheme.OFF,
        ARAuraField.SCHEME_PREV: stored,
        ARAuraField.ZONES: 1,
        ARAuraField.COLORS: colors,
    } | summarize(active, 1)


def build_payload(
    action: ARAuraAction,
    raw: Any,
    scheme: ARAuraScheme,
) -> dict[ARNvramType | str, Any]:
    """Build the `aurargb_*` values applying the action."""

    if scheme is ARAuraScheme.OFF:
        return {ARNvramType.AURA_LEGACY: 0}

    value = _read_value(raw)
    color = value.color if value is not None else _DEFAULT_COLOR
    if scheme in COLOR_SCHEMES:
        color = apply_brightness(
            apply_color([color], action.color), action.brightness
        )[0]
    red, green, blue = color.to_asus(scale=COLOR_SCALE)
    # The web panel keeps the stored direction
    direction = value.direction if value is not None else 0
    fields = (
        red,
        green,
        blue,
        _CODES[scheme],
        _SPEEDS.get(scheme, 0),
        direction,
    )
    return {
        ARNvramType.AURA_LEGACY: 1,
        ARNvramType.AURA_LEGACY_VALUE: ",".join(
            str(field) for field in fields
        ),
    }


__all__ = [
    "REQUEST",
    "COLOR_SCHEMES",
    "SERVICE",
    "build_payload",
    "schemes",
    "translate",
]
