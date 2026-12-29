"""Tests for the speedtest source."""

from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import AsyncMock, patch

import pytest

from asusrouter.modules.action import _RUN_START_DELAY
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.endpoint.hooks import ARHook
from asusrouter.modules.speedtest import (
    ARSpeedTestAction,
    ARSpeedTestError,
    ARSpeedTestHistoryAction,
    ARSpeedTestResult,
    ARSpeedTestSource,
    ARSpeedTestSourceUniversal,
    fetch_state,
    translate_state,
)
from asusrouter.modules.speedtest.source import _log_stream
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.registry import ARCallableRegistry as ARCallReg
from tests.helpers import make_identity


def _identity(*, speedtest: bool = True) -> ARDeviceIdentity:
    """Build an identity with the SpeedTest support flag set."""

    return make_identity(support={ARSupportType.SPEEDTEST: speedtest})


_IDENTITY = _identity()

_HOOK = ARHook.OOKLA_SPEEDTEST_RESULT.value
_EVENTS = [{"type": "result", "result": {"id": "abc"}}, {}]


def _events(result_id: str) -> list[dict]:
    """Build a result stream ending in a result row with the given id."""

    return [{"type": "result", "result": {"id": result_id}}, {}]


def _reply(result_id: str) -> dict:
    """Build a hook reply wrapping a result stream."""

    return {_HOOK: _events(result_id)}


# Reply of a firmware without the quota
_NO_QUOTA: dict = {}

_HISTORY_HOOK = ARHook.OOKLA_SPEEDTEST_HISTORY.value


def _events_srv(result_id: str, server_id: int) -> list[dict]:
    """Build a result stream whose final row is run against a server."""

    return [
        {
            "type": "result",
            "result": {"id": result_id},
            "server": {"id": server_id},
        },
        {},
    ]


class TestSource:
    """Tests for the speedtest source."""

    def test_bare_equal_by_type(self) -> None:
        """A bare source equals the universal auto instance."""

        assert ARSpeedTestSource() == ARSpeedTestSourceUniversal
        assert hash(ARSpeedTestSource()) == hash(ARSpeedTestSourceUniversal)

    def test_not_equal_other_type(self) -> None:
        """Comparison against a non-source is not equal."""

        assert ARSpeedTestSource() != object()

    def test_registered(self) -> None:
        """Any source instance resolves to the module fetch_state callable."""

        assert (
            ARCallReg.get_callable(
                ARSpeedTestSource(server_id=54112), "fetch_state"
            )
            is fetch_state
        )


class TestGetState:
    """Tests for fetch_state."""

    @pytest.fixture(autouse=True)
    def mock_sleep(self) -> Iterator[AsyncMock]:
        """Skip the real run-start delay during tests."""

        with patch(
            "asusrouter.modules.action.asyncio.sleep", AsyncMock()
        ) as sleep:
            yield sleep

    async def test_default_reads_result(self) -> None:
        """Without refresh the last result is read, no run triggered."""

        callback = AsyncMock(return_value={_HOOK: _EVENTS})
        result = await fetch_state(
            callback, ARSpeedTestSourceUniversal, identity=_IDENTITY
        )

        assert result == _EVENTS
        call = callback.await_args.kwargs
        assert call["endpoint"] == AREndpoint.FETCH_DATA

    async def test_extract_non_dict(self) -> None:
        """A non-dict hook reply yields no data."""

        callback = AsyncMock(return_value=None)
        result = await fetch_state(
            callback, ARSpeedTestSourceUniversal, identity=_IDENTITY
        )

        assert result == {}

    async def test_unsupported_skips_fetch(self) -> None:
        """Without SpeedTest support nothing is fetched."""

        callback = AsyncMock()
        result = await fetch_state(
            callback,
            ARSpeedTestSourceUniversal,
            identity=_identity(speedtest=False),
        )

        assert result == {}
        callback.assert_not_awaited()

    async def test_bound_source_uses_matching_last_run(self) -> None:
        """A bound source keeps the last run when it is for its server."""

        events = _events_srv("r", 54112)
        callback = AsyncMock(return_value={_HOOK: events})

        result = await fetch_state(
            callback, ARSpeedTestSource(server_id=54112), identity=_IDENTITY
        )

        assert result == events

    async def test_bound_source_falls_back_to_history(self) -> None:
        """A last run for another server falls back to stored history."""

        entry = {
            "type": "result",
            "server": {"id": 54112},
            "result": {"id": "h"},
        }
        callback = AsyncMock(
            side_effect=[
                {_HOOK: _events_srv("r", 23314)},  # last run, wrong server
                {_HISTORY_HOOK: [entry]},  # stored run for our server
            ]
        )

        result = await fetch_state(
            callback, ARSpeedTestSource(server_id=54112), identity=_IDENTITY
        )

        assert result == [entry]

    async def test_bound_source_untyped_history_row(self) -> None:
        """A stored row without an event type still reads as the result."""

        entry = {"server": {"id": 54112}, "result": {"id": "h"}}
        callback = AsyncMock(
            side_effect=[
                {_HOOK: _events_srv("r", 23314)},
                {_HISTORY_HOOK: [entry]},
            ]
        )

        result = await fetch_state(
            callback, ARSpeedTestSource(server_id=54112), identity=_IDENTITY
        )

        assert translate_state(result).result_id == "h"

    async def test_bound_source_no_data(self) -> None:
        """No matching last run and no history yields no data."""

        callback = AsyncMock(
            side_effect=[
                {_HOOK: _events_srv("r", 23314)},
                {_HISTORY_HOOK: []},
            ]
        )

        result = await fetch_state(
            callback, ARSpeedTestSource(server_id=54112), identity=_IDENTITY
        )

        assert result == {}

    async def test_refresh_missing_run_callback(self) -> None:
        """Refresh without a run-action callback fetches nothing."""

        callback = AsyncMock()
        result = await fetch_state(
            callback,
            ARSpeedTestSourceUniversal,
            refresh=True,
            identity=_IDENTITY,
        )

        assert result == {}
        callback.assert_not_awaited()

    async def test_refresh_run_not_started(self) -> None:
        """A run that fails to start drops the result without polling."""

        # The quota and prior-id reads happen first, then the failed trigger
        callback = AsyncMock(return_value=_reply("old"))
        result = await fetch_state(
            callback,
            ARSpeedTestSourceUniversal,
            identity=_IDENTITY,
            run_action_callback=AsyncMock(return_value=False),
            refresh=True,
        )

        assert result == {}
        assert callback.await_count == 2

    async def test_refresh_times_out(self) -> None:
        """A run whose result never turns fresh drops the result."""

        # Every read returns the same old result, so it never looks fresh
        callback = AsyncMock(return_value=_reply("old"))
        with patch("asusrouter.tools.poll.asyncio.sleep", AsyncMock()):
            result = await fetch_state(
                callback,
                ARSpeedTestSourceUniversal,
                identity=_IDENTITY,
                run_action_callback=AsyncMock(return_value=True),
                refresh=True,
            )

        assert result == {}

    async def test_refresh_ignores_stale_then_reads_fresh(self) -> None:
        """A lingering old result is skipped until a fresh id appears."""

        fresh = _events("new")
        # prior read (old), first poll still old, then the fresh result
        callback = AsyncMock(
            side_effect=[
                _NO_QUOTA,
                _reply("old"),
                _reply("old"),
                {_HOOK: fresh},
            ]
        )
        run_action_callback = AsyncMock(return_value=True)

        with patch("asusrouter.tools.poll.asyncio.sleep", AsyncMock()):
            result = await fetch_state(
                callback,
                ARSpeedTestSourceUniversal,
                identity=_IDENTITY,
                run_action_callback=run_action_callback,
                refresh=True,
            )

        assert result == fresh
        run_action_callback.assert_awaited_once_with(ARSpeedTestAction())

    async def test_refresh_runs_then_reads(
        self, mock_sleep: AsyncMock
    ) -> None:
        """A refresh triggers the run, waits, then reads the fresh result."""

        fresh = _events("new")
        callback = AsyncMock(
            side_effect=[_NO_QUOTA, _reply("old"), {_HOOK: fresh}]
        )
        run_action_callback = AsyncMock(return_value=True)

        result = await fetch_state(
            callback,
            ARSpeedTestSourceUniversal,
            identity=_IDENTITY,
            run_action_callback=run_action_callback,
            refresh=True,
        )

        assert result == fresh
        run_action_callback.assert_awaited_once_with(ARSpeedTestAction())
        mock_sleep.assert_awaited_once_with(_RUN_START_DELAY)

    async def test_refresh_uses_source_server(self) -> None:
        """The source's bound server/interface drive the run action."""

        fresh = _events("new")
        callback = AsyncMock(
            side_effect=[_NO_QUOTA, _reply("old"), {_HOOK: fresh}]
        )
        run_action_callback = AsyncMock(return_value=True)

        await fetch_state(
            callback,
            ARSpeedTestSource(server_id=54112, iface="tun11"),
            identity=_IDENTITY,
            run_action_callback=run_action_callback,
            refresh=True,
        )

        action = run_action_callback.await_args.args[0]
        assert action.server_id == "54112"
        assert action.iface == "tun11"

    async def test_refresh_aborts_on_error(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """An errored run aborts instead of polling to timeout."""

        error_stream = {
            _HOOK: [
                {
                    "type": "log",
                    "message": "No servers defined",
                    "level": "error",
                },
                *_events("old"),
            ]
        }
        # prior read (old), then the error stream from the failed run
        callback = AsyncMock(
            side_effect=[_NO_QUOTA, _reply("old"), error_stream]
        )

        with (
            patch("asusrouter.tools.poll.asyncio.sleep", AsyncMock()),
            caplog.at_level("DEBUG"),
        ):
            result = await fetch_state(
                callback,
                ARSpeedTestSourceUniversal,
                identity=_IDENTITY,
                run_action_callback=AsyncMock(return_value=True),
                refresh=True,
            )

        assert translate_state(result) == ARSpeedTestResult(
            error=ARSpeedTestError.UNKNOWN
        )
        assert "No servers defined" in caplog.text

    async def test_refresh_quota_exceeded(self) -> None:
        """No run is started once the quota is used up."""

        callback = AsyncMock(
            return_value={
                ARHook.OOKLA_SPEEDTEST_QUOTA.value: {
                    "remaining_cnt": 0,
                    "reset_remaining": 3600,
                }
            }
        )
        run_action_callback = AsyncMock()
        result = await fetch_state(
            callback,
            ARSpeedTestSourceUniversal,
            identity=_IDENTITY,
            run_action_callback=run_action_callback,
            refresh=True,
        )

        assert translate_state(result).error is ARSpeedTestError.QUOTA_EXCEEDED
        callback.assert_awaited_once()
        run_action_callback.assert_not_awaited()

    @pytest.mark.parametrize(
        ("saved", "logged"), [(True, False), (False, True)]
    )
    async def test_refresh_save_runs_history_action(
        self, saved: bool, logged: bool, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A fresh row goes to the history action; a failed save is logged."""

        fresh = _events("new")
        callback = AsyncMock(
            side_effect=[_NO_QUOTA, _reply("old"), {_HOOK: fresh}]
        )
        run = AsyncMock(side_effect=[True, saved])

        with caplog.at_level("DEBUG"):
            result = await fetch_state(
                callback,
                ARSpeedTestSourceUniversal,
                identity=_IDENTITY,
                run_action_callback=run,
                refresh=True,
                save=True,
            )

        assert result == fresh
        assert run.await_args_list[1].args == (
            ARSpeedTestHistoryAction(result=fresh[0]),
        )
        assert ("not saved to history" in caplog.text) is logged

    async def test_save_ignored_without_refresh(self) -> None:
        """Save has no effect on a plain read."""

        callback = AsyncMock(return_value={_HOOK: _EVENTS})
        run = AsyncMock()

        result = await fetch_state(
            callback,
            ARSpeedTestSourceUniversal,
            save=True,
            identity=_IDENTITY,
            run_action_callback=run,
        )

        assert result == _EVENTS
        run.assert_not_awaited()


class TestLogStream:
    """Tests for the diagnostic _log_stream."""

    def test_not_a_list(self, caplog: pytest.LogCaptureFixture) -> None:
        """A non-list stream is logged as such."""

        with caplog.at_level("DEBUG"):
            _log_stream(None)

        assert "not a list" in caplog.text

    def test_no_typed_row(self, caplog: pytest.LogCaptureFixture) -> None:
        """A stream with no typed row logs a None last type."""

        with caplog.at_level("DEBUG"):
            _log_stream([{}, "x"])

        assert "last type=None" in caplog.text

    def test_typed_rows(self, caplog: pytest.LogCaptureFixture) -> None:
        """The last typed row and item count are logged."""

        with caplog.at_level("DEBUG"):
            _log_stream([{"type": "download"}, {"type": "upload"}, {}])

        assert "3 items" in caplog.text
        assert "last type=upload" in caplog.text

    def test_skips_work_when_debug_off(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Nothing is logged when debug is disabled."""

        with caplog.at_level("INFO", logger="asusrouter.modules.speedtest"):
            _log_stream([{"type": "download"}, {}])

        assert caplog.text == ""


class TestTranslateState:
    """Tests for translate_state."""

    def test_translates_final_result(self) -> None:
        """The final result row becomes a result object."""

        result = translate_state(_EVENTS)

        assert isinstance(result, ARSpeedTestResult)
        assert result.result_id == "abc"

    def test_no_result(self) -> None:
        """A stream without a result yields an empty result, not None."""

        assert translate_state([{"type": "download"}]) == ARSpeedTestResult()
