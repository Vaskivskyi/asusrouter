"""Clients data source for AsusRouter."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

from asusrouter.modules.clients.models import ARClient
from asusrouter.modules.clients.translate import (
    build_clients,
    link_macs,
    radio_macs,
    rule_types,
)
from asusrouter.modules.common.connection import ARConnectionType
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.endpoint.hooks import ARHook, hook_request
from asusrouter.modules.nvram import ARNvramType
from asusrouter.modules.source import ARDataSource
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.support.helpers import support_value
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.identifiers import MacAddress
from asusrouter.tools.types import ARCallbackType


class ARClientsSource(ARDataSource):
    """Clients data source for the connected router."""


# Universal instance - preferred
ARClientsSourceUniversal: ARClientsSource = ARClientsSource()

# The parental control MAC and type lists ride along, so each client gets
# its rule type without a request of its own
_HOOKS = (
    ARHook.CLIENTLIST,
    ARHook.CLIENTLIST_DATABASE,
    ARNvramType.PARENTAL_CONTROL_MAC,
    ARNvramType.PARENTAL_CONTROL_TYPE,
)
_REQUEST = hook_request(*_HOOKS)
# The clients on each radio, an AiMesh feature of the firmware
_REQUEST_RADIO = hook_request(*_HOOKS, ARHook.ALLCLIENTLIST)


# The connection duration of the device jitters between reads
_DURATION_JITTER = timedelta(seconds=10)

# The firmware checks every 5 minutes which MACs its bridge knows and marks
# them online. The bridge forgets a client 5 minutes after it left
_STALE_PERIOD = timedelta(minutes=6)


async def fetch_state(
    callback: ARCallbackType,
    source: ARClientsSource,
    *,
    identity: ARDeviceIdentity | None = None,
    **kwargs: Any,
) -> Any:
    """Fetch the raw client list hooks and the parental control rules."""

    no_aimesh = (
        identity is not None
        and support_value(identity.support, ARSupportType.AIMESH) is False
    )
    return await callback(
        endpoint=AREndpoint.FETCH_DATA,
        request=_REQUEST if no_aimesh else _REQUEST_RADIO,
    )


def _has_live_list(data: Any) -> bool:
    """Whether the reply carries the live client list."""

    return isinstance(data, dict) and isinstance(
        data.get(ARHook.CLIENTLIST), dict
    )


def _keep_since(client: ARClient, previous: ARClient) -> None:
    """Keep the start of a connection until its duration starts over."""

    new, old = client.connection, previous.connection
    if (
        new is not None
        and old is not None
        and new.duration is not None
        and old.duration is not None
        and new.duration > old.duration - _DURATION_JITTER
    ):
        new.connected_since = old.connected_since


def _is_stale(
    client: ARClient,
    previous: ARClient,
    data: dict[str, Any],
    listed: set[MacAddress],
    now: datetime,
) -> bool:
    """Whether a client that just left is online only by its bridge entry."""

    return (
        previous.offline_since is not None
        and now - previous.offline_since < _STALE_PERIOD
        and client.connection is not None
        and client.connection.type is ARConnectionType.WIRELESS
        # An empty list tells nothing
        and bool(listed)
        and listed.isdisjoint(link_macs(data, client.mac))
    )


def _merge_previous(
    result: dict[MacAddress, ARClient],
    previous: dict[MacAddress, ARClient],
    data: dict[str, Any],
) -> None:
    """Carry over what the earlier read knows of each client."""

    now = datetime.now(UTC)
    listed = radio_macs(data)
    for mac, old in previous.items():
        client = result.get(mac)
        if client is None:
            client = replace(
                old, online=False, reported=False, connection=None
            )
            result[mac] = client
        elif client.online and _is_stale(client, old, data, listed, now):
            client.online = False
            client.connection = None
        _keep_since(client, old)
        if not client.online:
            client.offline_since = now if old.online else old.offline_since


def translate_state(
    data: Any,
    *,
    identity: ARDeviceIdentity | None = None,
    previous: Any = None,
    **kwargs: Any,
) -> dict[MacAddress, ARClient]:
    """Build the client list, keeping vanished clients as offline.

    The history is the device's previous result, so every device keeps
    its own even though the source instance is shared.
    """

    # A reply without the live list is a failed read, not every client gone
    if isinstance(previous, dict) and not _has_live_list(data):
        return previous

    result = build_clients(data, identity)
    if isinstance(previous, dict):
        _merge_previous(result, previous, data)

    # After the merge, so a kept client loses a rule removed meanwhile
    rules = rule_types(data)
    for mac, client in result.items():
        client.parental_control = rules.get(mac)
    return result


ARCallReg.register_source(
    ARClientsSource, fetch_state=fetch_state, translate_state=translate_state
)
