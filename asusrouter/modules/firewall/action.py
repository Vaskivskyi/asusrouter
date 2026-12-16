"""Firewall action for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from asusrouter.modules.action import ARAction
from asusrouter.modules.common.command import ARService
from asusrouter.modules.firewall.source import (
    KEY_FIREWALL,
    ARFirewallSourceUniversal,
)
from asusrouter.modules.nvram import async_expire_state, nvram_arguments
from asusrouter.modules.service.action import (
    ARServiceResult,
    async_run_service,
)
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.types import ARCallbackType


@dataclass(eq=False, repr=False, kw_only=True)
class ARFirewallAction(ARAction):
    """Turn the firewall on or off."""

    state: bool

    def _key(self) -> tuple[Any, ...]:
        """Key by the target state."""

        return (self.state,)


async def run_action(
    callback: ARCallbackType,
    action: ARFirewallAction,
    *,
    fetch_raw_callback: ARCallbackType | None = None,
    expire_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Apply the firewall toggle via `restart_firewall`."""

    result = await async_run_service(
        callback,
        ARService.FIREWALL_RESTART,
        arguments=nvram_arguments({KEY_FIREWALL: action.state}),
        fetch_raw_callback=fetch_raw_callback,
    )

    # Drop the now-stale cached switch so the next read refetches
    if result.success:
        await async_expire_state(
            expire_callback,
            ARFirewallSourceUniversal,
            items=KEY_FIREWALL,
        )

    return result


ARCallReg.register_action(ARFirewallAction, run_action=run_action)


__all__ = [
    "ARFirewallAction",
    "run_action",
]
