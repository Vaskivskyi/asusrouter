"""Network module for AsusRouter."""

from __future__ import annotations

from asusrouter.modules.network.action import ARNetworkAction, run_action
from asusrouter.modules.network.enums import (
    ARNetworkBackend,
    ARNetworkField,
    ARNetworkSchedule,
    ARNetworkType,
    ARSDNCapability,
)
from asusrouter.modules.network.handle import ARNetworkHandle, ARNetworkKey
from asusrouter.modules.network.source import (
    ARNetworkSource,
    ARNetworkSourceUniversal,
    fetch_state,
    translate_state,
)

__all__ = [
    "ARNetworkAction",
    "ARNetworkBackend",
    "ARNetworkField",
    "ARNetworkHandle",
    "ARNetworkKey",
    "ARNetworkSchedule",
    "ARNetworkSource",
    "ARNetworkSourceUniversal",
    "ARNetworkType",
    "ARSDNCapability",
    "fetch_state",
    "run_action",
    "translate_state",
]
