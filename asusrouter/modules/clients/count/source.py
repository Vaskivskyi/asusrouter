"""Connected clients count data source for AsusRouter."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.clients.models import ARClientsCount
from asusrouter.modules.clients.source import ARClientsSourceUniversal
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.endpoint.diagnostics import diag_request
from asusrouter.modules.source import ARTargetedSource, async_fetch_source
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.support.helpers import support_value
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_int
from asusrouter.tools.identifiers import MacAddress
from asusrouter.tools.types import ARCallbackType

# Diagnostics reply key: per-point client counts, oldest first
_KEY_COUNT = "count"


class ARClientsCountSource(ARTargetedSource):
    """Connected clients count data source."""


# Universal instance - preferred (targets all nodes)
ARClientsCountSourceUniversal: ARClientsCountSource = ARClientsCountSource()


async def _fetch_modern_one(
    callback: ARCallbackType, mac: MacAddress
) -> int | None:
    """Fetch the newest connected-client count for one node."""

    data = await callback(
        endpoint=AREndpoint.FETCH_DIAGNOSTICS_ACTIVE_CLIENT,
        request=diag_request(
            AREndpoint.FETCH_DIAGNOSTICS_ACTIVE_CLIENT, node=mac
        ),
    )
    counts = data.get(_KEY_COUNT) if isinstance(data, dict) else None
    if not isinstance(counts, list) or not counts:
        return None

    return raw_to_int(counts[-1])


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

    clients = await async_fetch_source(
        fetch_data_callback, ARClientsSourceUniversal
    )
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

    # Only a known missing `conndiag` skips the CGI (a certain 404); unknown
    # support still tries it
    diag: dict[MacAddress, int] = {}
    if support_value(identity.support, ARSupportType.DIAGNOSTICS) is not False:
        diag = await _fetch_modern(callback, macs)

    # A node without a non-zero diagnostics count is counted from the client
    # list: some nodes keep reporting zero while clients are connected
    pending = [mac for mac in macs if not diag.get(mac)]
    listed = (
        await _fetch_legacy(fetch_data_callback, pending) if pending else {}
    )

    # Client list wins for pending nodes; without it a diagnostics zero stays
    counts = {**diag, **listed}
    return ARClientsCount(
        nodes={mac: counts[mac] for mac in macs if mac in counts}
    )


ARCallReg.register_source(ARClientsCountSource, fetch_state=fetch_state)


__all__ = [
    "ARClientsCountSource",
    "ARClientsCountSourceUniversal",
    "fetch_state",
]
