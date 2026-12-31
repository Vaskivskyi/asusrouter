"""CSI actions for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from asusrouter.modules.action import ARAction
from asusrouter.modules.common.command import ARService
from asusrouter.modules.csi.models import ARCsiTarget
from asusrouter.modules.csi.source import CSI_REQUEST, ARCsiSourceUniversal
from asusrouter.modules.csi.targets import CSI_RADIOS
from asusrouter.modules.nvram import (
    ARNvramIndexSource,
    ARNvramIndexType,
    ARNvramType,
    async_expire_state,
    async_get_value,
    nvram_arguments,
)
from asusrouter.modules.service.action import (
    ARServiceResult,
    async_run_service,
)
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_str
from asusrouter.tools.identifiers import IpAddress
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity


@dataclass(eq=False, repr=False, kw_only=True)
class ARCsiStartAction(ARAction):
    """Send the CSI of a target to a receiver, replaces the last target."""

    target: ARCsiTarget
    host: IpAddress
    port: int

    def _key(self) -> tuple[Any, ...]:
        """Key by the target and the receiver."""

        return (self.target, self.host, self.port)


class ARCsiStopAction(ARAction):
    """Stop the CSI monitor."""


async def _async_run(
    callback: ARCallbackType,
    service: ARService,
    arguments: dict[ARNvramType | str, Any],
    *,
    fetch_raw_callback: ARCallbackType | None = None,
    expire_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Run a service of the monitor and drop the stale state."""

    result = await async_run_service(
        callback,
        service,
        arguments=nvram_arguments(arguments),
        fetch_raw_callback=fetch_raw_callback,
    )
    if result.success:
        await async_expire_state(
            expire_callback, ARCsiSourceUniversal, items=CSI_REQUEST
        )
    return result


async def run_start(
    callback: ARCallbackType,
    action: ARCsiStartAction,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    identity: ARDeviceIdentity | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Start the monitor on the radio of the target."""

    band = action.target.band
    unit = identity.wifi.get(band) if identity and identity.wifi else None
    if unit is None or band not in CSI_RADIOS:
        return ARServiceResult(success=False)

    interface = raw_to_str(
        await async_get_value(
            fetch_data_callback,
            ARNvramIndexSource(ARNvramIndexType.WL_IFNAME, unit),
        )
    )
    if interface is None:
        return ARServiceResult(success=False)

    return await _async_run(
        callback,
        ARService.CSI_START,
        {
            ARNvramType.CSI_ENABLE: True,
            ARNvramType.CSI_HOST: str(action.host),
            ARNvramType.CSI_INTERFACE: interface,
            ARNvramType.CSI_MAC: action.target.mac.as_asus(),
            ARNvramType.CSI_PORT: action.port,
            ARNvramType.CSI_RADIO: CSI_RADIOS[band],
        },
        **kwargs,
    )


async def run_stop(
    callback: ARCallbackType,
    action: ARCsiStopAction,
    **kwargs: Any,
) -> ARServiceResult:
    """Stop the monitor, the device keeps the last target."""

    return await _async_run(
        callback,
        ARService.CSI_STOP,
        {ARNvramType.CSI_ENABLE: False},
        **kwargs,
    )


ARCallReg.register_action(ARCsiStartAction, run_action=run_start)
ARCallReg.register_action(ARCsiStopAction, run_action=run_stop)


__all__ = [
    "ARCsiStartAction",
    "ARCsiStopAction",
    "run_start",
    "run_stop",
]
