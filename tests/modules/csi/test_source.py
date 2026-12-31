"""Tests for the CSI data source."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.modules.csi.models import ARCsiState
from asusrouter.modules.csi.source import (
    CSI_REQUEST,
    ARCsiSourceUniversal,
    fetch_state,
    translate_state,
)
from asusrouter.modules.nvram import ARNvramType
from asusrouter.tools.identifiers import IpAddress

from .helpers import MAC


async def test_fetch_state() -> None:
    """The settings are requested from the NVRAM module."""

    values = {ARNvramType.CSI_ENABLE: "0"}
    get_data = AsyncMock(return_value=values)

    result = await fetch_state(
        AsyncMock(), ARCsiSourceUniversal, fetch_data_callback=get_data
    )

    assert result == values
    get_data.assert_awaited_once_with(CSI_REQUEST)


class TestTranslateState:
    """Tests for translate_state."""

    def test_running(self) -> None:
        """The target and the receiver are read."""

        state = translate_state(
            {
                ARNvramType.CSI_ENABLE: "1",
                ARNvramType.CSI_HOST: "192.0.2.10",
                ARNvramType.CSI_MAC: str(MAC),
                ARNvramType.CSI_PORT: "12345",
            }
        )

        assert state == ARCsiState(
            enabled=True,
            mac=MAC,
            host=IpAddress.from_value("192.0.2.10"),
            port=12345,
        )
        assert state.supported

    def test_never_used(self) -> None:
        """The defaults of the firmware have no target."""

        state = translate_state(
            {
                ARNvramType.CSI_ENABLE: "0",
                ARNvramType.CSI_HOST: "",
                ARNvramType.CSI_MAC: "",
                ARNvramType.CSI_PORT: "0",
            }
        )

        assert state == ARCsiState(enabled=False)
        assert state.supported

    @pytest.mark.parametrize("data", [None, {}, {ARNvramType.CSI_ENABLE: ""}])
    def test_not_supported(self, data: Any) -> None:
        """Firmware without the monitor reports an empty value."""

        state = translate_state(data)

        assert state == ARCsiState()
        assert not state.supported
