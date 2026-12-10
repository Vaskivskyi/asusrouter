"""WAN module for AsusRouter."""

from __future__ import annotations

from asusrouter.modules.wan.enums import (
    ARDualWanMode,
    ARWanAutoDetectState,
    ARWanAuxState,
    ARWANCapability,
    ARWanRealIpState,
    ARWanState,
    ARWanStopReason,
)
from asusrouter.modules.wan.source import (
    ARDualWan,
    ARWan,
    ARWanAddress,
    ARWanAggregation,
    ARWanPPP,
    ARWanSoftwire,
    ARWanSource,
    ARWanSourceUniversal,
    ARWanUnit,
    ARWanVlan,
    ARWanWatchdog,
    fetch_state,
    translate_state,
)

__all__ = [
    "ARDualWan",
    "ARDualWanMode",
    "ARWANCapability",
    "ARWan",
    "ARWanAddress",
    "ARWanAggregation",
    "ARWanAuxState",
    "ARWanRealIpState",
    "ARWanAutoDetectState",
    "ARWanPPP",
    "ARWanSoftwire",
    "ARWanSource",
    "ARWanSourceUniversal",
    "ARWanState",
    "ARWanStopReason",
    "ARWanUnit",
    "ARWanVlan",
    "ARWanWatchdog",
    "fetch_state",
    "translate_state",
]
