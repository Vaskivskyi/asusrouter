"""SpeedTest history data source for AsusRouter."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from asusrouter.modules.endpoint.hooks import ARHook, async_fetch_hook
from asusrouter.modules.source import ARDataSource
from asusrouter.modules.speedtest.models import (
    ARSpeedTestResult,
    history_from_list,
    result_server_id,
)
from asusrouter.modules.speedtest.support import speedtest_supported
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity

# The WebUI trims stored history to the newest entries
MAX_HISTORY = 50


class ARSpeedTestHistorySource(ARDataSource):
    """AsusRouter speedtest history data source."""


# Universal instance - preferred
ARSpeedTestHistorySourceUniversal: ARSpeedTestHistorySource = (
    ARSpeedTestHistorySource()
)


async def fetch_state(
    callback: ARCallbackType,
    source: ARSpeedTestHistorySource,
    *,
    identity: ARDeviceIdentity | None = None,
    **kwargs: Any,
) -> Any:
    """Fetch the raw speedtest history."""

    if not speedtest_supported(identity):
        return {}

    history = await async_fetch_hook(callback, ARHook.OOKLA_SPEEDTEST_HISTORY)
    return history if history is not None else {}


def translate_state(data: Any, **kwargs: Any) -> list[ARSpeedTestResult]:
    """Translate the raw history into results."""

    return history_from_list(data)


async def async_latest_for_server(
    callback: ARCallbackType, server_id: str
) -> dict[str, Any] | None:
    """Return the newest stored raw result run against the given server."""

    current = await async_fetch_hook(callback, ARHook.OOKLA_SPEEDTEST_HISTORY)
    if not isinstance(current, list):
        return None
    # History is newest-first, so the first match is the latest run
    for entry in current:
        if isinstance(entry, dict) and result_server_id(entry) == server_id:
            return entry
    return None


ARCallReg.register_source(
    ARSpeedTestHistorySource,
    fetch_state=fetch_state,
    translate_state=translate_state,
)


__all__ = [
    "MAX_HISTORY",
    "ARSpeedTestHistorySource",
    "ARSpeedTestHistorySourceUniversal",
    "async_latest_for_server",
    "fetch_state",
    "translate_state",
]
