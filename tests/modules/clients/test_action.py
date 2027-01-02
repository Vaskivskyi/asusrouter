"""Tests for the clients action."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from asusrouter.modules.clients.action import (
    ARClientRemoveAction,
    ARClientsRescanAction,
    run_action,
    run_remove_action,
)
from asusrouter.modules.clients.models import ARClient
from asusrouter.modules.clients.source import ARClientsSourceUniversal
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.service.action import (
    ARServiceAction,
    ARServiceError,
    ARServiceResult,
)
from asusrouter.tools.identifiers import MacAddress
from tests.helpers import pushed_payload

_MAC = MacAddress.from_value("02:00:00:00:00:0a")
_OTHER = MacAddress.from_value("02:00:00:00:00:0b")
_OK = '{"statusCode":"200"}'


class TestRescanAction:
    """Rescan action identity."""

    def test_equal(self) -> None:
        """Every rescan is the same action."""

        assert ARClientsRescanAction() == ARClientsRescanAction()
        assert ARClientsRescanAction() != ARServiceAction("restart_upnp")


class TestRunAction:
    """Running the rescan."""

    async def test_posts_rescan(self) -> None:
        """The rescan is posted as its own action mode."""

        callback = AsyncMock(return_value="")
        result = await run_action(callback, ARClientsRescanAction())

        assert result.success is True
        assert pushed_payload(callback) == {
            "action_mode": "update_client_list"
        }

    async def test_failed_post(self) -> None:
        """A post the device never answered fails."""

        callback = AsyncMock(return_value=None)
        result = await run_action(callback, ARClientsRescanAction())

        assert result.success is False

    async def test_prefers_raw_poster(self) -> None:
        """The raw poster keeps a failed post visible."""

        callback = AsyncMock(return_value="")
        raw = AsyncMock(return_value=None)
        result = await run_action(
            callback, ARClientsRescanAction(), fetch_raw_callback=raw
        )

        assert result.success is False
        callback.assert_not_awaited()
        raw.assert_awaited_once()


def _clients(**changes: Any) -> dict[MacAddress, ARClient]:
    """Build a client list with the client to remove."""

    return {
        _MAC: ARClient(mac=_MAC, **changes),
        _OTHER: ARClient(mac=_OTHER, online=True),
    }


async def _remove(
    *reads: Any, reply: Any = _OK
) -> tuple[ARServiceResult, AsyncMock, AsyncMock]:
    """Run the removal, return the result, poster and reads."""

    poster = AsyncMock(return_value=reply)
    data = AsyncMock(
        side_effect=[{ARClientsSourceUniversal: read} for read in reads]
    )
    with patch("asusrouter.tools.poll.asyncio.sleep", AsyncMock()):
        result = await run_remove_action(
            AsyncMock(),
            ARClientRemoveAction(mac=_MAC),
            fetch_data_callback=data,
            fetch_raw_callback=poster,
        )
    return result, poster, data


class TestRemoveAction:
    """Remove action identity."""

    def test_equal(self) -> None:
        """Only removals of the same client are equal."""

        action = ARClientRemoveAction(mac=_MAC)
        assert action == ARClientRemoveAction(mac=_MAC)
        assert action != ARClientRemoveAction(mac=_OTHER)


class TestRunRemoveAction:
    """Running the removal."""

    @pytest.mark.parametrize(
        "after",
        [
            {_OTHER: ARClient(mac=_OTHER, online=True)},
            _clients(reported=False),
        ],
    )
    async def test_removes(self, after: dict[MacAddress, ARClient]) -> None:
        """An offline client is removed once the device stops listing it."""

        result, poster, data = await _remove(
            _clients(), _clients(), None, after
        )

        assert result == ARServiceResult(success=True)
        poster.assert_awaited_once_with(
            endpoint=AREndpoint.CLIENT_REMOVE,
            request="delete_offline_client=02%3A00%3A00%3A00%3A00%3A0A",
        )
        assert data.await_count == 4

    async def test_refuses_online(self) -> None:
        """An online client stays, the device itself would not check."""

        result, poster, _ = await _remove(_clients(online=True))

        assert result == ARServiceResult(
            success=False, error=ARServiceError.CLIENT_ONLINE
        )
        poster.assert_not_awaited()

    @pytest.mark.parametrize(
        ("clients", "success"),
        [
            # Nothing left to remove
            ({_OTHER: ARClient(mac=_OTHER, online=True)}, True),
            (_clients(reported=False), True),
            # A failed read
            (None, False),
            ({}, False),
            # No live list, the client could be online
            ({_MAC: ARClient(mac=_MAC)}, False),
        ],
    )
    async def test_sends_nothing(
        self, clients: dict[MacAddress, ARClient] | None, success: bool
    ) -> None:
        """Nothing is sent for a client the device does not list."""

        result, poster, _ = await _remove(clients)

        assert result.success is success
        poster.assert_not_awaited()

    @pytest.mark.parametrize("reply", [None, "", '{"statusCode":"4003"}'])
    async def test_refused(self, reply: str | None) -> None:
        """A removal the device did not accept fails."""

        result, _, data = await _remove(_clients(), reply=reply)

        assert result.success is False
        data.assert_awaited_once()

    async def test_still_listed(self) -> None:
        """A client the device keeps listing is not removed."""

        result, _, data = await _remove(*[_clients()] * 6)

        assert result.success is False
        assert data.await_count == 6
