"""Traffic enums for AsusRouter."""

from __future__ import annotations

from enum import StrEnum

from asusrouter.const import UNKNOWN_MEMBER_STR
from asusrouter.tools.enum import FromStrMixin


class ARTrafficPath(FromStrMixin, StrEnum):
    """A way the traffic of a link is read."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    AIMESH = "aimesh"  # AiMesh link rates measured by the router
    INTERFACE = "interface"  # netdev counters of the connected device


class ARTrafficType(FromStrMixin, StrEnum):
    """A traffic link / interface type."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    BACKHAUL = "backhaul"
    BRIDGE = "bridge"
    LACP = "lacp"
    LACP1 = "lacp1"
    LACP2 = "lacp2"
    USB = "usb"
    WAN = "wan"
    WAN_SECONDARY = "wan_secondary"  # WAN unit 1, any type (Ethernet, USB)
    WIRED = "wired"


__all__ = [
    "ARTrafficPath",
    "ARTrafficType",
]
