"""Interface traffic module for AsusRouter."""

from __future__ import annotations

from asusrouter.modules.traffic.interface.source import (
    INTERFACE_METRICS,
    ARTrafficInterfaceSource,
    fetch_state,
    translate_state,
)
from asusrouter.modules.traffic.interface.wired import ARTrafficWiredTotal

__all__ = [
    "INTERFACE_METRICS",
    "ARTrafficInterfaceSource",
    "ARTrafficWiredTotal",
    "fetch_state",
    "translate_state",
]
