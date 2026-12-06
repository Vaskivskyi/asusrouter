"""Tests for the appGet hooks."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.endpoint.hooks import (
    ARHook,
    async_fetch_hook,
    hook_request,
    hook_value,
)


class _FakeItem:
    """A minimal ARHookItem implementation for tests."""

    def as_hook(self) -> tuple[ARHook, str]:
        """Render as an `nvram_get` hook call."""

        return (ARHook.NVRAM_GET, "some_key")


class TestARHook:
    """Tests for the ARHook enum."""

    @pytest.mark.parametrize(
        ("member", "value"),
        [
            (ARHook.UPTIME, "uptime"),
            (ARHook.NETDEV, "netdev"),
            (ARHook.UI_SUPPORT, "get_ui_support"),
            (ARHook.CHANNEL_LIST_5G2, "channel_list_5g_2"),
        ],
    )
    def test_values(self, member: ARHook, value: str) -> None:
        """Each member maps to its hook function name."""

        assert member.value == value


class TestHookRequest:
    """Tests for hook_request."""

    @pytest.mark.parametrize(
        ("hooks", "expected"),
        [
            ((ARHook.UPTIME,), "hook=uptime()"),
            (((ARHook.NETDEV, "appobj"),), "hook=netdev(appobj)"),
            (
                (ARHook.UPTIME, (ARHook.NETDEV, "appobj")),
                "hook=uptime();netdev(appobj)",
            ),
            ((_FakeItem(),), "hook=nvram_get(some_key)"),
            (
                (ARHook.UPTIME, _FakeItem()),
                "hook=uptime();nvram_get(some_key)",
            ),
        ],
        ids=["single", "with_args", "multiple", "item", "mixed"],
    )
    def test_build(self, hooks: Any, expected: str) -> None:
        """Requests join `name(args)` parts under a single `hook=`."""

        assert hook_request(*hooks) == expected


class TestHookValue:
    """Tests for hook_value."""

    def test_non_dict_returns_none(self) -> None:
        """A non-dict response yields None."""

        assert hook_value(None, ARHook.UPTIME) is None

    def test_plain_hook_keyed_by_value(self) -> None:
        """Plain hooks read the response by their name."""

        assert hook_value({"uptime": 42}, ARHook.UPTIME) == 42
        assert hook_value({}, ARHook.UPTIME) is None

    def test_item_keyed_by_argument(self) -> None:
        """Argument-carrying items read the response by their argument."""

        assert hook_value({"some_key": "v"}, _FakeItem()) == "v"
        assert hook_value({}, _FakeItem()) is None


class TestAsyncFetchHook:
    """Tests for async_fetch_hook."""

    async def test_plain_hook(self) -> None:
        """A plain hook is fetched and read by its name."""

        callback = AsyncMock(return_value={ARHook.UPTIME.value: "x"})

        assert await async_fetch_hook(callback, ARHook.UPTIME) == "x"
        callback.assert_awaited_once_with(
            endpoint=AREndpoint.FETCH_DATA, request=hook_request(ARHook.UPTIME)
        )

    async def test_item(self) -> None:
        """An argument-carrying item is read by its argument."""

        item = _FakeItem()
        _, key = item.as_hook()
        callback = AsyncMock(return_value={key: 5})

        assert await async_fetch_hook(callback, item) == 5

    async def test_bad_reply(self) -> None:
        """A non-dict reply reads as None."""

        callback = AsyncMock(return_value=None)

        assert await async_fetch_hook(callback, ARHook.UPTIME) is None
