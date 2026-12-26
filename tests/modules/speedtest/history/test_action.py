"""Tests for the speedtest history action."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock
from urllib.parse import unquote_plus

import pytest

from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.endpoint.hooks import ARHook
from asusrouter.modules.speedtest.history import (
    MAX_HISTORY,
    ARSpeedTestHistoryAction,
    ARSpeedTestHistorySourceUniversal,
    run_action,
)
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.registry import ARCallableRegistry as ARCallReg
from tests.helpers import make_identity


def _identity(*, speedtest: bool = True) -> ARDeviceIdentity:
    """Build an identity with the SpeedTest support flag set."""

    return make_identity(support={ARSupportType.SPEEDTEST: speedtest})


_IDENTITY = _identity()

_HOOK = ARHook.OOKLA_SPEEDTEST_HISTORY.value
_HISTORY = [
    {"type": "result", "result": {"id": "a"}},
    {"type": "result", "result": {"id": "b"}},
    {},
]


def _result(result_id: str) -> dict[str, Any]:
    """Build a raw result row."""

    return {"type": "result", "result": {"id": result_id}}


def _written(callback: AsyncMock) -> list[dict[str, Any]]:
    """Return the entries of the single history write."""

    (call,) = [
        call
        for call in callback.await_args_list
        if call.kwargs.get("endpoint") == AREndpoint.WRITE_SPEEDTEST_HISTORY
    ]
    body = call.kwargs["request"]
    return [
        json.loads(line)
        for line in unquote_plus(body.split("=", 1)[1]).splitlines()
    ]


async def _run(
    callback: AsyncMock, result: dict[str, Any], **kwargs: Any
) -> bool:
    """Run the save action and return its success."""

    kwargs.setdefault("identity", _IDENTITY)
    outcome = await run_action(
        callback, ARSpeedTestHistoryAction(result=result), **kwargs
    )
    return outcome.success


class TestRunAction:
    """Tests for run_action."""

    @pytest.mark.parametrize(
        ("result", "identity"),
        [
            pytest.param({"result": {}}, _IDENTITY, id="no_id"),
            pytest.param(
                _result("x"), _identity(speedtest=False), id="unsupported"
            ),
            pytest.param(_result("x"), None, id="no_identity"),
        ],
    )
    async def test_not_saved(
        self, result: dict[str, Any], identity: ARDeviceIdentity | None
    ) -> None:
        """Nothing is fetched or written without an id or support."""

        callback = AsyncMock()
        assert await _run(callback, result, identity=identity) is False
        callback.assert_not_awaited()

    async def test_duplicate_skips_write(self) -> None:
        """A result already in history is not rewritten but counts as saved."""

        callback = AsyncMock(return_value={_HOOK: _HISTORY})
        expire = AsyncMock()

        assert await _run(callback, _result("a"), expire_callback=expire)
        assert len(callback.await_args_list) == 1
        expire.assert_not_awaited()

    async def test_prepends_new(self) -> None:
        """A fresh result is prepended; empty old entries are dropped."""

        callback = AsyncMock(return_value={_HOOK: _HISTORY})

        assert await _run(callback, _result("c")) is True
        ids = [entry["result"]["id"] for entry in _written(callback)]
        assert ids == ["c", "a", "b"]

    async def test_caps_history(self) -> None:
        """The stored list is capped to MAX_HISTORY entries."""

        history = [_result(str(i)) for i in range(MAX_HISTORY + 10)]
        callback = AsyncMock(return_value={_HOOK: history})

        await _run(callback, _result("new"))
        assert len(_written(callback)) == MAX_HISTORY

    @pytest.mark.parametrize("history", [[], [{}]])
    async def test_history_empty(self, history: list[Any]) -> None:
        """The first run is written to an empty history."""

        callback = AsyncMock(return_value={_HOOK: history})
        raw = AsyncMock(return_value="")

        assert await _run(callback, _result("x"), fetch_raw_callback=raw)
        assert [entry["result"]["id"] for entry in _written(raw)] == ["x"]

    @pytest.mark.parametrize("reply", [None, {}, {_HOOK: ""}])
    async def test_history_unread(self, reply: Any) -> None:
        """A history that could not be read is never overwritten."""

        callback = AsyncMock(return_value=reply)
        raw = AsyncMock(return_value="")

        assert (
            await _run(callback, _result("x"), fetch_raw_callback=raw) is False
        )
        raw.assert_not_awaited()

    async def test_posts_raw_and_expires(self) -> None:
        """The write goes through the raw poster and expires the history."""

        callback = AsyncMock(return_value={_HOOK: _HISTORY})
        raw = AsyncMock(return_value="")
        expire = AsyncMock()

        assert await _run(
            callback,
            _result("c"),
            fetch_raw_callback=raw,
            expire_callback=expire,
        )
        assert _written(raw)
        expire.assert_awaited_once_with(ARSpeedTestHistorySourceUniversal)

    async def test_failed_write(self) -> None:
        """A failed raw write reports failure and keeps the cache."""

        callback = AsyncMock(return_value={_HOOK: _HISTORY})
        expire = AsyncMock()

        assert (
            await _run(
                callback,
                _result("c"),
                fetch_raw_callback=AsyncMock(return_value=None),
                expire_callback=expire,
            )
            is False
        )
        expire.assert_not_awaited()

    def test_registered(self) -> None:
        """The action is registered with its run function."""

        action = ARSpeedTestHistoryAction(result=_result("a"))
        assert ARCallReg.get_callable(action, "run_action") is run_action


class TestAction:
    """Tests for the action key."""

    def test_equal_by_result_id(self) -> None:
        """Actions saving the same result id are equal."""

        first = ARSpeedTestHistoryAction(result=_result("a"))
        second = ARSpeedTestHistoryAction(result={**_result("a"), "x": 1})
        assert first == second
        assert hash(first) == hash(second)
        assert first != ARSpeedTestHistoryAction(result=_result("b"))
