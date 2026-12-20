"""Tests for the speedtest action."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.speedtest import ARSpeedTestAction, run_action
from asusrouter.registry import ARCallableRegistry as ARCallReg


class TestRunAction:
    """Tests for run_action."""

    async def test_default(self) -> None:
        """A default run stamps the start time, then posts an empty body."""

        callback = AsyncMock()
        result = await run_action(callback, ARSpeedTestAction())
        assert result.success is True

        # First the start time, then the run trigger
        start, run = callback.await_args_list
        assert start.kwargs["endpoint"] == AREndpoint.SET_SPEEDTEST_START_TIME
        assert start.kwargs["request"].startswith("ookla_start_time=")
        assert run.kwargs["endpoint"] == AREndpoint.RUN_SPEEDTEST
        assert run.kwargs["request"] == "type=&id="

    @pytest.mark.parametrize(
        ("kwargs", "expected"),
        [
            pytest.param({}, "type=&id=", id="auto"),
            pytest.param(
                {"server_id": "42", "iface": "tun11"},
                "type=&id=42&iface=tun11",
                id="server_and_iface",
            ),
            pytest.param(
                {"server_id": 54112}, "type=&id=54112", id="int_server"
            ),
        ],
    )
    async def test_run_request(
        self, kwargs: dict[str, Any], expected: str
    ) -> None:
        """The run trigger carries the server id and interface."""

        callback = AsyncMock()
        await run_action(callback, ARSpeedTestAction(**kwargs))

        assert callback.await_args_list[1].kwargs["request"] == expected

    async def test_prefers_raw_callback(self) -> None:
        """With a raw callback, both requests post raw and success is True."""

        callback = AsyncMock()
        fetch_raw_callback = AsyncMock(return_value="")

        result = await run_action(
            callback,
            ARSpeedTestAction(),
            fetch_raw_callback=fetch_raw_callback,
        )

        assert result.success is True
        callback.assert_not_awaited()
        assert fetch_raw_callback.await_count == 2

    async def test_failed_run_returns_false(self) -> None:
        """A failed run request reports False."""

        fetch_raw_callback = AsyncMock(return_value=None)

        result = await run_action(
            AsyncMock(),
            ARSpeedTestAction(),
            fetch_raw_callback=fetch_raw_callback,
        )

        assert result.success is False

    def test_registered(self) -> None:
        """The action resolves to the module run_action callable."""

        assert (
            ARCallReg.get_callable(ARSpeedTestAction(), "run_action")
            is run_action
        )
