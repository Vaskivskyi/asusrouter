"""Tests for the VPN client action module."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.const import AR_CALL_RUN_ACTION
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.firmware import ARFirmware
from asusrouter.modules.nvram import ARNvramType
from asusrouter.modules.service.action import ARServiceResult
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.vpn.client.action import ARVpnClientAction, run_action
from asusrouter.modules.vpn.client.source import ARVpnClientSourceUniversal
from asusrouter.modules.vpn.enums import ARVpnCapability, ARVpnProtocol
from asusrouter.registry import ARCallableRegistry as ARCallReg
from tests.helpers import make_identity

# Real device clientlist (entity-encoded): WG Proton + OVPN, both server 5
_ITEMS = (ARNvramType.VPNC_CLIENTLIST, ARNvramType.VPN_CLIENT_EAS)
_CLIENTLIST = (
    "Proton&#62WireGuard&#625&#62&#62&#621&#625&#62&#62&#620&#620&#62Web"
    "&#60Prtn&#62OpenVPN&#625&#62u&#62p&#621&#626&#62&#62&#620&#620&#62Web"
)


class TestARVpnClientAction:
    """Tests for ARVpnClientAction."""

    def test_stores_fields(self) -> None:
        """Protocol, unit and desired state are stored as given."""

        action = ARVpnClientAction(ARVpnProtocol.WIREGUARD, True, unit=5)
        assert action.protocol is ARVpnProtocol.WIREGUARD
        assert action.unit == 5
        assert action.state is True

    def test_unit_defaults(self) -> None:
        """`unit` defaults to 1 and is keyword-only."""

        assert ARVpnClientAction(ARVpnProtocol.OPENVPN, False).unit == 1

    def test_equality_and_hash(self) -> None:
        """Actions are equal by protocol, unit and state."""

        base = ARVpnClientAction(ARVpnProtocol.WIREGUARD, True, unit=5)
        assert base == ARVpnClientAction(ARVpnProtocol.WIREGUARD, True, unit=5)
        assert hash(base) == hash(
            ARVpnClientAction(ARVpnProtocol.WIREGUARD, True, unit=5)
        )
        assert base != ARVpnClientAction(
            ARVpnProtocol.WIREGUARD, False, unit=5
        )
        assert base != ARVpnClientAction(ARVpnProtocol.WIREGUARD, True, unit=1)
        assert base != ARVpnClientAction(ARVpnProtocol.OPENVPN, True, unit=5)
        assert base != object()

    def test_registered(self) -> None:
        """The action resolves a run_action callable via the registry."""

        assert (
            ARCallReg.get_callable(
                ARVpnClientAction(ARVpnProtocol.WIREGUARD, True),
                AR_CALL_RUN_ACTION,
            )
            is run_action
        )


class TestRunAction:
    """Tests for VPN client run_action."""

    async def test_fusion_rewrites_clientlist(self) -> None:
        """A Fusion device flips the activate flag and runs restart_vpnc."""

        fetch_data_callback = AsyncMock(
            return_value={ARNvramType.VPNC_CLIENTLIST: _CLIENTLIST}
        )
        fetch_raw_callback = AsyncMock(return_value="NOT MODIFIED")
        action = ARVpnClientAction(ARVpnProtocol.WIREGUARD, False, unit=5)

        result = await run_action(
            AsyncMock(),
            action,
            fetch_data_callback=fetch_data_callback,
            fetch_raw_callback=fetch_raw_callback,
        )

        assert result.success is True
        fetch_data_callback.assert_awaited_once_with(_ITEMS)
        push = fetch_raw_callback.await_args.kwargs
        assert push["endpoint"] is AREndpoint.PUSH_DATA
        assert '"rc_service":"stop_vpnc"' in push["request"]
        assert '"vpnc_unit":0' in push["request"]

    @pytest.mark.parametrize(("maximum", "success"), [(1, False), (2, True)])
    async def test_fusion_limit(self, maximum: int, success: bool) -> None:
        """The active profile limit of the device stops the push."""

        fetch_raw_callback = AsyncMock(return_value="NOT MODIFIED")
        result = await run_action(
            AsyncMock(),
            ARVpnClientAction(ARVpnProtocol.WIREGUARD, True, unit=2),
            fetch_data_callback=AsyncMock(
                return_value={
                    ARNvramType.VPNC_CLIENTLIST: (
                        "A>OpenVPN>1>u>p>1>5><B>WireGuard>2>>>0>6>"
                    )
                }
            ),
            fetch_raw_callback=fetch_raw_callback,
            identity=make_identity(
                support={
                    ARSupportType.VPN_CAPABILITIES: {
                        ARVpnCapability.FUSION: True,
                        ARVpnCapability.FUSION_CONNECTIONS: maximum,
                    }
                }
            ),
        )

        assert result.success is success
        assert fetch_raw_callback.await_count == int(success)

    async def test_classic_openvpn(self) -> None:
        """Without a clientlist, OpenVPN uses the per-unit service."""

        fetch_data_callback = AsyncMock(
            return_value={ARNvramType.VPN_CLIENT_EAS: "1,"}
        )
        fetch_raw_callback = AsyncMock(return_value="NOT MODIFIED")
        action = ARVpnClientAction(ARVpnProtocol.OPENVPN, True, unit=2)

        result = await run_action(
            AsyncMock(),
            action,
            fetch_data_callback=fetch_data_callback,
            fetch_raw_callback=fetch_raw_callback,
        )

        assert result.success is True
        request = fetch_raw_callback.await_args.kwargs["request"]
        assert '"rc_service":"start_vpnclient2;start_vpnrouting2"' in request
        assert '"vpn_clientx_eas":"1,2,"' in request

    async def test_classic_openvpn_without_eas_fails(self) -> None:
        """Without the enabled list OpenVPN is not toggled."""

        fetch_raw_callback = AsyncMock()
        result = await run_action(
            AsyncMock(),
            ARVpnClientAction(ARVpnProtocol.OPENVPN, True, unit=2),
            fetch_data_callback=AsyncMock(return_value={}),
            fetch_raw_callback=fetch_raw_callback,
        )

        assert result == ARServiceResult(success=False)
        fetch_raw_callback.assert_not_awaited()

    async def test_classic_list_without_fusion_flag(self) -> None:
        """A pre-Fusion clientlist without the flag keeps the classic path."""

        fetch_raw_callback = AsyncMock(return_value="NOT MODIFIED")

        result = await run_action(
            AsyncMock(),
            ARVpnClientAction(ARVpnProtocol.OPENVPN, True, unit=2),
            fetch_data_callback=AsyncMock(
                return_value={
                    ARNvramType.VPNC_CLIENTLIST: (
                        "Office>PPTP>vpn.example.com>user>pass"
                    ),
                    ARNvramType.VPN_CLIENT_EAS: "",
                }
            ),
            fetch_raw_callback=fetch_raw_callback,
            identity=make_identity(
                support={
                    ARSupportType.VPN_CAPABILITIES: {
                        ARVpnCapability.CLIENT: True
                    }
                }
            ),
        )

        assert result.success is True
        request = fetch_raw_callback.await_args.kwargs["request"]
        assert '"vpn_clientx_eas":"2,"' in request

    async def test_merlin_with_fusion_flag(self) -> None:
        """Merlin toggles the classic client although it sets the flag."""

        fetch_raw_callback = AsyncMock(return_value="NOT MODIFIED")

        result = await run_action(
            AsyncMock(),
            ARVpnClientAction(ARVpnProtocol.OPENVPN, True, unit=2),
            fetch_data_callback=AsyncMock(
                return_value={
                    ARNvramType.VPNC_CLIENTLIST: "",
                    ARNvramType.VPN_CLIENT_EAS: "1,",
                }
            ),
            fetch_raw_callback=fetch_raw_callback,
            identity=make_identity(
                firmware=ARFirmware.from_string("3.0.0.6.102.10_0"),
                support={
                    ARSupportType.VPN_CAPABILITIES: {
                        ARVpnCapability.FUSION: True
                    }
                },
            ),
        )

        assert result.success is True
        request = fetch_raw_callback.await_args.kwargs["request"]
        assert '"rc_service":"start_vpnclient2;start_vpnrouting2"' in request

    async def test_classic_wireguard(self) -> None:
        """Classic WireGuard flips the enable flag with `start_wgc`."""

        fetch_data_callback = AsyncMock(return_value={})
        fetch_raw_callback = AsyncMock(return_value="NOT MODIFIED")
        action = ARVpnClientAction(ARVpnProtocol.WIREGUARD, True, unit=3)

        await run_action(
            AsyncMock(),
            action,
            fetch_data_callback=fetch_data_callback,
            fetch_raw_callback=fetch_raw_callback,
        )

        request = fetch_raw_callback.await_args.kwargs["request"]
        assert '"rc_service":"start_wgc 3;start_vpnrouting0"' in request
        assert '"wgc_enable":1' in request

    async def test_unknown_client_fails(self) -> None:
        """A Fusion device without the target profile fails without a push."""

        fetch_data_callback = AsyncMock(
            return_value={ARNvramType.VPNC_CLIENTLIST: _CLIENTLIST}
        )
        fetch_raw_callback = AsyncMock()
        result = await run_action(
            AsyncMock(),
            ARVpnClientAction(ARVpnProtocol.WIREGUARD, True, unit=9),
            fetch_data_callback=fetch_data_callback,
            fetch_raw_callback=fetch_raw_callback,
        )

        assert result == ARServiceResult(success=False)
        fetch_raw_callback.assert_not_awaited()

    async def test_non_dict_read_uses_classic(self) -> None:
        """A non-dict clientlist read falls back to the classic backend."""

        fetch_data_callback = AsyncMock(return_value="not-a-dict")
        callback = AsyncMock(return_value="NOT MODIFIED")
        action = ARVpnClientAction(ARVpnProtocol.WIREGUARD, True, unit=1)

        result = await run_action(
            callback, action, fetch_data_callback=fetch_data_callback
        )

        assert result.success is True
        assert (
            '"rc_service":"start_wgc 1;start_vpnrouting0"'
            in callback.await_args.kwargs["request"]
        )

    async def test_no_data_callback_fails(self) -> None:
        """Without a data callback no backend is known; nothing is pushed."""

        callback = AsyncMock()
        result = await run_action(
            callback, ARVpnClientAction(ARVpnProtocol.WIREGUARD, True)
        )

        assert result == ARServiceResult(success=False)
        callback.assert_not_awaited()

    async def test_unsupported_protocol_fails(self) -> None:
        """A classic protocol without a toggle fails without a push."""

        fetch_data_callback = AsyncMock(return_value={})
        fetch_raw_callback = AsyncMock()
        result = await run_action(
            AsyncMock(),
            ARVpnClientAction(ARVpnProtocol.PPTP, True),
            fetch_data_callback=fetch_data_callback,
            fetch_raw_callback=fetch_raw_callback,
        )

        assert result == ARServiceResult(success=False)
        fetch_raw_callback.assert_not_awaited()

    async def test_falls_back_to_callback(self) -> None:
        """Without a raw callback the plain callback posts the request."""

        fetch_data_callback = AsyncMock(
            return_value={ARNvramType.VPN_CLIENT_EAS: "1,3,"}
        )
        callback = AsyncMock(return_value="NOT MODIFIED")
        action = ARVpnClientAction(ARVpnProtocol.OPENVPN, False, unit=1)

        result = await run_action(
            callback, action, fetch_data_callback=fetch_data_callback
        )

        assert result.success is True
        callback.assert_awaited_once()
        request = callback.await_args.kwargs["request"]
        assert '"rc_service":"stop_vpnclient1;start_vpnrouting1"' in request
        assert '"vpn_clientx_eas":"3,"' in request


class TestRunActionExpire:
    """Cache invalidation after a VPN client action."""

    @pytest.mark.parametrize(
        ("reply", "expected"),
        [
            (
                "NOT MODIFIED",
                [ARVpnClientSourceUniversal, *_ITEMS],
            ),
            (None, []),
        ],
        ids=["success", "failure"],
    )
    async def test_expire(
        self, reply: str | None, expected: list[Any]
    ) -> None:
        """Only a successful action expires the clients and the items read."""

        expire = AsyncMock()
        await run_action(
            AsyncMock(),
            ARVpnClientAction(ARVpnProtocol.WIREGUARD, False, unit=5),
            fetch_data_callback=AsyncMock(
                return_value={ARNvramType.VPNC_CLIENTLIST: _CLIENTLIST}
            ),
            fetch_raw_callback=AsyncMock(return_value=reply),
            expire_callback=expire,
        )

        assert [call.args[0] for call in expire.await_args_list] == expected
