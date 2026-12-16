"""Tests for the WAN action."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from asusrouter.const import AR_CALL_RUN_ACTION
from asusrouter.modules.nvram import (
    ARNvramIndexSource,
    ARNvramIndexType,
    ARNvramType,
)
from asusrouter.modules.wan.action import ARWanAction, run_action
from asusrouter.modules.wan.source import ARWanSourceUniversal
from asusrouter.registry import ARCallableRegistry as ARCallReg
from tests.helpers import pushed_payload, service_poster


class TestAction:
    """Tests for the WAN toggle action."""

    @pytest.mark.parametrize("unit", [0, 1])
    @pytest.mark.parametrize(("state", "expected"), [(True, 1), (False, 0)])
    async def test_toggle(self, unit: int, state: bool, expected: int) -> None:
        """A toggle writes the unit and its state and restarts that unit."""

        callback = service_poster(f"restart_wan_if {unit}")
        result = await run_action(
            callback, ARWanAction(unit=unit, state=state)
        )

        payload = pushed_payload(callback)
        assert payload["rc_service"] == f"restart_wan_if {unit}"
        assert payload["wan_enable"] == expected
        assert payload["wan_unit"] == unit
        assert result.success is True

    async def test_expire_on_success(self) -> None:
        """A successful toggle expires the source and the written items."""

        expire = AsyncMock()
        await run_action(
            service_poster("restart_wan_if 1"),
            ARWanAction(unit=1, state=False),
            expire_callback=expire,
        )

        expired = {call.args[0] for call in expire.await_args_list}
        assert ARWanSourceUniversal in expired
        assert ARNvramIndexSource(ARNvramIndexType.WAN_ENABLE, 1) in expired
        assert ARNvramType.WAN_UNIT in expired

    async def test_no_expire_on_failure(self) -> None:
        """A failed toggle leaves the cache untouched."""

        expire = AsyncMock()
        await run_action(
            AsyncMock(return_value=None),
            ARWanAction(unit=0, state=True),
            expire_callback=expire,
        )

        expire.assert_not_awaited()

    @pytest.mark.parametrize("unit", [-1, 2, 10])
    async def test_unknown_unit_refused(self, unit: int) -> None:
        """A unit outside the WAN units is never written."""

        callback = service_poster(f"restart_wan_if {unit}")
        result = await run_action(callback, ARWanAction(unit=unit, state=True))

        assert result.success is False
        callback.assert_not_awaited()


def test_action_is_registered() -> None:
    """The action resolves its run_action via the registry."""

    assert (
        ARCallReg.get_callable(
            ARWanAction(unit=0, state=True), AR_CALL_RUN_ACTION
        )
        is run_action
    )


def test_action_key() -> None:
    """Actions are equal by unit and target state."""

    assert ARWanAction(unit=0, state=True) == ARWanAction(unit=0, state=True)
    assert ARWanAction(unit=0, state=True) != ARWanAction(unit=1, state=True)
    assert ARWanAction(unit=0, state=True) != ARWanAction(unit=0, state=False)
