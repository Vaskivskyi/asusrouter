"""Common parental control module for AsusRouter."""

from __future__ import annotations

from enum import IntEnum, StrEnum

from asusrouter.const import UNKNOWN_MEMBER, UNKNOWN_MEMBER_STR
from asusrouter.tools.enum import FromIntMixin, FromStrMixin


class ARParentalControlCapability(FromStrMixin, StrEnum):
    """Parental control capabilities."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    MAX_ENTRIES = "max_entries"
    MAX_RULES = "max_rules"
    SCHED_VERSION = "sched_version"


class ARParentalControlType(FromIntMixin, IntEnum):
    """Per-rule type. Values are the device `MULTIFILTER_ENABLE` codes."""

    UNKNOWN = UNKNOWN_MEMBER

    DISABLE = 0
    TIME = 1  # follow the timemap schedule (offline/online per mode)
    BLOCK = 2  # block at all times


__all__ = [
    "ARParentalControlCapability",
    "ARParentalControlType",
]
