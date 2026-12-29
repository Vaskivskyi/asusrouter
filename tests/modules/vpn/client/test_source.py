"""Tests for the VPN client data source."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

from asusrouter.const import AR_CALL_FETCH_STATE
from asusrouter.modules.clock import source as clock_source
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.firmware import ARFirmware
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.vpn.client.source import (
    ARVpnClientSource,
    ARVpnClientSourceUniversal,
    fetch_state,
    translate_state,
)
from asusrouter.modules.vpn.enums import (
    ARVpnCapability,
    ARVpnClientField,
    ARVpnProtocol,
)
from asusrouter.registry import ARCallableRegistry as ARCallReg
from tests.helpers import make_identity


class TestGetState:
    """Tests for fetch_state."""

    async def test_fusion_skips_vpn_cgi(self) -> None:
        """When a clientlist is present, the classic vpn.cgi is not fetched."""

        callback = AsyncMock(return_value={"vpnc_clientlist": "x"})
        fetch_data = AsyncMock()
        await fetch_state(
            callback,
            ARVpnClientSourceUniversal,
            fetch_data_callback=fetch_data,
            identity=ARDeviceIdentity(),
        )

        request = callback.await_args.kwargs["request"]
        assert callback.await_args.kwargs["endpoint"] is AREndpoint.FETCH_DATA
        assert "get_vpnc_status()" in request
        assert "vpnc_clientlist" in request
        assert "vpn_client1_state" in request  # classic keys fetched too
        callback.assert_awaited_once()
        fetch_data.assert_not_awaited()  # no stamps, no clock

    async def test_classic_fetches_vpn_cgi(self) -> None:
        """Without a clientlist, the classic vpn.cgi status is fetched too."""

        callback = AsyncMock(side_effect=[{}, {"vpn_client1_status": "None"}])
        data = await fetch_state(callback, ARVpnClientSourceUniversal)

        assert callback.await_count == 2
        assert (
            callback.await_args.kwargs["endpoint"]
            is AREndpoint.FETCH_VPN_STATUS
        )
        assert "_vpn_status" in data

    async def test_classic_list_without_fusion_flag(self) -> None:
        """A pre-Fusion 5-column clientlist keeps the classic vpn.cgi path."""

        callback = AsyncMock(
            side_effect=[
                {"vpnc_clientlist": "Office>PPTP>vpn.example.com>user>pass"},
                {},
            ]
        )
        await fetch_state(
            callback,
            ARVpnClientSourceUniversal,
            identity=make_identity(
                support={
                    ARSupportType.VPN_CAPABILITIES: {
                        ARVpnCapability.CLIENT: True
                    }
                }
            ),
        )

        assert (
            callback.await_args.kwargs["endpoint"]
            is AREndpoint.FETCH_VPN_STATUS
        )

    async def test_merlin_with_fusion_flag(self) -> None:
        """Merlin reads the classic clients although it sets the flag."""

        identity = make_identity(
            firmware=ARFirmware.from_string("3.0.0.6.102.10_0"),
            support={
                ARSupportType.VPN_CAPABILITIES: {ARVpnCapability.FUSION: True}
            },
        )
        callback = AsyncMock(
            side_effect=[
                {
                    "vpnc_clientlist": "",
                    "vpn_client1_state": "2",
                    "wgc1_enable": "1",
                },
                {},
            ]
        )
        data = await fetch_state(
            callback, ARVpnClientSourceUniversal, identity=identity
        )

        assert (
            callback.await_args.kwargs["endpoint"]
            is AREndpoint.FETCH_VPN_STATUS
        )
        assert set(translate_state(data, identity=identity)) == {
            ARVpnProtocol.OPENVPN,
            ARVpnProtocol.WIREGUARD,
        }

    async def test_classic_reads_clock(self) -> None:
        """The classic stamps need the device clock, so it is read."""

        fetch_data = AsyncMock()
        await fetch_state(
            AsyncMock(side_effect=[{}, {}]),
            ARVpnClientSourceUniversal,
            fetch_data_callback=fetch_data,
            identity=ARDeviceIdentity(),
        )

        fetch_data.assert_awaited_once_with(
            clock_source.ARClockSourceUniversal
        )


class TestTranslateState:
    """Tests for translate_state."""

    def test_non_dict(self) -> None:
        """Non-dict raw data yields an empty result."""

        assert translate_state(None) == {}

    def test_delegates_to_fusion(self) -> None:
        """A clientlist routes to the Fusion backend."""

        data = {"vpnc_clientlist": "P>OpenVPN>3>u>p>1>6>>>0>0>Web"}
        result = translate_state(data)
        assert set(result) == {ARVpnProtocol.OPENVPN}

    def test_delegates_to_classic(self) -> None:
        """No clientlist routes to the classic per-unit backend."""

        data = {"vpn_client1_state": "2", "vpn_client1_desc": "C"}
        result = translate_state(data)
        assert set(result) == {ARVpnProtocol.OPENVPN}
        profile = result[ARVpnProtocol.OPENVPN][1]
        assert profile[ARVpnClientField.NAME] == "C"

    def test_classic_uses_device_zone(self) -> None:
        """The classic stamps take the device clock's offset."""

        zone = timezone(timedelta(hours=2))
        identity = ARDeviceIdentity()
        identity.update_device_time(datetime(2024, 1, 2, tzinfo=zone))
        data = {
            "vpn_client1_state": "2",
            "_vpn_status": {
                "vpn_client1_status": "Updated,2024-01-02 03:04:05>END"
            },
        }

        profile = translate_state(data, identity=identity)[
            ARVpnProtocol.OPENVPN
        ][1]
        assert profile[ARVpnClientField.CONNECTED_SINCE] == datetime(
            2024, 1, 2, 3, 4, 5, tzinfo=zone
        )


class TestRegistration:
    """Tests for source registration."""

    def test_registered(self) -> None:
        """The source resolves a fetch_state callable via the registry."""

        assert (
            ARCallReg.get_callable(ARVpnClientSource(), AR_CALL_FETCH_STATE)
            is fetch_state
        )
