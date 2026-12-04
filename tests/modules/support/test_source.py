"""Tests for the support source."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from asusrouter.const import AR_CALL_FETCH_STATE, AR_CALL_TRANSLATE_STATE
from asusrouter.modules.support import source as support_mod
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.support.source import (
    ARSupportSource,
    ARSupportSourceUniversal,
    fetch_state,
    translate_state,
)
from asusrouter.registry import ARCallableRegistry as ARCallReg


class TestARSupportSource:
    """Tests for ARSupportSource."""

    def test_universal_instance(self) -> None:
        """ARSupportSourceUniversal is a module-level instance."""

        assert isinstance(ARSupportSourceUniversal, ARSupportSource)


def test_translation_table_covers_all_support_types() -> None:
    """_TRANSLATION_TABLE has an entry for every non-UNKNOWN ARSupportType."""

    for member in ARSupportType:
        if member is ARSupportType.UNKNOWN:
            continue
        assert member in support_mod._TRANSLATION_TABLE


@pytest.mark.asyncio
async def test_fetch_state_returns_ui_support() -> None:
    """fetch_state returns the ui_support dict when present."""

    callback = AsyncMock(return_value={"get_ui_support": {"foo": "bar"}})
    result = await fetch_state(callback, MagicMock())
    assert result == {"foo": "bar"}


@pytest.mark.parametrize(
    "response",
    [
        {},
        None,
        {"get_ui_support": "not_a_dict"},
        {"get_ui_support": None},
    ],
)
@pytest.mark.asyncio
async def test_fetch_state_returns_empty(response: Any) -> None:
    """fetch_state returns empty dict when response lacks ui_support."""

    callback = AsyncMock(return_value=response)
    result = await fetch_state(callback, MagicMock())
    assert result == {}


@pytest.mark.asyncio
async def test_fetch_state_rc_support_fallback() -> None:
    """Empty ui_support falls back to the rc_support token list."""

    callback = AsyncMock(
        side_effect=[
            {"get_ui_support": {}},
            {"rc_support": "2.4G 5G usbX"},
        ]
    )
    result = await fetch_state(callback, MagicMock())

    assert result == {"2.4G": True, "5G": True, "usbX": True}
    assert callback.await_count == 2


def test_translate_state_returns_all_translation_table_keys() -> None:
    """translate_state output has all _TRANSLATION_TABLE keys."""

    result = translate_state({})
    for key in support_mod._TRANSLATION_TABLE:
        assert key in result


def test_module_registers_callables() -> None:
    """The source registers its callables on import."""

    assert (
        ARCallReg.get_callable(ARSupportSource, AR_CALL_FETCH_STATE)
        is fetch_state
    )
    assert (
        ARCallReg.get_callable(ARSupportSource, AR_CALL_TRANSLATE_STATE)
        is translate_state
    )
