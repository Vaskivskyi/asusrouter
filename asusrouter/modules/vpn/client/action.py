"""VPN client action for AsusRouter."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from asusrouter.modules.action import ARAction
from asusrouter.modules.nvram import (
    ARNvramType,
    async_expire_state,
    async_fetch_values,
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
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity


# Read before a toggle: either backend rewrites one of them
_ITEMS = (ARNvramType.VPNC_CLIENTLIST, ARNvramType.VPN_CLIENT_EAS)


class ARVpnClientAction(ARAction):
    """Enable or disable a VPN client of a given protocol and unit."""

    def __init__(
        self, protocol: ARVpnProtocol, state: bool, *, unit: int = 1
    ) -> None:
        """Initialize the action with the target client and desired state.

        `unit` is the per-protocol client unit (WGC_* / VPN_CLIENT_* nvram
        index), the same value the read source reports as `UNIT`.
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

    # Fusion rewrites the clientlist; without it no safe push is possible
    if fetch_data_callback is None:
        return ARServiceResult(success=False)

    identity: ARDeviceIdentity | None = kwargs.get("identity")
    values = await async_fetch_values(fetch_data_callback, _ITEMS)
    clientlist = values.get(ARNvramType.VPNC_CLIENTLIST)
    payload: tuple[list[ARServiceInput], dict[str, Any]] | None
    if fusion.in_use(clientlist, identity):
        payload = fusion.build_toggle_payload(
            clientlist,
            action.protocol,
            action.unit,
            action.state,
            fusion.max_active(identity),
        )
    else:
        payload = classic.build_toggle_payload(
            action.protocol,
            action.unit,
            action.state,
            values.get(ARNvramType.VPN_CLIENT_EAS),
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
    if result.success:
        await async_expire_state(
            expire_callback,
            ARVpnClientSourceUniversal,
            items=_ITEMS,
        )

    return result


ARCallReg.register_action(ARVpnClientAction, run_action=run_action)


__all__ = [
    "ARVpnClientAction",
    "run_action",
]
