"""SpeedTest history action for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any

from asusrouter.modules.action import ARAction
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.endpoint.hooks import ARHook, async_fetch_hook
from asusrouter.modules.nvram import async_expire_state
from asusrouter.modules.service.action import ARServiceResult
from asusrouter.modules.speedtest.history.source import (
    MAX_HISTORY,
    ARSpeedTestHistorySourceUniversal,
)
from asusrouter.modules.speedtest.models import (
    build_history_request,
    raw_result_id,
)
from asusrouter.modules.speedtest.support import speedtest_supported
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.types import ARCallbackType

_LOGGER = logging.getLogger(__name__)


@dataclass(eq=False, repr=False, kw_only=True)
class ARSpeedTestHistoryAction(ARAction):
    """Save a raw speedtest result to the stored history."""

    result: dict[str, Any]

    def _key(self) -> tuple[Any, ...]:
        """Key by the result id."""

        return (raw_result_id(self.result),)


async def run_action(
    callback: ARCallbackType,
    action: ARSpeedTestHistoryAction,
    *,
    fetch_raw_callback: ARCallbackType | None = None,
    expire_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Prepend the result to stored history, deduped by result id."""

    if not speedtest_supported(kwargs.get("identity")):
        return ARServiceResult(success=False)

    new_id = raw_result_id(action.result)
    if new_id is None:
        _LOGGER.debug("Result has no id; not saving to history")
        return ARServiceResult(success=False)

    current = await async_fetch_hook(callback, ARHook.OOKLA_SPEEDTEST_HISTORY)
    # An empty history is a list too, anything else is a failed read
    if not isinstance(current, list):
        _LOGGER.debug("History could not be read; not saving to history")
        return ARServiceResult(success=False)

    existing = [
        entry for entry in current if isinstance(entry, dict) and entry
    ]
    if any(raw_result_id(entry) == new_id for entry in existing):
        _LOGGER.debug("Result %s already in history; skipping write", new_id)
        return ARServiceResult(success=True)

    # Post raw: async_fetch returns None on failure, async_read hides it
    poster = fetch_raw_callback or callback
    data = await poster(
        endpoint=AREndpoint.WRITE_SPEEDTEST_HISTORY,
        request=build_history_request(
            [action.result, *existing][:MAX_HISTORY]
        ),
    )
    if data is None:
        return ARServiceResult(success=False)

    await async_expire_state(
        expire_callback, ARSpeedTestHistorySourceUniversal
    )
    return ARServiceResult(success=True)


ARCallReg.register_action(ARSpeedTestHistoryAction, run_action=run_action)


__all__ = [
    "ARSpeedTestHistoryAction",
    "run_action",
]
