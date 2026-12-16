"""WAN module for AsusRouter."""

from __future__ import annotations

from asusrouter.modules.wan.action import ARWanAction, run_action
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
    WAN_UNITS,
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
    "WAN_UNITS",
    "ARDualWan",
    "ARDualWanMode",
    "ARWANCapability",
    "ARWan",
    "ARWanAddress",
    "ARWanAction",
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
    "run_action",
    "translate_state",
]
