"""Clients action for AsusRouter."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.action import ARAction
from asusrouter.modules.common.command import ARActionMode
from asusrouter.modules.endpoint import AREndpoint, build_push_request
from asusrouter.modules.service.action import ARServiceResult
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.types import ARCallbackType


class ARClientsRescanAction(ARAction):
    """Rescan the network for clients."""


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


ARCallReg.register_action(ARClientsRescanAction, run_action=run_action)


__all__ = [
    "ARClientsRescanAction",
    "run_action",
]
