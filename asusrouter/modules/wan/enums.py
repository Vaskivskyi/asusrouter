"""WAN enums for AsusRouter."""

from __future__ import annotations

from enum import StrEnum

from asusrouter.const import UNKNOWN_MEMBER_STR
from asusrouter.modules.common.wan import (
    ARWanAutoDetectState,
    ARWanAuxState,
    ARWanRealIpState,
    ARWanState,
    ARWanStopReason,
)
from asusrouter.tools.enum import FromStrMixin


class ARDualWanMode(FromStrMixin, StrEnum):
    """Dual WAN operating mode."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    FAILOVER = "fo"
    FALLBACK = "fb"
    LOAD_BALANCE = "lb"


class ARWANCapability(FromStrMixin, StrEnum):
    """WAN capabilities."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    AGGREGATION = "aggregation"
    DUALWAN = "dualwan"
    LIMIT = "limit"
    REAL_IP = "real_ip"


class ARWanCommand(FromStrMixin, StrEnum):
    """Command a WAN action runs on a WAN unit."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    DISABLE = "disable"
    ENABLE = "enable"
    RESTART = "restart"


__all__ = [
    "ARDualWanMode",
    "ARWANCapability",
    "ARWanAuxState",
    "ARWanRealIpState",
    "ARWanAutoDetectState",
    "ARWanCommand",
    "ARWanState",
    "ARWanStopReason",
]
