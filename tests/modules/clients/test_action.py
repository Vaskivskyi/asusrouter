"""Tests for the clients action."""

from __future__ import annotations

from unittest.mock import AsyncMock

from asusrouter.modules.clients.action import ARClientsRescanAction, run_action
from asusrouter.modules.service.action import ARServiceAction
from tests.helpers import pushed_payload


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
