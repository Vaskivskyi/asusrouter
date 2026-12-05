"""Tests for the device source."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from asusrouter.modules.device import (
    DEVICE_REQUEST,
    fetch_state,
    translate_state,
)
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.nvram import ARNvramType


class TestGetState:
    """Tests for fetch_state."""

    @pytest.mark.asyncio
    async def test_fetches_device_request(self) -> None:
        """fetch_state delegates to fetch_data_callback with DEVICE_REQUEST."""

        expected = {"key": "value"}
        fetch_data_callback = AsyncMock(return_value=expected)
        result = await fetch_state(
            None, None, fetch_data_callback=fetch_data_callback
        )
        fetch_data_callback.assert_called_once_with(DEVICE_REQUEST)
        assert result == expected

    @pytest.mark.asyncio
    async def test_without_data_callback(self) -> None:
        """Without a data callback nothing is fetched."""

        assert await fetch_state(None, None) is None


class TestTranslateState:
    """Tests for translate_state."""

    def test_builds_identity(self) -> None:
        """translate_state builds the identity, ignoring extra kwargs."""

        data = {ARNvramType.MODEL: "RT-AX88U"}
        result = translate_state(data, extra_arg="ignored")
        assert isinstance(result, ARDeviceIdentity)
        assert result.model == "RT-AX88U"
