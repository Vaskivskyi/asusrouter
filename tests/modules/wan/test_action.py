"""Tests for the WAN action."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from asusrouter.const import AR_CALL_RUN_ACTION
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.nvram import (
    ARNvramIndexSource,
    ARNvramIndexType,
    ARNvramType,
)
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.wan.action import (
    ARWanAction,
    ARWanRealIpAction,
    real_ip_supported,
    run_action,
    run_real_ip_action,
)
from asusrouter.modules.wan.enums import ARWANCapability, ARWanCommand
from asusrouter.modules.wan.source import ARWanSourceUniversal
from asusrouter.registry import ARCallableRegistry as ARCallReg
from tests.helpers import make_identity, pushed_payload, service_poster


def _identity(*, real_ip: bool = True) -> ARDeviceIdentity:
    """Build an identity with or without the public IP check."""

    return make_identity(
        support={
            ARSupportType.WAN_CAPABILITIES: {ARWANCapability.REAL_IP: real_ip}
        }
    )


class TestAction:
    """Tests for the WAN unit action."""

    @pytest.mark.parametrize("unit", [0, 1])
    @pytest.mark.parametrize(
        ("command", "expected"),
        [(ARWanCommand.ENABLE, 1), (ARWanCommand.DISABLE, 0)],
    )
    async def test_toggle(
        self, unit: int, command: ARWanCommand, expected: int
    ) -> None:
        """A toggle writes the unit and its state and restarts that unit."""

        callback = service_poster(f"restart_wan_if {unit}")
        result = await run_action(
            callback, ARWanAction(unit=unit, command=command)
        )

        payload = pushed_payload(callback)
        assert payload["rc_service"] == f"restart_wan_if {unit}"
        assert payload["wan_enable"] == expected
        assert payload["wan_unit"] == unit
        assert result.success is True

    @pytest.mark.parametrize("unit", [0, 1])
    async def test_restart(self, unit: int) -> None:
        """A restart only restarts the unit, without writing nvram."""

        callback = service_poster(f"restart_wan_if {unit}")
        result = await run_action(
            callback, ARWanAction(unit=unit, command=ARWanCommand.RESTART)
        )

        payload = pushed_payload(callback)
        assert payload["rc_service"] == f"restart_wan_if {unit}"
        assert "wan_enable" not in payload
        assert "wan_unit" not in payload
        assert result.success is True

    async def test_expire_on_success(self) -> None:
        """A successful toggle expires the source and the written items."""

        expire = AsyncMock()
        await run_action(
            service_poster("restart_wan_if 1"),
            ARWanAction(unit=1, command=ARWanCommand.DISABLE),
            expire_callback=expire,
        )

        expired = {call.args[0] for call in expire.await_args_list}
        assert ARWanSourceUniversal in expired
        assert ARNvramIndexSource(ARNvramIndexType.WAN_ENABLE, 1) in expired
        assert ARNvramType.WAN_UNIT in expired

    async def test_restart_expires_source(self) -> None:
        """A successful restart expires only the source."""

        expire = AsyncMock()
        await run_action(
            service_poster("restart_wan_if 0"),
            ARWanAction(unit=0, command=ARWanCommand.RESTART),
            expire_callback=expire,
        )

        expired = [call.args[0] for call in expire.await_args_list]
        assert expired == [ARWanSourceUniversal]

    async def test_no_expire_on_failure(self) -> None:
        """A failed toggle leaves the cache untouched."""

        expire = AsyncMock()
        await run_action(
            AsyncMock(return_value=None),
            ARWanAction(unit=0, command=ARWanCommand.ENABLE),
            expire_callback=expire,
        )

        expire.assert_not_awaited()

    @pytest.mark.parametrize("unit", [-1, 2, 10])
    async def test_unknown_unit_refused(self, unit: int) -> None:
        """A unit outside the WAN units is never written."""

        callback = service_poster(f"restart_wan_if {unit}")
        result = await run_action(
            callback, ARWanAction(unit=unit, command=ARWanCommand.ENABLE)
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_unknown_command_refused(self) -> None:
        """An unknown command sends nothing."""

        callback = service_poster("restart_wan_if 0")
        result = await run_action(
            callback, ARWanAction(unit=0, command=ARWanCommand.UNKNOWN)
        )

        assert result.success is False
        callback.assert_not_awaited()


class TestRealIpAction:
    """Tests for the public IP check."""

    async def test_check(self) -> None:
        """The check starts the FW script and expires the public IP items."""

        callback = service_poster("start_getrealip 0")
        expire = AsyncMock()
        result = await run_real_ip_action(
            callback,
            ARWanRealIpAction(),
            identity=_identity(),
            expire_callback=expire,
        )

        assert pushed_payload(callback)["rc_service"] == "start_getrealip 0"
        assert result.success is True
        expired = {call.args[0] for call in expire.await_args_list}
        assert ARWanSourceUniversal in expired
        for unit in (0, 1):
            for index_type in (
                ARNvramIndexType.WAN_REALIP,
                ARNvramIndexType.WAN_REALIP_STATE,
            ):
                assert ARNvramIndexSource(index_type, unit) in expired

    @pytest.mark.parametrize(
        "identity",
        [None, _identity(real_ip=False), make_identity()],
        ids=["no_identity", "flag_off", "no_capabilities"],
    )
    async def test_unsupported_refused(
        self, identity: ARDeviceIdentity | None
    ) -> None:
        """Without the realip support nothing is sent."""

        callback = service_poster("start_getrealip 0")
        result = await run_real_ip_action(
            callback, ARWanRealIpAction(), identity=identity
        )

        assert result.success is False
        callback.assert_not_awaited()
        assert real_ip_supported(identity) is False

    def test_supported(self) -> None:
        """The realip capability makes the check available."""

        assert real_ip_supported(_identity()) is True

    async def test_no_expire_on_failure(self) -> None:
        """A failed check leaves the cache untouched."""

        expire = AsyncMock()
        await run_real_ip_action(
            AsyncMock(return_value=None),
            ARWanRealIpAction(),
            identity=_identity(),
            expire_callback=expire,
        )

        expire.assert_not_awaited()


@pytest.mark.parametrize(
    ("action", "runner"),
    [
        (ARWanAction(unit=0, command=ARWanCommand.ENABLE), run_action),
        (ARWanRealIpAction(), run_real_ip_action),
    ],
    ids=["unit", "real_ip"],
)
def test_action_is_registered(action: object, runner: object) -> None:
    """Each action resolves its run_action via the registry."""

    assert ARCallReg.get_callable(action, AR_CALL_RUN_ACTION) is runner


def test_action_key() -> None:
    """Unit actions are equal by unit and command, checks always equal."""

    enable = ARWanCommand.ENABLE
    assert ARWanAction(unit=0, command=enable) == ARWanAction(
        unit=0, command=enable
    )
    assert ARWanAction(unit=0, command=enable) != ARWanAction(
        unit=1, command=enable
    )
    assert ARWanAction(unit=0, command=enable) != ARWanAction(
        unit=0, command=ARWanCommand.RESTART
    )
    assert ARWanRealIpAction() == ARWanRealIpAction()
