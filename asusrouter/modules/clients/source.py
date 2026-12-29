"""Clients data source for AsusRouter."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from typing import Any

from asusrouter.modules.clients.models import ARClient
from asusrouter.modules.clients.translate import build_clients, rule_types
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.endpoint.hooks import ARHook, hook_request
from asusrouter.modules.nvram import ARNvramType
from asusrouter.modules.source import ARDataSource
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.identifiers import MacAddress
from asusrouter.tools.types import ARCallbackType


class ARClientsSource(ARDataSource):
    """Clients data source for the connected router."""


# Universal instance - preferred
ARClientsSourceUniversal: ARClientsSource = ARClientsSource()

# The parental control MAC and type lists ride along, so each client gets
# its rule type without a request of its own
_REQUEST = hook_request(
    ARHook.CLIENTLIST,
    ARHook.CLIENTLIST_DATABASE,
    ARNvramType.PARENTAL_CONTROL_MAC,
    ARNvramType.PARENTAL_CONTROL_TYPE,
)


# The connection duration of the device jitters between reads
_DURATION_JITTER = timedelta(seconds=10)


async def fetch_state(
    callback: ARCallbackType,
    source: ARClientsSource,
    **kwargs: Any,
) -> Any:
    """Fetch the raw client list hooks and the parental control rules."""

    return await callback(endpoint=AREndpoint.FETCH_DATA, request=_REQUEST)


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
        for mac, client in previous.items():
            if mac in result:
                _keep_since(result[mac], client)
            else:
                result[mac] = replace(
                    client, online=False, reported=False, connection=None
                )

    # After the merge, so a kept client loses a rule removed meanwhile
    rules = rule_types(data)
    for mac, client in result.items():
        client.parental_control = rules.get(mac)
    return result


ARCallReg.register_source(
    ARClientsSource, fetch_state=fetch_state, translate_state=translate_state
)
