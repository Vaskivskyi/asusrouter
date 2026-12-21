"""Connected clients count data source for AsusRouter."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.clients.models import ARClientsCount
from asusrouter.modules.clients.source import ARClientsSourceUniversal
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.source import ARTargetedSource, async_fetch_source
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.identifiers import MacAddress
from asusrouter.tools.types import ARCallbackType


class ARClientsCountSource(ARTargetedSource):
    """Connected clients count data source."""


# Universal instance - preferred (targets all nodes)
ARClientsCountSourceUniversal: ARClientsCountSource = ARClientsCountSource()


def target_node_macs(
    source: ARTargetedSource, identity: ARDeviceIdentity
) -> list[MacAddress]:
    """Resolve the nodes to report: the target, else all known nodes."""

    if source.target is not None:
        return [source.target]
    nodes = identity.aimesh.macs()
    if nodes:
        return nodes
    return [identity.mac] if identity.mac is not None else []


async def fetch_state(
    callback: ARCallbackType,
    source: ARClientsCountSource,
    *,
    identity: ARDeviceIdentity,
    fetch_data_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARClientsCount:
    """Count the online clients per node from the clients source."""

    macs = target_node_macs(source, identity)
    if not macs:
        return ARClientsCount()

    clients = await async_fetch_source(
        fetch_data_callback, ARClientsSourceUniversal
    )
    if not isinstance(clients, dict):
        return ARClientsCount()

    per_node: dict[MacAddress, int] = {}
    for client in clients.values():
        if client.online is not True or client.connection is None:
            continue
        node = client.connection.node
        if node is not None:
            per_node[node] = per_node.get(node, 0) + 1

    # Report every requested node, filling absent ones with zero
    return ARClientsCount(nodes={mac: per_node.get(mac, 0) for mac in macs})


ARCallReg.register_source(ARClientsCountSource, fetch_state=fetch_state)


__all__ = [
    "ARClientsCountSource",
    "ARClientsCountSourceUniversal",
    "fetch_state",
    "target_node_macs",
]
