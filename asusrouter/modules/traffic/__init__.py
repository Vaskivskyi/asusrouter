"""Traffic module for AsusRouter."""

from __future__ import annotations

from asusrouter.modules.traffic.aimesh import ARTrafficAiMeshSource
from asusrouter.modules.traffic.base import ARTrafficLink, ARTrafficSource
from asusrouter.modules.traffic.enums import ARTrafficPath, ARTrafficType
from asusrouter.modules.traffic.interface import (
    ARTrafficInterfaceSource,
    ARTrafficWiredTotal,
)
from asusrouter.modules.traffic.source import (
    TRAFFIC_METRICS,
    fetch_state,
    traffic_metrics,
    traffic_paths,
)

__all__ = [
    "TRAFFIC_METRICS",
    "ARTrafficAiMeshSource",
    "ARTrafficInterfaceSource",
    "ARTrafficLink",
    "ARTrafficPath",
    "ARTrafficSource",
    "ARTrafficType",
    "ARTrafficWiredTotal",
    "fetch_state",
    "traffic_metrics",
    "traffic_paths",
]
