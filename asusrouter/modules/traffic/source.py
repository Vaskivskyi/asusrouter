"""Traffic data source for AsusRouter."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.common.metrics import ARMetricType
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.source import ARDataSource
from asusrouter.modules.traffic.aimesh import (
    AIMESH_METRICS,
    ARTrafficAiMeshSource,
    is_wireless_backhaul,
)
from asusrouter.modules.traffic.base import ARTrafficLink, ARTrafficSource
from asusrouter.modules.traffic.enums import ARTrafficPath, ARTrafficType
from asusrouter.modules.traffic.interface import (
    INTERFACE_METRICS,
    ARTrafficInterfaceSource,
)
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.types import ARCallbackType

__all__ = [
    "TRAFFIC_METRICS",
    "ARTrafficSource",
    "fetch_state",
    "traffic_metrics",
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
    ARTrafficType.WAN: _INTERFACE,
    ARTrafficType.WAN_SECONDARY: _INTERFACE,
}

# IMPORTANT
# Router always counts traffic for itself, not for clients
# This causes confusion since WebUI reshuffles them to be "user-friendly"
# So we provide both the raw RX/TX values and the processed
# download/upload for convenience

# Links where the router receives the download
# A WiFi backhaul is counted by the parent, so it is client-side there
_WAN_SIDE: frozenset[ARTrafficLink] = frozenset(
    {
        ARTrafficType.BACKHAUL,
        ARTrafficType.WAN,
        ARTrafficType.WAN_SECONDARY,
    }
)
# Client-side links besides the WiFi bands
# BRIDGE as measured on GT-BE19000AI, the WebUI does not swap it
_CLIENT_SIDE: frozenset[ARTrafficLink] = frozenset(
    {
        ARTrafficType.BRIDGE,
        ARTrafficType.LACP,
        ARTrafficType.LACP1,
        ARTrafficType.LACP2,
        ARTrafficType.WIRED,
    }
)

# Router-side metric -> download or upload metric on a WAN-side link
_WAN_SIDE_DIRECTIONS: dict[ARMetricType, ARMetricType] = {
    ARMetricType.PHY_RX_SPEED: ARMetricType.PHY_DOWNLOAD_SPEED,
    ARMetricType.PHY_TX_SPEED: ARMetricType.PHY_UPLOAD_SPEED,
    ARMetricType.RX: ARMetricType.DOWNLOAD,
    ARMetricType.RX_SPEED: ARMetricType.DOWNLOAD_SPEED,
    ARMetricType.RX_SPEED_AVG: ARMetricType.DOWNLOAD_SPEED_AVG,
    ARMetricType.TX: ARMetricType.UPLOAD,
    ARMetricType.TX_SPEED: ARMetricType.UPLOAD_SPEED,
    ARMetricType.TX_SPEED_AVG: ARMetricType.UPLOAD_SPEED_AVG,
}
# Router-side metric -> download or upload metric on a client-side link
_CLIENT_SIDE_DIRECTIONS: dict[ARMetricType, ARMetricType] = {
    ARMetricType.PHY_RX_SPEED: ARMetricType.PHY_UPLOAD_SPEED,
    ARMetricType.PHY_TX_SPEED: ARMetricType.PHY_DOWNLOAD_SPEED,
    ARMetricType.RX: ARMetricType.UPLOAD,
    ARMetricType.RX_SPEED: ARMetricType.UPLOAD_SPEED,
    ARMetricType.RX_SPEED_AVG: ARMetricType.UPLOAD_SPEED_AVG,
    ARMetricType.TX: ARMetricType.DOWNLOAD,
    ARMetricType.TX_SPEED: ARMetricType.DOWNLOAD_SPEED,
    ARMetricType.TX_SPEED_AVG: ARMetricType.DOWNLOAD_SPEED_AVG,
}


def traffic_paths(link: ARTrafficLink) -> frozenset[ARTrafficPath]:
    """Get the paths reading the traffic of a link."""

    return _LINK_PATHS.get(link, _BOTH)


def _directions(
    link: ARTrafficLink, *, wireless_backhaul: bool = False
) -> dict[ARMetricType, ARMetricType] | None:
    """Get the download and upload table of a link, or None if unknown."""

    if link is ARTrafficType.BACKHAUL and wireless_backhaul:
        return _CLIENT_SIDE_DIRECTIONS
    if link in _WAN_SIDE:
        return _WAN_SIDE_DIRECTIONS
    if isinstance(link, ARWiFiBand) or link in _CLIENT_SIDE:
        return _CLIENT_SIDE_DIRECTIONS
    return None


def traffic_metrics(
    link: ARTrafficLink,
    path: ARTrafficPath | None = None,
    *,
    raw: bool = True,
) -> frozenset[ARMetricType]:
    """Get the metrics of a link, download and upload included."""

    paths = traffic_paths(link)
    if path is not None:
        # A path that never reads the link has no metrics for it
        paths &= {path}
    metrics = frozenset().union(*(TRAFFIC_METRICS[item] for item in paths))
    directions = _directions(link)
    if directions is None:
        return metrics
    directed = {
        directions[metric] for metric in metrics if metric in directions
    }
    # Without raw, the router-side metrics copied to a direction are left out
    return (metrics if raw else metrics - directions.keys()) | directed


def _add_directions(
    link: ARTrafficLink,
    metrics: dict[ARMetricType, Any],
    *,
    wireless_backhaul: bool,
) -> dict[ARMetricType, Any]:
    """Add download and upload, copied from the router-side metrics."""

    directions = _directions(link, wireless_backhaul=wireless_backhaul)
    if directions is None:
        return metrics
    for metric, directed in directions.items():
        if metric in metrics:
            metrics[directed] = metrics[metric]
    return metrics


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
        base = merged.get(key, {})
        # Interface has an average only to mark the firmware speeds as wrong
        merged[key] = (
            {**value, **base}
            if ARMetricType.RX_SPEED_AVG in base
            else {**base, **value}
        )
    # Directions only after the merge, so they follow the winning source
    wireless_backhaul = is_wireless_backhaul(
        target or (identity.mac if identity is not None else None), identity
    )
    return {
        key: _add_directions(key, value, wireless_backhaul=wireless_backhaul)
        for key, value in merged.items()
    }


ARCallReg.register_source(ARTrafficSource, fetch_state=fetch_state)
