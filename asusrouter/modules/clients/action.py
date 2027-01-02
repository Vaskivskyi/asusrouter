"""Clients action for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any
from urllib.parse import urlencode

from asusrouter.modules.action import ARAction
from asusrouter.modules.clients.models import ARClient
from asusrouter.modules.clients.source import ARClientsSourceUniversal
from asusrouter.modules.common.command import ARActionMode
from asusrouter.modules.common.status import STATUS_CODE_OK, read_status_code
from asusrouter.modules.endpoint import AREndpoint, build_push_request
from asusrouter.modules.service.action import ARServiceError, ARServiceResult
from asusrouter.modules.source import async_fetch_source
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.identifiers import MacAddress
from asusrouter.tools.poll import async_poll_until
from asusrouter.tools.types import ARCallbackType

_LOGGER = logging.getLogger(__name__)

_REMOVE_KEY = "delete_offline_client"


class ARClientsRescanAction(ARAction):
    """Rescan the network for clients."""


@dataclass(eq=False, repr=False, kw_only=True)
class ARClientRemoveAction(ARAction):
    """Remove an offline client from the device."""

    mac: MacAddress

    def _key(self) -> tuple[Any, ...]:
        """Key by the client."""

        return (self.mac,)


async def run_action(
    callback: ARCallbackType,
    action: ARClientsRescanAction,
    *,
    fetch_raw_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Ask the device to rescan its network for clients."""

    request = build_push_request(ARActionMode.CLIENT_LIST_UPDATE)
    # The device replies with an empty body, so only a failed post is known
    poster = fetch_raw_callback or callback
    reply = await poster(endpoint=AREndpoint.PUSH_DATA, request=request)
    return ARServiceResult(success=reply is not None)


async def _async_clients(
    fetch_data_callback: ARCallbackType | None,
) -> dict[MacAddress, ARClient] | None:
    """Read the clients, None when they cannot be read."""

    data = await async_fetch_source(
        fetch_data_callback, ARClientsSourceUniversal
    )
    if not isinstance(data, dict):
        return None
    # Without its live list the device shows every client as offline
    return data if any(client.online for client in data.values()) else None


async def run_remove_action(
    callback: ARCallbackType,
    action: ARClientRemoveAction,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    fetch_raw_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Remove an offline client, done once the device no longer lists it."""

    def gone(clients: dict[MacAddress, ARClient] | None) -> bool:
        """Check whether the device no longer lists the client."""

        if clients is None:
            return False
        client = clients.get(action.mac)
        return client is None or not client.reported

    clients = await _async_clients(fetch_data_callback)
    if clients is None:
        _LOGGER.debug("Clients could not be read; not removing any")
        return ARServiceResult(success=False)
    if gone(clients):
        return ARServiceResult(success=True)

    # The device removes an online client as well
    if clients[action.mac].online:
        _LOGGER.debug("An online client cannot be removed")
        return ARServiceResult(
            success=False, error=ARServiceError.CLIENT_ONLINE
        )

    poster = fetch_raw_callback or callback
    reply = await poster(
        endpoint=AREndpoint.CLIENT_REMOVE,
        request=urlencode({_REMOVE_KEY: action.mac.as_asus()}),
    )
    if read_status_code(reply) != STATUS_CODE_OK:
        return ARServiceResult(success=False)

    # The device holds a single removal, the next one could replace it
    left = await async_poll_until(
        _async_clients, gone, fetch_data_callback=fetch_data_callback
    )
    return ARServiceResult(success=left is not None)


ARCallReg.register_action(ARClientsRescanAction, run_action=run_action)
ARCallReg.register_action(ARClientRemoveAction, run_action=run_remove_action)


__all__ = [
    "ARClientRemoveAction",
    "ARClientsRescanAction",
    "run_action",
    "run_remove_action",
]
