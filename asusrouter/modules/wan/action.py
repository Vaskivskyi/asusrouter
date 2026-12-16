"""WAN action for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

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
from asusrouter.modules.wan.source import WAN_UNITS, ARWanSourceUniversal
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.types import ARCallbackType


@dataclass(eq=False, repr=False, kw_only=True)
class ARWanAction(ARAction):
    """Turn a WAN unit on or off."""

    unit: int
    state: bool

    def _key(self) -> tuple[Any, ...]:
        """Key by the unit and the target state."""

        return (self.unit, self.state)


async def run_action(
    callback: ARCallbackType,
    action: ARWanAction,
    *,
    fetch_raw_callback: ARCallbackType | None = None,
    expire_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Apply the WAN toggle via `restart_wan_if`, as the WAN page does."""

    # An unknown unit would only create a stray nvram value
    if action.unit not in WAN_UNITS:
        return ARServiceResult(success=False)

    result = await async_run_service(
        callback,
        service_with_arg(ARService.WAN_INTERFACE_RESTART, action.unit),
        arguments=nvram_arguments(
            {
                ARNvramType.WAN_ENABLE: action.state,
                ARNvramType.WAN_UNIT: action.unit,
            }
        ),
        fetch_raw_callback=fetch_raw_callback,
    )

    # Drop the now-stale cached WAN so the next read refetches
    if result.success:
        await async_expire_state(
            expire_callback,
            ARWanSourceUniversal,
            items=(
                ARNvramIndexSource(ARNvramIndexType.WAN_ENABLE, action.unit),
                ARNvramType.WAN_UNIT,
            ),
        )

    return result


ARCallReg.register_action(ARWanAction, run_action=run_action)


__all__ = [
    "ARWanAction",
    "run_action",
]
