"""Tests for the wifi action module."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.const import AR_CALL_RUN_ACTION
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.network.source import ARNetworkSourceUniversal
from asusrouter.modules.nvram import ARNvramIndexSource, ARNvramIndexType
from asusrouter.modules.service.action import ARServiceResult
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.modules.wifi.action import ARWiFiAction, run_action
from asusrouter.modules.wifi.source import ARWiFiSourceUniversal
from asusrouter.registry import ARCallableRegistry as ARCallReg

_WIFI = {ARWiFiBand.BAND_2G1: 0, ARWiFiBand.BAND_5G1: 1}


def _identity(wifi: dict[ARWiFiBand, int] | None) -> Any:
    """Build a stub identity carrying a wifi map."""

    return SimpleNamespace(wifi=wifi)


class TestARWiFiAction:
    """Tests for ARWiFiAction."""

    def test_stores_band_and_state(self) -> None:
        """The band and desired state are stored as given."""

        action = ARWiFiAction(ARWiFiBand.BAND_5G1, True)
        assert action.band is ARWiFiBand.BAND_5G1
        assert action.state is True

    def test_equality_and_hash(self) -> None:
        """Actions are equal by band and state."""

        base = ARWiFiAction(ARWiFiBand.BAND_2G1, True)
        assert base == ARWiFiAction(ARWiFiBand.BAND_2G1, True)
        assert hash(base) == hash(ARWiFiAction(ARWiFiBand.BAND_2G1, True))
        assert base != ARWiFiAction(ARWiFiBand.BAND_2G1, False)
        assert base != ARWiFiAction(ARWiFiBand.BAND_5G1, True)
        assert base != object()

    def test_registered(self) -> None:
        """The action resolves a run_action callable via the registry."""

        assert (
            ARCallReg.get_callable(
                ARWiFiAction(ARWiFiBand.BAND_2G1, True), AR_CALL_RUN_ACTION
            )
            is run_action
        )


class TestRunAction:
    """Tests for wifi run_action."""

    async def test_enable_via_raw_callback(self) -> None:
        """Enabling posts wl{unit}_radio=1 to PUSH_DATA via raw callback."""

        fetch_raw_callback = AsyncMock(return_value="NOT MODIFIED")
        callback = AsyncMock()
        action = ARWiFiAction(ARWiFiBand.BAND_5G1, True)

        result = await run_action(
            callback,
            action,
            fetch_raw_callback=fetch_raw_callback,
            identity=_identity(_WIFI),
        )

        assert result.success is True
        callback.assert_not_awaited()
        call = fetch_raw_callback.await_args.kwargs
        assert call["endpoint"] is AREndpoint.PUSH_DATA
        assert '"rc_service":"restart_wireless"' in call["request"]
        assert '"wl1_radio":1' in call["request"]

    async def test_disable_via_callback(self) -> None:
        """With no raw callback, the plain callback posts wl{unit}_radio=0."""

        callback = AsyncMock(return_value={"run_service": "restart_wireless"})
        action = ARWiFiAction(ARWiFiBand.BAND_2G1, False)

        result = await run_action(callback, action, identity=_identity(_WIFI))

        assert result.success is True
        call = callback.await_args.kwargs
        assert call["endpoint"] is AREndpoint.PUSH_DATA
        assert '"wl0_radio":0' in call["request"]

    @pytest.mark.parametrize(
        ("band", "identity"),
        [
            (ARWiFiBand.BAND_6G1, _identity(_WIFI)),
            (ARWiFiBand.BAND_2G1, None),
        ],
        ids=["band_not_in_wifi", "no_identity"],
    )
    async def test_fails_without_unit(
        self, band: ARWiFiBand, identity: Any
    ) -> None:
        """A band with no known wl unit fails without a call."""

        callback = AsyncMock()
        result = await run_action(
            callback, ARWiFiAction(band, True), identity=identity
        )

        assert result == ARServiceResult(success=False)
        callback.assert_not_awaited()


class TestRunActionExpire:
    """Cache invalidation after a WiFi action."""

    @pytest.mark.parametrize(
        ("reply", "expected"),
        [
            (
                "NOT MODIFIED",
                [
                    ARWiFiSourceUniversal,
                    ARNetworkSourceUniversal,
                    ARNvramIndexSource(ARNvramIndexType.WL_RADIO, 1),
                ],
            ),
            (None, []),
        ],
        ids=["success", "failure"],
    )
    async def test_expire(
        self, reply: str | None, expected: list[Any]
    ) -> None:
        """Only a successful action expires the radios and their readers."""

        expire = AsyncMock()
        await run_action(
            AsyncMock(),
            ARWiFiAction(ARWiFiBand.BAND_5G1, True),
            fetch_raw_callback=AsyncMock(return_value=reply),
            expire_callback=expire,
            identity=_identity(_WIFI),
        )

        assert [call.args[0] for call in expire.await_args_list] == expected
