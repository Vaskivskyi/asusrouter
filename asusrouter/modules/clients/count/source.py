"""Connected clients count data source for AsusRouter."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.clients.models import ARClientsCount
from asusrouter.modules.clients.source import ARClientsSourceUniversal
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.endpoint import (
    NODE_MAC,
    AREndpoint,
    get_endpoint_request_type,
)
from asusrouter.modules.endpoint.diagnostics import diag_window
from asusrouter.modules.source import ARTargetedSource
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_int
from asusrouter.tools.identifiers import MacAddress
from asusrouter.tools.types import ARCallbackType
from asusrouter.tools.writers import dict_to_request

_DIAG_REQUEST_TYPE = get_endpoint_request_type(
    AREndpoint.FETCH_DIAGNOSTICS_ACTIVE_CLIENT
)

# Diagnostics reply key: per-point client counts, oldest first
_KEY_COUNT = "count"


class ARClientsCountSource(ARTargetedSource):
    """Connected clients count data source."""


# Universal instance - preferred (targets all nodes)
ARClientsCountSourceUniversal: ARClientsCountSource = ARClientsCountSource()


def _build_request(mac: MacAddress) -> str:
    """Build the active-client diagnostics request for one node MAC."""

    return dict_to_request(
        {**diag_window(), NODE_MAC: mac},
        request_type=_DIAG_REQUEST_TYPE,
    )


async def _fetch_modern_one(
    callback: ARCallbackType, mac: MacAddress
) -> int | None:
    """Fetch the newest connected-client count for one node."""

    data = await callback(
        endpoint=AREndpoint.FETCH_DIAGNOSTICS_ACTIVE_CLIENT,
        request=_build_request(mac),
    )
    counts = data.get(_KEY_COUNT) if isinstance(data, dict) else None
    if not isinstance(counts, list) or not counts:
        return None

    # A refresh can momentarily report 0; fall back one point only
    last = raw_to_int(counts[-1])
    if last == 0:
        prev_point = counts[-2:-1]
        prev = raw_to_int(prev_point[0]) if prev_point else None
        if prev:
            return prev

    return last


def _target_macs(
    source: ARClientsCountSource, identity: ARDeviceIdentity
) -> list[MacAddress]:
    """Resolve the nodes to report: the target, else all known nodes."""

    if source.target is not None:
        return [source.target]
    nodes = identity.aimesh.macs()
    if nodes:
        return nodes
    return [identity.mac] if identity.mac is not None else []


async def _fetch_modern(
    callback: ARCallbackType, macs: list[MacAddress]
) -> dict[MacAddress, int]:
    """Fetch the per-node counts from the active-client diagnostics."""

    result: dict[MacAddress, int] = {}
    for mac in macs:
        count = await _fetch_modern_one(callback, mac)
        if count is not None:
            result[mac] = count
    return result


async def _fetch_legacy(
    fetch_data_callback: ARCallbackType | None, macs: list[MacAddress]
) -> dict[MacAddress, int]:
    """Count the online clients per node from the clients source."""

    if fetch_data_callback is None:
        return {}
    clients = await fetch_data_callback(ARClientsSourceUniversal)
    if not isinstance(clients, dict):
        return {}

    per_node: dict[MacAddress, int] = {}
    for client in clients.values():
        if client.online is not True or client.connection is None:
            continue
        node = client.connection.node
        if node is not None:
            per_node[node] = per_node.get(node, 0) + 1

    # Report every requested node, filling absent ones with zero
    return {mac: per_node.get(mac, 0) for mac in macs}


async def fetch_state(
    callback: ARCallbackType,
    source: ARClientsCountSource,
    *,
    identity: ARDeviceIdentity,
    fetch_data_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARClientsCount:
    """Fetch per-node connected clients counts, preferring diagnostics."""

    macs = _target_macs(source, identity)
    if not macs:
        return ARClientsCount()

    modern = await _fetch_modern(callback, macs)
    if modern:
        return ARClientsCount(nodes=modern)

    return ARClientsCount(nodes=await _fetch_legacy(fetch_data_callback, macs))


ARCallReg.register_source(ARClientsCountSource, fetch_state=fetch_state)


__all__ = [
    "ARClientsCountSource",
    "ARClientsCountSourceUniversal",
    "fetch_state",
]
