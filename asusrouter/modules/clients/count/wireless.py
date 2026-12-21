"""Wireless clients count data source for AsusRouter."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.clients.count.source import target_node_macs
from asusrouter.modules.clients.models import ARClientsCount
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.endpoint.diagnostics import diag_request
from asusrouter.modules.source import ARTargetedSource
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.support.helpers import support_value
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_int
from asusrouter.tools.identifiers import MacAddress
from asusrouter.tools.types import ARCallbackType

# Diagnostics reply key: per-point client counts, oldest first
_KEY_COUNT = "count"


class ARClientsWirelessCountSource(ARTargetedSource):
    """Clients on the own WiFi radios of each node, from the diagnostics."""


# Universal instance - preferred (targets all nodes)
ARClientsWirelessCountSourceUniversal: ARClientsWirelessCountSource = (
    ARClientsWirelessCountSource()
)


async def _fetch_one(callback: ARCallbackType, mac: MacAddress) -> int | None:
    """Fetch the newest wireless client count for one node."""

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


async def fetch_state(
    callback: ARCallbackType,
    source: ARClientsWirelessCountSource,
    *,
    identity: ARDeviceIdentity,
    **kwargs: Any,
) -> ARClientsCount:
    """Fetch per-node wireless clients counts from the diagnostics."""

    # Only a known missing `conndiag` skips the CGI (a certain 404); unknown
    # support still tries it
    if support_value(identity.support, ARSupportType.DIAGNOSTICS) is False:
        return ARClientsCount()

    nodes: dict[MacAddress, int] = {}
    for mac in target_node_macs(source, identity):
        count = await _fetch_one(callback, mac)
        if count is not None:
            nodes[mac] = count
    return ARClientsCount(nodes=nodes)


ARCallReg.register_source(
    ARClientsWirelessCountSource, fetch_state=fetch_state
)


__all__ = [
    "ARClientsWirelessCountSource",
    "ARClientsWirelessCountSourceUniversal",
    "fetch_state",
]
