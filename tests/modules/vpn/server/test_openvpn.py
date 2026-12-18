"""Tests for the OpenVPN server backend."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.common.command import ARService
from asusrouter.modules.firmware import ARFirmware
from asusrouter.modules.vpn.enums import (
    ARVpnError,
    ARVpnPeerField,
    ARVpnServerField,
    ARVpnState,
)
from asusrouter.modules.vpn.server import openvpn as ovpn
from asusrouter.tools.identifiers import (
    IpAddress,
    IpInterface,
    Password,
    Username,
)
from tests.helpers import make_identity

# Server settings + one account, mirroring the real nvram shape
_DATA: dict[str, Any] = {
    "VPNServer_enable": "1",
    "vpn_server_unit": "1",
    "vpn_server1_state": "2",
    "vpn_server1_errno": "0",
    "vpn_server2_state": "",
    "vpn_server_port": "1194",
    "vpn_server_proto": "tcp-server",
    "vpn_server_if": "tun",
    "vpn_server_crypt": "tls",
    "vpn_server_igncrt": "0",
    "vpn_server_sn": "10.8.0.0",
    "vpn_server_nm": "255.255.255.0",
    "vpn_server_dhcp": "1",
    "vpn_server_r1": "192.168.1.50",
    "vpn_server_r2": "192.168.1.55",
    "vpn_server_local": "10.8.0.1",
    "vpn_server_remote": "10.8.0.2",
    # HTML-encoded `<dave>` account
    "vpn_serverx_clientlist": "&#60dave&#62",
}


class TestServerEnabled:
    """Tests for server_enabled."""

    @pytest.mark.parametrize(
        ("value", "expected"),
        [("1", True), ("0", False), (None, False)],
    )
    def test_flag(self, value: Any, expected: bool) -> None:
        """VPNServer_enable drives the flag."""

        assert ovpn.server_enabled({"VPNServer_enable": value}) is expected


_LIVE = {ARVpnPeerField.STATE: ARVpnState.CONNECTED}


def _live(vpn_ip: str, remote_ip: str, port: int) -> dict[ARVpnPeerField, Any]:
    """Build the expected live fields of a connected client."""

    return {
        **_LIVE,
        ARVpnPeerField.ADDRESS: [IpInterface(f"{vpn_ip}/32")],
        ARVpnPeerField.REMOTE_ADDRESS: IpAddress(remote_ip),
        ARVpnPeerField.REMOTE_PORT: port,
    }


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        pytest.param(
            (
                '<?xml version="1.0" ?>\n<vpnserver>\n'
                "203.0.113.23:15620 10.8.0.2 dave\n\n</vpnserver>"
            ),
            {"dave": _live("10.8.0.2", "203.0.113.23", 15620)},
            id="one",
        ),
        pytest.param(
            (
                "<vpnserver>\n1.2.3.4:5 10.0.0.2 a\n6.7.8.9:1 10.0.0.3 b\n"
                "</vpnserver>"
            ),
            {
                "a": _live("10.0.0.2", "1.2.3.4", 5),
                "b": _live("10.0.0.3", "6.7.8.9", 1),
            },
            id="two",
        ),
        pytest.param("<vpnserver>\n\n</vpnserver>", {}, id="empty"),
        pytest.param(
            "<vpnserver>\nonly two\n</vpnserver>", {}, id="malformed"
        ),
        pytest.param(
            "1.2.3.4:5 10.0.0.2 a",
            {"a": _live("10.0.0.2", "1.2.3.4", 5)},
            id="no_tag",
        ),
        pytest.param(None, {}, id="none"),
        pytest.param("", {}, id="blank"),
    ],
)
def test_read_client_status(
    content: str | None, expected: dict[str, dict[ARVpnPeerField, Any]]
) -> None:
    """The status payload parses into live fields keyed by client name."""

    assert ovpn.read_client_status(content) == expected


class TestNvramItems:
    """Tests for nvram_items."""

    def test_contains(self) -> None:
        """Items cover the enable flag, settings and per-unit state."""

        keys = [item.as_hook()[1] for item in ovpn.nvram_items()]
        assert "VPNServer_enable" in keys
        assert "vpn_serverx_clientlist" in keys
        assert "vpn_server1_state" in keys
        assert "vpn_server2_errno" in keys


class TestClients:
    """Tests for _clients account parsing."""

    def test_encoded_with_password(self) -> None:
        """An encoded `<user>pass` list parses to name + password."""

        result = ovpn._clients("&#60alice&#62secret&#60bob&#62")
        assert list(result) == [Username("alice"), Username("bob")]
        assert all(isinstance(name, Username) for name in result)
        assert result["alice"][ARVpnPeerField.NAME] == "alice"
        assert isinstance(result["alice"][ARVpnPeerField.PASSWORD], Password)
        assert result["bob"][ARVpnPeerField.NAME] == "bob"
        assert ARVpnPeerField.PASSWORD not in result["bob"]

    def test_empty(self) -> None:
        """An empty list yields nothing."""

        assert ovpn._clients("") == {}
        assert ovpn._clients(None) == {}

    def test_skips_account_without_name(self) -> None:
        """An account row without a name is dropped."""

        assert ovpn._clients("&#60&#62secret") == {}


class TestLiveFields:
    """Tests for _live_fields."""

    def test_full(self) -> None:
        """Address and remote (ip:port) map to typed fields."""

        fields = ovpn._live_fields("10.8.0.2", "203.0.113.23:15620")
        assert fields == _live("10.8.0.2", "203.0.113.23", 15620)

    def test_remote_without_port(self) -> None:
        """A remote with no port maps only the address."""

        fields = ovpn._live_fields("10.8.0.2", "203.0.113.23")
        assert fields[ARVpnPeerField.REMOTE_ADDRESS] == IpAddress(
            "203.0.113.23"
        )
        assert ARVpnPeerField.REMOTE_PORT not in fields

    def test_unparsable(self) -> None:
        """Unparsable address and remote leave only STATE."""

        assert ovpn._live_fields("x", "y") == _LIVE


class TestApplyStatus:
    """Tests for _apply_status."""

    def test_marks_and_appends(self) -> None:
        """Listed accounts are enriched; unlisted connected are appended."""

        clients = {
            Username("alice"): {ARVpnPeerField.NAME: "alice"},
            Username("bob"): {ARVpnPeerField.NAME: "bob"},
        }
        connected = {
            Username("carol"): {
                **_LIVE,
                ARVpnPeerField.ADDRESS: [IpInterface("10.8.0.5/32")],
            },
            Username("alice"): dict(_LIVE),
        }
        result = ovpn._apply_status(clients, connected)

        assert list(result) == ["alice", "bob", "carol"]
        assert result["alice"][ARVpnPeerField.STATE] is ARVpnState.CONNECTED
        assert ARVpnPeerField.STATE not in result["bob"]
        assert result["carol"][ARVpnPeerField.NAME] == "carol"
        assert result["carol"][ARVpnPeerField.ADDRESS] == [
            IpInterface("10.8.0.5/32")
        ]


class TestTranslate:
    """Tests for translate."""

    def test_active_unit(self) -> None:
        """The active unit carries settings, enable and accounts."""

        result = ovpn.translate(_DATA)
        server = result[1]

        assert server[ARVpnServerField.STATE] is ARVpnState.CONNECTED
        assert server[ARVpnServerField.ERRNO] is ARVpnError.NONE
        assert server[ARVpnServerField.ENABLED] is True
        assert server[ARVpnServerField.PORT] == 1194
        assert server[ARVpnServerField.PROTOCOL] == "tcp-server"
        assert server[ARVpnServerField.IGNORE_CERTIFICATE] is False
        assert server[ARVpnServerField.DHCP] is True
        assert server[ARVpnServerField.POOL_START] == IpAddress("192.168.1.50")
        assert server[ARVpnServerField.LOCAL_ADDRESS] == IpAddress("10.8.0.1")
        assert list(server[ARVpnServerField.CLIENTS]) == ["dave"]

    def test_inactive_unit_dropped(self) -> None:
        """The empty second unit is dropped from the result."""

        assert set(ovpn.translate(_DATA)) == {1}

    def test_inactive_unit_state_only(self) -> None:
        """A non-active unit with state gets state but no settings."""

        data = {
            "VPNServer_enable": "1",
            "vpn_server_unit": "1",
            "vpn_server1_state": "2",
            "vpn_server2_state": "0",
            "vpn_server_port": "1194",
        }
        result = ovpn.translate(data)
        assert result[2] == {ARVpnServerField.STATE: ARVpnState.DISCONNECTED}
        assert ARVpnServerField.PORT not in result[2]

    def test_live_status_merged(self) -> None:
        """Connected status enriches the matching account."""

        data = dict(_DATA)
        data[ovpn.CLIENT_STATUS_KEY] = (
            "<vpnserver>\n203.0.113.23:15620 10.8.0.2 dave\n</vpnserver>"
        )
        client = ovpn.translate(data)[1][ARVpnServerField.CLIENTS]["dave"]
        assert client[ARVpnPeerField.STATE] is ARVpnState.CONNECTED

    def test_connected_unlisted_accounts_sorted(self) -> None:
        """Connected clients missing from the list are added by name."""

        data = dict(_DATA)
        data[ovpn.CLIENT_STATUS_KEY] = (
            "<vpnserver>\n1.2.3.4:5 10.8.0.3 zed\n"
            "1.2.3.4:6 10.8.0.4 amy\n</vpnserver>"
        )
        clients = ovpn.translate(data)[1][ARVpnServerField.CLIENTS]
        assert list(clients) == [
            Username("dave"),
            Username("amy"),
            Username("zed"),
        ]
        assert clients[Username("amy")][ARVpnPeerField.NAME] == "amy"
        assert isinstance(clients[Username("amy")][ARVpnPeerField.NAME], str)


_MODERN = ARFirmware(major=(3, 0, 0, 4), minor=388, build=0)


@pytest.mark.parametrize(
    ("firmware", "expected"),
    [
        pytest.param(None, True, id="no_identity"),
        pytest.param(ARFirmware(), True, id="unknown"),
        pytest.param(
            ARFirmware(
                major=(3, 0, 0, 4), minor=386, build=0, revision="beta"
            ),
            True,
            id="merlin",
        ),
        pytest.param(
            ARFirmware.from_nvram("3.0.0.4", "388.8", "2"),
            True,
            id="merlin_release",
        ),
        pytest.param(
            ARFirmware(major=(3, 0, 0, 4), minor=384, build=0),
            True,
            id="stock_below_388",
        ),
        pytest.param(_MODERN, False, id="modern_stock"),
    ],
)
def test_is_legacy(firmware: ARFirmware | None, expected: bool) -> None:
    """Non-stock or pre-388 firmware uses the legacy per-unit services."""

    identity = None if firmware is None else make_identity(firmware=firmware)
    assert ovpn._is_legacy(identity) is expected


@pytest.mark.parametrize(
    ("unit", "state", "firmware", "services", "arguments"),
    [
        pytest.param(
            2, True, None, ["start_vpnserver2"], {"id": 2}, id="legacy_on"
        ),
        pytest.param(
            1, False, None, ["stop_vpnserver1"], {"id": 1}, id="legacy_off"
        ),
        pytest.param(
            1,
            True,
            _MODERN,
            [
                ARService.OPENVPN_RESTART,
                ARService.CHPASS_RESTART,
                ARService.SAMBA_RESTART,
                ARService.DNS_RESTART,
            ],
            {"VPNServer_enable": 1, "id": 1},
            id="modern_on",
        ),
        pytest.param(
            1,
            False,
            _MODERN,
            [
                ARService.OPENVPN_STOP,
                ARService.SAMBA_RESTART,
                ARService.DNS_RESTART,
            ],
            {"VPNServer_enable": 0, "id": 1},
            id="modern_off",
        ),
    ],
)
def test_build_toggle_payload(
    unit: int,
    state: bool,
    firmware: ARFirmware | None,
    services: list[Any],
    arguments: dict[str, Any],
) -> None:
    """Legacy firmware toggles per unit; modern chains restarts + the flag."""

    identity = None if firmware is None else make_identity(firmware=firmware)
    assert ovpn.build_toggle_payload(unit, state, identity) == (
        services,
        arguments,
    )


_MERLIN = ARFirmware.from_nvram("3.0.0.4", "388.8", "2")


@pytest.mark.parametrize(
    ("firmware", "expected"),
    [
        pytest.param(None, False, id="no_identity"),
        pytest.param(_MODERN, False, id="stock"),
        pytest.param(_MERLIN, True, id="merlin"),
        pytest.param(
            ARFirmware.from_nvram("3.0.0.4", "388.13", "2-gnuton1"),
            True,
            id="gnuton",
        ),
    ],
)
def test_uses_start_list(firmware: ARFirmware | None, expected: bool) -> None:
    """Merlin and Gnuton switch each server by the start list."""

    identity = None if firmware is None else make_identity(firmware=firmware)
    assert ovpn.uses_start_list(identity) is expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, set()),
        ("", set()),
        ("1,", {1}),
        ("2,", {2}),
        ("1,2,", {1, 2}),
        ("1,5,", {1}),
    ],
)
def test_started_units(raw: Any, expected: set[int]) -> None:
    """The start list is read digit by digit, known units only."""

    assert ovpn.started_units(raw) == expected


class TestStartList:
    """Merlin: each server is on/off by `vpn_serverx_start`."""

    @pytest.mark.parametrize(
        ("start", "expected"),
        [("", False), ("2,", True)],
    )
    def test_server_enabled(self, start: str, expected: bool) -> None:
        """The start list decides, not the global switch."""

        data = {"VPNServer_enable": "1", "vpn_serverx_start": start}
        identity = make_identity(firmware=_MERLIN)

        assert ovpn.server_enabled(data, identity) is expected

    def test_translate_per_unit(self) -> None:
        """Every unit is on/off by the start list."""

        data = {
            **_DATA,
            "VPNServer_enable": "1",
            "vpn_serverx_start": "2,",
        }
        result = ovpn.translate(data, make_identity(firmware=_MERLIN))

        assert result[1][ARVpnServerField.ENABLED] is False
        assert result[1][ARVpnServerField.PORT] == 1194
        assert result[2] == {ARVpnServerField.ENABLED: True}

    @pytest.mark.parametrize(
        ("unit", "state", "started", "services", "start"),
        [
            pytest.param(
                1,
                True,
                {2},
                [ARService.CHPASS_RESTART, "restart_vpnserver1"],
                "1,2,",
                id="on",
            ),
            pytest.param(
                2, False, {1, 2}, ["stop_vpnserver2"], "1,", id="off"
            ),
            pytest.param(
                1,
                True,
                None,
                [ARService.CHPASS_RESTART, "restart_vpnserver1"],
                "1,",
                id="no_list",
            ),
        ],
    )
    def test_build_toggle_payload(
        self,
        unit: int,
        state: bool,
        started: set[int] | None,
        services: list[Any],
        start: str,
    ) -> None:
        """The toggle updates the start list and runs the unit service."""

        identity = make_identity(firmware=_MERLIN)

        assert ovpn.build_toggle_payload(
            unit, state, identity, started=started
        ) == (
            services,
            {
                "VPNServer_enable": int(state),
                "vpn_serverx_start": start,
                "id": unit,
            },
        )
