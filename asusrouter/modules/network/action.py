"""Network action for AsusRouter."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.action import ARAction
from asusrouter.modules.network import legacy, sdn
from asusrouter.modules.network.enums import ARNetworkBackend
from asusrouter.modules.network.handle import ARNetworkHandle
from asusrouter.modules.network.source import ARNetworkSourceUniversal
from asusrouter.modules.nvram import (
    ARNvramType,
    async_expire_values,
    async_get_value,
)
from asusrouter.modules.service.action import (
    ARServiceInput,
    ARServiceResult,
    async_run_service,
)
from asusrouter.modules.wifi.source import ARWiFiSourceUniversal
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.types import ARCallbackType


class ARNetworkAction(ARAction):
    """Enable or disable a network profile."""

    def __init__(self, handle: ARNetworkHandle, state: bool) -> None:
        """Initialize the action with the target profile and desired state."""

        super().__init__()

        self.handle = handle
        self.state = state

    def _key(self) -> tuple[Any, ...]:
        """Key by the target profile and desired state."""

        return (self.handle, self.state)


async def _build_payload(
    fetch_data_callback: ARCallbackType | None,
    handle: ARNetworkHandle,
    state: bool,
) -> tuple[list[ARServiceInput], dict[str, Any]] | None:
    """Build the `(services, arguments)` for the backend, or None."""

    if handle.backend is ARNetworkBackend.SDN:
        raw_sdn_rl = await async_get_value(
            fetch_data_callback, ARNvramType.SDN_RL
        )
        if raw_sdn_rl is None:
            return None
        return sdn.build_toggle_payload(raw_sdn_rl, handle, state)

    return legacy.build_toggle_payload(handle, state)


async def run_action(
    callback: ARCallbackType,
    action: ARNetworkAction,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    fetch_raw_callback: ARCallbackType | None = None,
    expire_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Toggle the action's network on its backend."""

    payload = await _build_payload(
        fetch_data_callback, action.handle, action.state
    )
    if payload is None:
        return ARServiceResult(success=False)

    services, arguments = payload
    result = await async_run_service(
        callback,
        services,
        arguments=arguments,
        fetch_raw_callback=fetch_raw_callback,
    )

    # Drop the now-stale networks and the nvram behind them; a main network
    # toggles the radio, so the wifi source goes stale too
    if result.success and expire_callback is not None:
        backend = (
            sdn if action.handle.backend is ARNetworkBackend.SDN else legacy
        )
        await expire_callback(ARNetworkSourceUniversal)
        await expire_callback(ARWiFiSourceUniversal)
        await async_expire_values(
            expire_callback, backend.toggled_items(action.handle)
        )

    return result


ARCallReg.register_action(ARNetworkAction, run_action=run_action)


__all__ = [
    "ARNetworkAction",
    "run_action",
]
