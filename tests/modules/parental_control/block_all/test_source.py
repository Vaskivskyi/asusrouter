"""Tests for the block-all-devices data source."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.const import AR_CALL_FETCH_STATE, AR_CALL_TRANSLATE_STATE
from asusrouter.modules.nvram import ARNvramType
from asusrouter.modules.parental_control.block_all.source import (
    ARBlockAllSourceUniversal,
    fetch_state,
    translate_state,
)
from asusrouter.modules.parental_control.enums import (
    ARParentalControlCapability,
    ARParentalControlField,
)
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.registry import ARCallableRegistry as ARCallReg
from tests.helpers import make_identity

# A device whose `PC_SCHED_V3` supports the block-all switch
_SUPPORTED = make_identity(
    support={
        ARSupportType.PARENTAL_CONTROL_CAPABILITIES: {
            ARParentalControlCapability.SCHED_VERSION: 2
        }
    }
)


class TestFetchState:
    """Tests for fetch_state."""

    async def test_fetches_via_nvram(self) -> None:
        """The block-all key is requested from the NVRAM module."""

        get_data = AsyncMock(return_value={"MULTIFILTER_BLOCK_ALL": "1"})
        result = await fetch_state(
            AsyncMock(),
            ARBlockAllSourceUniversal,
            fetch_data_callback=get_data,
            identity=_SUPPORTED,
        )

        assert result == {"MULTIFILTER_BLOCK_ALL": "1"}
        assert (
            get_data.await_args.args[0]
            is ARNvramType.PARENTAL_CONTROL_BLOCK_ALL
        )

    async def test_no_get_data_callback(self) -> None:
        """Without a data callback nothing is fetched."""

        result = await fetch_state(
            AsyncMock(), ARBlockAllSourceUniversal, identity=_SUPPORTED
        )
        assert result == {}

    async def test_unsupported_skips_fetch(self) -> None:
        """Without `PC_SCHED_V3` 2+ the switch is not read."""

        get_data = AsyncMock()
        result = await fetch_state(
            AsyncMock(),
            ARBlockAllSourceUniversal,
            fetch_data_callback=get_data,
        )

        assert result == {}
        get_data.assert_not_awaited()


class TestTranslateState:
    """Tests for translate_state."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [("1", True), ("0", False), (None, False)],
    )
    def test_bool(self, raw: Any, expected: bool) -> None:
        """The switch translates to a boolean under BLOCK_ALL."""

        result = translate_state({"MULTIFILTER_BLOCK_ALL": raw})

        assert result == {ARParentalControlField.BLOCK_ALL: expected}
        assert result[ARParentalControlField.BLOCK_ALL] is expected

    @pytest.mark.parametrize("data", [None, "text", [], {}])
    def test_no_data(self, data: Any) -> None:
        """A non-dict or empty payload translates to an empty dict."""

        assert translate_state(data) == {}


def test_source_is_registered() -> None:
    """The source registers fetch_state and translate_state."""

    assert (
        ARCallReg.get_callable(ARBlockAllSourceUniversal, AR_CALL_FETCH_STATE)
        is fetch_state
    )
    assert (
        ARCallReg.get_callable(
            ARBlockAllSourceUniversal, AR_CALL_TRANSLATE_STATE
        )
        is translate_state
    )
