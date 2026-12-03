"""VPN client action for AsusRouter."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.action import ARAction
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
from asusrouter.modules.vpn.client import classic, fusion
from asusrouter.modules.vpn.client.source import ARVpnClientSourceUniversal
from asusrouter.modules.vpn.enums import ARVpnProtocol
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_str
from asusrouter.tools.types import ARCallbackType


class ARVpnClientAction(ARAction):
    """Enable or disable a VPN client of a given protocol and unit."""

    def __init__(
        self, protocol: ARVpnProtocol, state: bool, *, unit: int = 1
    ) -> None:
        """Initialize the action with the target client and desired state.

        `unit` is the per-protocol client unit (`wgc{unit}` / `vpn_client
        {unit}`), the same value the read source reports as `UNIT`.
        """

        super().__init__()

        self.protocol = protocol
        self.state = state
        self.unit = unit

    def _key(self) -> tuple[Any, ...]:
        """Key by the target protocol, unit and desired state."""

        return (self.protocol, self.unit, self.state)


async def run_action(
    callback: ARCallbackType,
    action: ARVpnClientAction,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    fetch_raw_callback: ARCallbackType | None = None,
    expire_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Toggle the action's VPN client on whichever backend the device uses."""

    # The clientlist decides the backend; without it no safe push is possible
    if fetch_data_callback is None:
        return ARServiceResult(success=False)

    # A None clientlist means a non-Fusion device
    clientlist = raw_to_str(
        await async_get_value(fetch_data_callback, ARNvramType.VPNC_CLIENTLIST)
    )
    payload: tuple[list[ARServiceInput], dict[str, Any]] | None
    if clientlist is not None:
        payload = fusion.build_toggle_payload(
            clientlist, action.protocol, action.unit, action.state
        )
    else:
        payload = classic.build_toggle_payload(
            action.protocol, action.unit, action.state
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

    # Drop the now-stale cached clients and the clientlist read above
    if result.success and expire_callback is not None:
        await expire_callback(ARVpnClientSourceUniversal)
        await async_expire_values(expire_callback, ARNvramType.VPNC_CLIENTLIST)

    return result


ARCallReg.register_action(ARVpnClientAction, run_action=run_action)


__all__ = [
    "ARVpnClientAction",
    "run_action",
]
