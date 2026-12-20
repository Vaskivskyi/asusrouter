"""SpeedTest history module for AsusRouter."""

from __future__ import annotations

from asusrouter.modules.speedtest.history.action import (
    ARSpeedTestHistoryAction,
    run_action,
)
from asusrouter.modules.speedtest.history.source import (
    MAX_HISTORY,
    ARSpeedTestHistorySource,
    ARSpeedTestHistorySourceUniversal,
    async_latest_for_server,
    fetch_state,
    translate_state,
)

__all__ = [
    "MAX_HISTORY",
    "ARSpeedTestHistoryAction",
    "ARSpeedTestHistorySource",
    "ARSpeedTestHistorySourceUniversal",
    "async_latest_for_server",
    "fetch_state",
    "run_action",
    "translate_state",
]
