"""Tests for the firewall data source."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.const import AR_CALL_FETCH_STATE, AR_CALL_TRANSLATE_STATE
from asusrouter.modules.firewall.enums import ARFirewallField
from asusrouter.modules.firewall.source import (
    ARFirewallSourceUniversal,
    fetch_state,
    translate_state,
)
from asusrouter.modules.nvram import ARNvramType
from asusrouter.registry import ARCallableRegistry as ARCallReg


class TestFetchState:
    """Tests for fetch_state."""

    async def test_fetches_via_nvram(self) -> None:
        """The firewall key is requested from the NVRAM module."""

        get_data = AsyncMock(return_value={"fw_enable_x": "1"})
        result = await fetch_state(
            AsyncMock(),
            ARFirewallSourceUniversal,
            fetch_data_callback=get_data,
        )

        assert result == {"fw_enable_x": "1"}
        assert get_data.await_args.args[0] is ARNvramType.FIREWALL_STATE

    async def test_no_get_data_callback(self) -> None:
        """Without a data callback nothing is fetched."""

        result = await fetch_state(AsyncMock(), ARFirewallSourceUniversal)
        assert result == {}


class TestTranslateState:
    """Tests for translate_state."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [("1", True), ("0", False), (None, False)],
    )
    def test_bool(self, raw: Any, expected: bool) -> None:
        """The switch translates to a boolean under STATE."""

        result = translate_state({"fw_enable_x": raw})

        assert result == {ARFirewallField.STATE: expected}
        assert result[ARFirewallField.STATE] is expected

    @pytest.mark.parametrize("data", [None, "text", [], {}])
    def test_no_data(self, data: Any) -> None:
        """A non-dict or empty payload translates to an empty dict."""

        assert translate_state(data) == {}


def test_source_is_registered() -> None:
    """The source registers fetch_state and translate_state."""

    assert (
        ARCallReg.get_callable(ARFirewallSourceUniversal, AR_CALL_FETCH_STATE)
        is fetch_state
    )
    assert (
        ARCallReg.get_callable(
            ARFirewallSourceUniversal, AR_CALL_TRANSLATE_STATE
        )
        is translate_state
    )
