"""Interface traffic module for AsusRouter."""

from __future__ import annotations

from asusrouter.modules.traffic.interface.source import (
    INTERFACE_METRICS,
    ARTrafficInterfaceSource,
    fetch_state,
    translate_state,
)

__all__ = [
    "INTERFACE_METRICS",
    "ARTrafficInterfaceSource",
    "fetch_state",
    "translate_state",
]
