"""USB enums for AsusRouter."""

from __future__ import annotations

from enum import IntEnum, StrEnum

from asusrouter.const import UNKNOWN_MEMBER, UNKNOWN_MEMBER_STR
from asusrouter.tools.enum import FromIntMixin, FromStrMixin


class ARUSBCapability(FromStrMixin, StrEnum):
    """USB capabilities a device advertises. Acts as a database."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    GENERATION = "generation"
    MODEM = "modem"
    PORTS_COUNT = "ports_count"
    WAN = "wan"


class ARUSBGeneration(FromIntMixin, IntEnum):
    """USB generation types."""

    UNKNOWN = UNKNOWN_MEMBER

    USB = 1
    USB_2 = 2
    USB_3 = 3


class ARUSBSpeed(FromIntMixin, IntEnum):
    """USB link speed in Mbps."""

    UNKNOWN = UNKNOWN_MEMBER

    DOWN = 0
    USB2 = 480
    USB3 = 5000
    USB3_1 = 10000
    USB3_2 = 20000


class ARUSBDeviceType(FromStrMixin, StrEnum):
    """Type of a connected USB device."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    MODEM = "modem"
    PRINTER = "printer"
    STORAGE = "storage"


__all__ = [
    "ARUSBCapability",
    "ARUSBDeviceType",
    "ARUSBGeneration",
    "ARUSBSpeed",
]
