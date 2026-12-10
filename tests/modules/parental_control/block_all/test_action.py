"""Tests for the block-all-devices action."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from asusrouter.const import AR_CALL_RUN_ACTION
from asusrouter.modules.nvram import ARNvramType
from asusrouter.modules.parental_control.block_all.action import (
    ARBlockAllAction,
    run_action,
)
from asusrouter.modules.parental_control.block_all.source import (
    ARBlockAllSourceUniversal,
)
from asusrouter.modules.parental_control.enums import (
    ARParentalControlCapability,
)
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.registry import ARCallableRegistry as ARCallReg
from tests.helpers import make_identity, pushed_payload, service_poster

# A device whose `PC_SCHED_V3` supports the block-all switch
_SUPPORTED = make_identity(
    support={
        ARSupportType.PARENTAL_CONTROL_CAPABILITIES: {
            ARParentalControlCapability.SCHED_VERSION: 2
        }
    }
)


class TestAction:
    """Tests for the block-all toggle action."""

    @pytest.mark.parametrize(("state", "expected"), [(True, 1), (False, 0)])
    async def test_toggle(self, state: bool, expected: int) -> None:
        """A toggle writes MULTIFILTER_BLOCK_ALL and restarts the firewall."""

        callback = service_poster("restart_firewall")
        result = await run_action(
            callback, ARBlockAllAction(state=state), identity=_SUPPORTED
        )

        payload = pushed_payload(callback)
        assert payload["rc_service"] == "restart_firewall"
        assert payload["MULTIFILTER_BLOCK_ALL"] == expected
        assert result.success is True

    async def test_expire_on_success(self) -> None:
        """A successful toggle expires the source and its nvram item."""

        expire = AsyncMock()
        await run_action(
            service_poster("restart_firewall"),
            ARBlockAllAction(state=True),
            expire_callback=expire,
            identity=_SUPPORTED,
        )

        expired = {call.args[0] for call in expire.await_args_list}
        assert ARBlockAllSourceUniversal in expired
        assert ARNvramType.PARENTAL_CONTROL_BLOCK_ALL in expired

    async def test_no_expire_on_failure(self) -> None:
        """A failed toggle leaves the cache untouched."""

        expire = AsyncMock()
        await run_action(
            AsyncMock(return_value=None),
            ARBlockAllAction(state=True),
            expire_callback=expire,
            identity=_SUPPORTED,
        )

        expire.assert_not_awaited()

    async def test_unsupported_refused(self) -> None:
        """Without `PC_SCHED_V3` 2+ nothing is written."""

        callback = service_poster("restart_firewall")
        result = await run_action(callback, ARBlockAllAction(state=True))

        assert result.success is False
        callback.assert_not_awaited()


def test_action_is_registered() -> None:
    """The action resolves its run_action via the registry."""

    assert (
        ARCallReg.get_callable(
            ARBlockAllAction(state=True), AR_CALL_RUN_ACTION
        )
        is run_action
    )


def test_action_key() -> None:
    """Actions are equal by target state."""

    assert ARBlockAllAction(state=True) == ARBlockAllAction(state=True)
    assert ARBlockAllAction(state=True) != ARBlockAllAction(state=False)
