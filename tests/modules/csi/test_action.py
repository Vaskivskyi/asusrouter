"""Tests for the CSI actions."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from asusrouter.modules.csi.action import (
    ARCsiStartAction,
    ARCsiStopAction,
    run_start,
    run_stop,
)
from asusrouter.modules.csi.models import ARCsiTarget
from asusrouter.modules.csi.source import ARCsiSourceUniversal
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.nvram import ARNvramIndexSource, ARNvramIndexType
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import IpAddress
from tests.helpers import pushed_payload, service_poster

from .helpers import MAC, MAC_OTHER

HOST = IpAddress.from_value("192.0.2.10")
IFNAME = ARNvramIndexSource(ARNvramIndexType.WL_IFNAME, 1)


def _action(
    band: ARWiFiBand = ARWiFiBand.BAND_5G1, port: int = 12345
) -> ARCsiStartAction:
    """Build a start action."""

    return ARCsiStartAction(
        target=ARCsiTarget(mac=MAC, band=band), host=HOST, port=port
    )


def _identity(wifi: Any) -> MagicMock:
    """Build an identity mock with the radios."""

    identity = MagicMock(spec=ARDeviceIdentity)
    identity.wifi = wifi
    return identity


def test_action_key() -> None:
    """Start actions differ by the target and the receiver."""

    other = ARCsiStartAction(
        target=ARCsiTarget(mac=MAC_OTHER, band=ARWiFiBand.BAND_5G1),
        host=HOST,
        port=12345,
    )

    assert _action() == _action()
    assert _action() != _action(port=1)
    assert _action() != other


class TestRunStart:
    """Tests for run_start."""

    @pytest.mark.parametrize(
        ("band", "radio"),
        [(ARWiFiBand.BAND_2G1, 23), (ARWiFiBand.BAND_5G1, 22)],
    )
    async def test_starts(self, band: ARWiFiBand, radio: int) -> None:
        """The monitor is started on the radio of the target."""

        callback = service_poster("start_csi_monitor")
        expire = AsyncMock()
        result = await run_start(
            callback,
            _action(band),
            fetch_data_callback=AsyncMock(return_value={IFNAME: "wl1"}),
            expire_callback=expire,
            identity=_identity({band: 1}),
        )

        assert result.success is True
        payload = pushed_payload(callback)
        assert payload["rc_service"] == "start_csi_monitor"
        assert {
            key: value
            for key, value in payload.items()
            if key.startswith("csi_")
        } == {
            "csi_dst_ip_addr": "192.0.2.10",
            "csi_dst_udp_port": 12345,
            "csi_enable": 1,
            "csi_ifname": "wl1",
            "csi_netlink_id": radio,
            "csi_sta_mac": MAC.as_asus(),
        }
        expire.assert_any_await(ARCsiSourceUniversal)

    @pytest.mark.parametrize(
        ("band", "wifi", "ifname"),
        [
            (ARWiFiBand.BAND_5G1, None, "wl1"),
            (ARWiFiBand.BAND_5G1, {ARWiFiBand.BAND_2G1: 1}, "wl1"),
            (ARWiFiBand.BAND_6G1, {ARWiFiBand.BAND_6G1: 1}, "wl1"),
            (ARWiFiBand.BAND_5G1, {ARWiFiBand.BAND_5G1: 1}, ""),
        ],
        ids=["no_radios", "other_radio", "6ghz", "no_interface"],
    )
    async def test_refused(
        self, band: ARWiFiBand, wifi: Any, ifname: str
    ) -> None:
        """Nothing is sent without a usable radio."""

        callback = AsyncMock()
        result = await run_start(
            callback,
            _action(band),
            fetch_data_callback=AsyncMock(return_value={IFNAME: ifname}),
            identity=_identity(wifi),
        )

        assert result.success is False
        callback.assert_not_awaited()


class TestRunStop:
    """Tests for run_stop."""

    async def test_stops(self) -> None:
        """The monitor is stopped and disabled."""

        callback = service_poster("stop_csi_monitor")
        expire = AsyncMock()
        result = await run_stop(
            callback, ARCsiStopAction(), expire_callback=expire
        )

        assert result.success is True
        payload = pushed_payload(callback)
        assert payload["rc_service"] == "stop_csi_monitor"
        assert payload["csi_enable"] == 0
        expire.assert_any_await(ARCsiSourceUniversal)

    async def test_failed(self) -> None:
        """A failed run keeps the cached state."""

        expire = AsyncMock()
        result = await run_stop(
            AsyncMock(return_value=None),
            ARCsiStopAction(),
            expire_callback=expire,
        )

        assert result.success is False
        expire.assert_not_awaited()
