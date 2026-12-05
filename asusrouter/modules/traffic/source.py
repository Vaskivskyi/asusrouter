"""Traffic data source for AsusRouter."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.common.metrics import ARMetricType
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.source import ARDataSource
from asusrouter.modules.traffic.aimesh import (
    AIMESH_METRICS,
    ARTrafficAiMeshSource,
)
from asusrouter.modules.traffic.base import ARTrafficLink, ARTrafficSource
from asusrouter.modules.traffic.enums import ARTrafficPath, ARTrafficType
from asusrouter.modules.traffic.interface import (
    INTERFACE_METRICS,
    ARTrafficInterfaceSource,
)
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.types import ARCallbackType

__all__ = [
    "TRAFFIC_METRICS",
    "ARTrafficSource",
    "fetch_state",
    "traffic_paths",
]

# Metrics each path can report
TRAFFIC_METRICS: dict[ARTrafficPath, frozenset[ARMetricType]] = {
    ARTrafficPath.AIMESH: AIMESH_METRICS,
    ARTrafficPath.INTERFACE: INTERFACE_METRICS,
}

_AIMESH = frozenset({ARTrafficPath.AIMESH})
_BOTH = frozenset({ARTrafficPath.AIMESH, ARTrafficPath.INTERFACE})
_INTERFACE = frozenset({ARTrafficPath.INTERFACE})

# Links not read by both paths, the rest (wired, bands) are
_LINK_PATHS: dict[ARTrafficLink, frozenset[ARTrafficPath]] = {
    ARTrafficType.BACKHAUL: _AIMESH,
    ARTrafficType.BRIDGE: _INTERFACE,
    ARTrafficType.LACP: _INTERFACE,
    ARTrafficType.LACP1: _INTERFACE,
    ARTrafficType.LACP2: _INTERFACE,
    ARTrafficType.USB: _INTERFACE,
    ARTrafficType.WAN: _INTERFACE,
}


def traffic_paths(link: ARTrafficLink) -> frozenset[ARTrafficPath]:
    """Get the paths reading the traffic of a link."""

    return _LINK_PATHS.get(link, _BOTH)


def _content(value: Any) -> dict[ARTrafficLink, Any]:
    """Coerce a fetched source content to a dict."""

    return value if isinstance(value, dict) else {}


async def fetch_state(
    callback: ARCallbackType,
    source: ARTrafficSource,
    *,
    identity: ARDeviceIdentity | None = None,
    fetch_data_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> dict[ARTrafficLink, Any]:
    """Dispatch and merge AiMesh and interface traffic for the source."""

    if fetch_data_callback is None:
        return {}

    target = source.target
    link = source.link
    is_self = target is None or (
        identity is not None and target == identity.mac
    )

    # AiMesh serves bands / WIRED / BACKHAUL; interface serves the rest.
    # Both go into one pipeline request, so they are fetched concurrently
    aimesh_source: ARTrafficAiMeshSource | None = None
    interface_source: ARTrafficInterfaceSource | None = None
    request: list[ARDataSource] = []
    paths = _BOTH if link is None else traffic_paths(link)
    if ARTrafficPath.AIMESH in paths:
        aimesh_source = ARTrafficAiMeshSource(link=link, target=target)
        request.append(aimesh_source)
    # Interface (counters + speeds) only for the connected router
    if is_self and ARTrafficPath.INTERFACE in paths:
        interface_source = ARTrafficInterfaceSource()
        request.append(interface_source)

    if not request:
        return {}

    results = await fetch_data_callback(request)
    if not isinstance(results, dict):
        results = {}

    aimesh = _content(results.get(aimesh_source))
    interface = _content(results.get(interface_source))
    if link is not None:
        interface = {link: interface[link]} if link in interface else {}

    # Interface is the base (byte counters); AiMesh overlays it and wins on
    # shared keys (its measured speeds are more precise than netdev deltas)
    merged: dict[ARTrafficLink, Any] = {
        key: dict(value) for key, value in interface.items()
    }
    for key, value in aimesh.items():
        merged[key] = {**merged.get(key, {}), **value}
    return merged


ARCallReg.register_source(ARTrafficSource, fetch_state=fetch_state)
