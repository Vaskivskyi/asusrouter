"""WAN action for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import TYPE_CHECKING, Any

from asusrouter.modules.action import ARAction
from asusrouter.modules.common.command import ARService
from asusrouter.modules.nvram import (
    ARNvramIndexSource,
    ARNvramIndexType,
    ARNvramType,
    async_expire_state,
    nvram_arguments,
)
from asusrouter.modules.service.action import (
    ARServiceResult,
    async_run_service,
    service_with_arg,
)
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.support.helpers import support_capability
from asusrouter.modules.wan.enums import ARWANCapability, ARWanCommand
from asusrouter.modules.wan.source import WAN_UNITS, ARWanSourceUniversal
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity

_LOGGER = logging.getLogger(__name__)

# Target enable state each switching command writes
_ENABLE_STATES: dict[ARWanCommand, bool] = {
    ARWanCommand.DISABLE: False,
    ARWanCommand.ENABLE: True,
}


@dataclass(eq=False, repr=False, kw_only=True)
class ARWanAction(ARAction):
    """Turn a WAN unit on or off, or restart it."""

    unit: int
    command: ARWanCommand

    def _key(self) -> tuple[Any, ...]:
        """Key by the unit and the command."""

        return (self.unit, self.command)


@dataclass(eq=False, repr=False, kw_only=True)
class ARWanRealIpAction(ARAction):
    """Check the public IP of the WAN, as the firmware picks the units."""

    def _key(self) -> tuple[Any, ...]:
        """All checks are equal."""

        return ()


async def run_action(
    callback: ARCallbackType,
    action: ARWanAction,
    *,
    fetch_raw_callback: ARCallbackType | None = None,
    expire_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Run the command via `restart_wan_if`, as the WAN page does."""

    # An unknown unit would only create a stray nvram value
    if action.unit not in WAN_UNITS:
        return ARServiceResult(success=False)

    arguments: dict[str, Any] | None = None
    items: tuple[ARNvramIndexSource | ARNvramType, ...] = ()
    if (state := _ENABLE_STATES.get(action.command)) is not None:
        arguments = nvram_arguments(
            {
                ARNvramType.WAN_ENABLE: state,
                ARNvramType.WAN_UNIT: action.unit,
            }
        )
        items = (
            ARNvramIndexSource(ARNvramIndexType.WAN_ENABLE, action.unit),
            ARNvramType.WAN_UNIT,
        )
    elif action.command is not ARWanCommand.RESTART:
        return ARServiceResult(success=False)

    result = await async_run_service(
        callback,
        service_with_arg(ARService.WAN_INTERFACE_RESTART, action.unit),
        arguments=arguments,
        fetch_raw_callback=fetch_raw_callback,
    )

    # Drop the now-stale cached WAN so the next read refetches
    if result.success:
        await async_expire_state(
            expire_callback, ARWanSourceUniversal, items=items
        )

    return result


def real_ip_supported(identity: ARDeviceIdentity | None) -> bool:
    """Check whether the device can check its public IP."""

    return identity is not None and bool(
        support_capability(
            identity.support,
            ARSupportType.WAN_CAPABILITIES,
            ARWANCapability.REAL_IP,
        )
    )


async def run_real_ip_action(
    callback: ARCallbackType,
    action: ARWanRealIpAction,
    *,
    fetch_raw_callback: ARCallbackType | None = None,
    expire_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Run the public IP check; FW checks the primary or every LB unit."""

    if not real_ip_supported(kwargs.get("identity")):
        _LOGGER.debug("Public IP check is not supported")
        return ARServiceResult(success=False)

    # FW parses the unit but ignores it on start
    result = await async_run_service(
        callback,
        service_with_arg(ARService.WAN_REAL_IP_START, WAN_UNITS[0]),
        fetch_raw_callback=fetch_raw_callback,
    )

    if result.success:
        await async_expire_state(
            expire_callback,
            ARWanSourceUniversal,
            items=tuple(
                ARNvramIndexSource(index_type, unit)
                for unit in WAN_UNITS
                for index_type in (
                    ARNvramIndexType.WAN_REALIP,
                    ARNvramIndexType.WAN_REALIP_STATE,
                )
            ),
        )

    return result


ARCallReg.register_action(ARWanAction, run_action=run_action)
ARCallReg.register_action(ARWanRealIpAction, run_action=run_real_ip_action)


__all__ = [
    "ARWanAction",
    "ARWanRealIpAction",
    "real_ip_supported",
    "run_action",
    "run_real_ip_action",
]
