"""Network action for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from asusrouter.modules.action import ARAction
from asusrouter.modules.network import legacy, sdn
from asusrouter.modules.network.enums import ARNetworkBackend
from asusrouter.modules.network.handle import ARNetworkHandle
from asusrouter.modules.network.source import ARNetworkSourceUniversal
from asusrouter.modules.nvram import (
    ARNvramType,
    async_expire_state,
    async_get_value,
)
from asusrouter.modules.service.action import (
    ARServiceInput,
    ARServiceResult,
    async_run_service,
)
from asusrouter.modules.source import ARDataSource
from asusrouter.modules.wifi.source import ARWiFiSourceUniversal
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.types import ARCallbackType


@dataclass(eq=False, repr=False, kw_only=True)
class ARNetworkAction(ARAction):
    """Change the settings of a network profile.

    Every setting given is applied, all in one request.
    """

    handle: ARNetworkHandle
    state: bool | None = None
    hidden: bool | None = None

    def _key(self) -> tuple[Any, ...]:
        """Key by the target profile and the settings."""

        return (self.handle, self.state, self.hidden)


async def _build_payload(
    fetch_data_callback: ARCallbackType | None,
    action: ARNetworkAction,
) -> tuple[list[ARServiceInput], dict[str, Any], list[Any]] | None:
    """Build the `(services, arguments, items)` of the settings, or None."""

    handle = action.handle
    is_sdn = handle.backend is ARNetworkBackend.SDN
    backend = sdn if is_sdn else legacy
    parts: list[tuple[list[ARServiceInput], dict[str, Any], list[Any]]] = []

    if action.state is not None:
        toggle: tuple[list[ARServiceInput], dict[str, Any]] | None
        if is_sdn:
            raw_sdn_rl = await async_get_value(
                fetch_data_callback, ARNvramType.SDN_RL
            )
            if raw_sdn_rl is None:
                return None
            toggle = sdn.build_toggle_payload(raw_sdn_rl, handle, action.state)
        else:
            toggle = legacy.build_toggle_payload(handle, action.state)
        if toggle is None:
            return None
        parts.append((*toggle, backend.toggled_items(handle)))

    if action.hidden is not None:
        parts.append(
            (
                *backend.build_hidden_payload(handle, action.hidden),
                backend.hidden_items(handle),
            )
        )

    if not parts:
        return None

    # One request: services in order without repeats, arguments merged
    services = list(
        dict.fromkeys(service for part in parts for service in part[0])
    )
    arguments = {
        key: value for part in parts for key, value in part[1].items()
    }
    items = [item for part in parts for item in part[2]]
    return services, arguments, items


async def run_action(
    callback: ARCallbackType,
    action: ARNetworkAction,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    fetch_raw_callback: ARCallbackType | None = None,
    expire_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Apply the action's settings to its network on its backend."""

    payload = await _build_payload(fetch_data_callback, action)
    if payload is None:
        return ARServiceResult(success=False)

    services, arguments, items = payload
    result = await async_run_service(
        callback,
        services,
        arguments=arguments,
        fetch_raw_callback=fetch_raw_callback,
    )

    # Drop the now-stale networks and the nvram behind them; a main network
    # toggles the radio, so the wifi source goes stale too
    if result.success:
        sources: list[ARDataSource] = [ARNetworkSourceUniversal]
        if action.state is not None:
            sources.append(ARWiFiSourceUniversal)
        await async_expire_state(expire_callback, *sources, items=items)

    return result


ARCallReg.register_action(ARNetworkAction, run_action=run_action)


__all__ = [
    "ARNetworkAction",
    "run_action",
]
