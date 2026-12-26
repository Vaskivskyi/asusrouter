"""SpeedTest data source for AsusRouter."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from asusrouter.modules.action import async_start_run
from asusrouter.modules.endpoint.hooks import ARHook, async_fetch_hook
from asusrouter.modules.source import ARDataSource
from asusrouter.modules.speedtest.action import ARSpeedTestAction
from asusrouter.modules.speedtest.enums import (
    ARSpeedTestError,
    ARSpeedTestEventType,
)
from asusrouter.modules.speedtest.history import (
    ARSpeedTestHistoryAction,
    async_latest_for_server,
)
from asusrouter.modules.speedtest.models import (
    KEY_EVENT_TYPE,
    ARSpeedTestResult,
    ARSpeedTestTargetMixin,
    failed_run_events,
    raw_result_from_events,
    raw_result_id,
    result_from_events,
    result_server_id,
    stream_error_message,
    stream_has_error,
)
from asusrouter.modules.speedtest.quota import async_read_quota
from asusrouter.modules.speedtest.support import speedtest_supported
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.poll import async_poll_until
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    pass

_LOGGER = logging.getLogger(__name__)


class ARSpeedTestSource(ARSpeedTestTargetMixin, ARDataSource):
    """AsusRouter speedtest data source."""


# Universal instance (auto server, WAN) - preferred for a default run
ARSpeedTestSourceUniversal: ARSpeedTestSource = ARSpeedTestSource()


# Fetch

# Wait out a run before reading; the WebUI caps a test at 120s
_POLL_INTERVAL = 2.0
_POLL_ATTEMPTS = 90


async def _async_fetch_events(callback: ARCallbackType) -> Any:
    """Fetch the raw Ookla result stream."""

    return await async_fetch_hook(callback, ARHook.OOKLA_SPEEDTEST_RESULT)


def _result_id(events: Any) -> str | None:
    """Return the id of the final result row, or None if there is none yet."""

    result_id: str | None = raw_result_id(raw_result_from_events(events))
    return result_id


def _log_stream(events: Any) -> None:
    """Log the stream length and the last typed row, for live diagnosis."""

    # Skip the stream walk entirely when debug logging is off
    if not _LOGGER.isEnabledFor(logging.DEBUG):
        return

    if not isinstance(events, list):
        # Do not dump the payload - its contents are unknown and may be
        # sensitive; the type alone is enough to diagnose
        _LOGGER.debug(
            "Speedtest stream: not a list (type=%s)", type(events).__name__
        )
        return

    last_type: Any = None
    for row in reversed(events):
        if isinstance(row, dict) and row.get(KEY_EVENT_TYPE):
            last_type = row.get(KEY_EVENT_TYPE)
            break

    _LOGGER.debug(
        "Speedtest stream: %d items, last type=%s, result id=%s",
        len(events),
        last_type,
        _result_id(events),
    )


async def _async_wait_result(
    callback: ARCallbackType, prior_id: str | None
) -> Any:
    """Poll the result stream until a fresh completed result appears."""

    async def _probe(**kwargs: Any) -> Any:
        events = await _async_fetch_events(callback)
        _log_stream(events)
        return events

    def _ready(events: Any) -> bool:
        # Stop early on a terminal error (bad server, disconnect)
        if stream_has_error(events):
            return True
        rid = _result_id(events)
        return rid is not None and rid != prior_id

    return await async_poll_until(
        _probe,
        _ready,
        interval=_POLL_INTERVAL,
        attempts=_POLL_ATTEMPTS,
    )


async def _async_bare_read(
    callback: ARCallbackType, source: ARSpeedTestSource
) -> Any:
    """Read the last result."""

    events = await _async_fetch_events(callback)
    if source.server_id is None:
        return events

    last = raw_result_from_events(events)
    if last is not None and result_server_id(last) == source.server_id:
        return events

    # The last run was for another server; fall back to stored history.
    # Stored rows may lack the event type, so mark it as the result row
    stored = await async_latest_for_server(callback, source.server_id)
    if stored is None:
        return None
    return [{**stored, KEY_EVENT_TYPE: ARSpeedTestEventType.RESULT.value}]


async def _async_refresh_result(
    callback: ARCallbackType,
    source: ARSpeedTestSource,
    run_action_callback: ARCallbackType | None,
    save: bool,
) -> Any:
    """Run a fresh test against the source's server/interface and read it."""

    if run_action_callback is None:
        return {}
    action = ARSpeedTestAction(server_id=source.server_id, iface=source.iface)
    # The WebUI does not start a run without quota either
    if (await async_read_quota(callback)).exceeded:
        _LOGGER.debug("Speedtest quota exceeded; run not started")
        return failed_run_events(ARSpeedTestError.QUOTA_EXCEEDED.value)
    # Note the current result id, so a stale read is not taken as ours
    prior_id = _result_id(await _async_fetch_events(callback))
    if not await async_start_run(run_action_callback, action):
        return {}
    events = await _async_wait_result(callback, prior_id)
    if events is None:
        _LOGGER.debug("Speedtest run did not finish; dropping result")
        return {}
    if stream_has_error(events):
        message = stream_error_message(events)
        _LOGGER.debug("Speedtest run failed: %s", message or "unknown error")
        # Only the error, so an old result row is not taken as ours
        return failed_run_events(message)
    # Persist the fresh run to history, if asked
    raw = raw_result_from_events(events)
    if (
        save
        and raw is not None
        and not await run_action_callback(ARSpeedTestHistoryAction(result=raw))
    ):
        _LOGGER.debug("Speedtest result not saved to history")
    return events


async def fetch_state(
    callback: ARCallbackType,
    source: ARSpeedTestSource,
    *,
    run_action_callback: ARCallbackType | None = None,
    refresh: bool = False,
    save: bool = False,
    **kwargs: Any,
) -> Any:
    """Fetch the last speedtest result."""

    if not speedtest_supported(kwargs.get("identity")):
        return {}

    if refresh:
        return await _async_refresh_result(
            callback, source, run_action_callback, save
        )

    result = await _async_bare_read(callback, source)
    return result if result is not None else {}


def translate_state(data: Any, **kwargs: Any) -> ARSpeedTestResult:
    """Translate the raw result stream into the final result."""

    # No run to report reads as an empty result, never None
    result = result_from_events(data)
    return result if result is not None else ARSpeedTestResult()


# Registration

ARCallReg.register_source(
    ARSpeedTestSource, fetch_state=fetch_state, translate_state=translate_state
)


__all__ = [
    "ARSpeedTestSource",
    "ARSpeedTestSourceUniversal",
    "fetch_state",
    "translate_state",
]
