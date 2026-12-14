"""Aura enums for AsusRouter."""

from __future__ import annotations

from enum import IntEnum, StrEnum

from asusrouter.const import UNKNOWN_MEMBER, UNKNOWN_MEMBER_STR
from asusrouter.tools.enum import FromIntMixin, FromStrMixin


class ARAuraBackend(FromStrMixin, StrEnum):
    """Aura data format of the device firmware."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    LEDG = "ledg"  # `ledg_*` nvram
    LEGACY = "legacy"  # `aurargb_*` nvram of older devices


class ARAuraCapability(FromStrMixin, StrEnum):
    """Aura capabilities a device advertises. Acts as a database."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    LEGACY = "legacy"  # `aurargb_*` nvram
    NIGHT_MODE = "night_mode"
    ZONE = "zone"


class ARAuraScheme(FromIntMixin, IntEnum):
    """Aura light effect scheme.

    Values up to 9 are the device `ledg_scheme` codes. The legacy-only
    schemes use values from 100, which are not device codes
    """

    UNKNOWN = UNKNOWN_MEMBER

    ON = -1  # restore the previous scheme
    OFF = 0
    GRADIENT = 1
    STATIC = 2
    BREATHING = 3
    EVOLUTION = 4
    RAINBOW = 5
    WAVE = 6
    MARQUEE = 7
    CUSTOM = 8  # read-only here
    BLINKING = 9  # transient (setup finish), read-only

    # Legacy only
    EVENT = 100  # follows router events
    FLASH = 101
    COLOR_CYCLE = 102
    STROBING = 103
    COMET = 104
    YOYO = 105
    STARRY_NIGHT = 106


# Schemes whose colors are user-defined and sent on change, on `ledg` only;
# `aura_color_schemes` gives them for any device
AURA_COLOR_SCHEMES = frozenset(
    {
        ARAuraScheme.GRADIENT,
        ARAuraScheme.STATIC,
        ARAuraScheme.BREATHING,
        ARAuraScheme.MARQUEE,
    }
)

# Schemes only read, never written
AURA_READ_ONLY_SCHEMES = frozenset(
    {
        ARAuraScheme.BLINKING,
        ARAuraScheme.CUSTOM,
    }
)


class ARAuraField(FromStrMixin, StrEnum):
    """Keys of the Aura data dict."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    BRIGHTNESS = "brightness"  # active scheme peak brightness
    COLOR = "color"  # active scheme blended color
    COLORS = "colors"  # colors per scheme
    COLOR_SCHEMES = "color_schemes"  # schemes of the device showing a color
    NIGHT_COLORS = "night_colors"  # reserved; not in use
    NIGHT_MODE = "night_mode"
    SCHEME = "scheme"
    SCHEME_PREV = "scheme_prev"
    SCHEMES = "schemes"  # schemes the device can be set to
    SDN = "sdn"  # reserved; not in use
    STATE = "state"  # master LED on/off
    ZONE_COLORS = "zone_colors"  # active scheme color per zone, or None
    ZONES = "zones"


__all__ = [
    "AURA_COLOR_SCHEMES",
    "AURA_READ_ONLY_SCHEMES",
    "ARAuraBackend",
    "ARAuraCapability",
    "ARAuraField",
    "ARAuraScheme",
]
