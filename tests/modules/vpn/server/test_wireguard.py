"""Tests for the WireGuard server backend."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import patch

import pytest

from asusrouter.modules.common.command import ARService
from asusrouter.modules.vpn.enums import (
    ARVpnPeerField,
    ARVpnProtocol,
    ARVpnServerField,
    ARVpnState,
)
from asusrouter.modules.vpn.server import wireguard as wg
from asusrouter.tools.identifiers import IpAddress, IpInterface, Password

# Server settings + one peer, mirroring the real (encoded) nvram shape
_DATA: dict[str, Any] = {
    "wgs_enable": "1",
    "wgs_addr": "10.9.0.1/24",
    "wgs_port": "443",
    "wgs_dns": "1",
    "wgs_nat6": "1",
    "wgs_psk": "1",
    "wgs_alive": "25",
    "wgs_lanaccess": "1",
    "wgs_pub": "PUBKEYVALUE=",
    "wgs_priv": "PRIVKEYVALUE=",
    "wgs1_c1_enable": "1",
    "wgs1_c1_name": "My%2FPeer",
    "wgs1_c1_addr": "10%2E9%2E0%2E24%2F32",
    "wgs1_c1_aips": "10%2E9%2E0%2E24%2F32",
    "wgs1_c1_caips": "0%2E0%2E0%2E0%2F0",
    wg.HOOK.value: {"client_status": [{"index": 1, "status": 1}]},
}

_NOW = datetime(2026, 1, 2, 12, 0, 0, tzinfo=UTC)

# The raw reply: a wrapper with the unquoted `wg show` text in it
_STATS = """{
"nvram_dump-wgs.log":interface: wgs1
  public key: SERVERKEY=
  private key: (hidden)
  listening port: 443

peer: PEERKEY+2/=
  preshared key: (hidden)
  endpoint: 192.0.2.20:49303
  allowed ips: 10.9.0.25/32
  latest handshake: 1 minute, 3 seconds ago. (sec:63)
  transfer: 1.50 GiB received, 512.00 KiB sent

peer: PEERKEY+1/=
  preshared key: (hidden)
  allowed ips: 10.9.0.24/32
}
"""


class TestDecode:
    """Tests for the URL-decode helpers."""

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("My%2FPeer", "My/Peer"),
            ("plain", "plain"),
            (None, None),
            ("", None),
        ],
    )
    def test_decode(self, value: Any, expected: Any) -> None:
        """Percent-encoded strings decode; empty/None yield None."""

        assert wg._decode(value) == expected

    def test_decode_interfaces(self) -> None:
        """Encoded interface lists decode and parse."""

        result = wg._decode_interfaces("10%2E0%2E0%2E1%2F32")
        assert [str(i) for i in result] == ["10.0.0.1/32"]

    def test_decode_interfaces_none(self) -> None:
        """None decodes to an empty list."""

        assert wg._decode_interfaces(None) == []


class TestNvramItems:
    """Tests for nvram_items."""

    def test_contains_settings_and_peers(self) -> None:
        """Items cover settings plus every peer slot."""

        keys = [item.as_hook()[1] for item in wg.nvram_items()]
        assert "wgs_enable" in keys
        assert "wgs_priv" in keys
        assert "wgs1_c1_name" in keys
        assert f"wgs1_c{wg.MAX_PEERS}_caips" in keys
        assert f"wgs1_c{wg.MAX_PEERS}_pub" in keys


@pytest.mark.parametrize(
    ("value", "address", "port"),
    [
        ("192.0.2.20:49303", "192.0.2.20", 49303),
        ("[2001:db8::1]:51820", "2001:db8::1", 51820),
        ("192.0.2.20:x", "192.0.2.20", None),
        ("(none)", None, None),
    ],
)
def test_read_endpoint(
    value: str, address: str | None, port: int | None
) -> None:
    """The endpoint splits into the address and port."""

    fields = wg._read_endpoint(value)
    assert fields.get(
        ARVpnPeerField.REMOTE_ADDRESS
    ) == IpAddress.from_value_safe(address)
    assert fields.get(ARVpnPeerField.REMOTE_PORT) == port


def test_read_handshake() -> None:
    """The age in seconds becomes a time, other text is skipped."""

    assert wg._read_handshake("1 minute ago. (sec:60)", _NOW) == {
        ARVpnPeerField.LATEST_HANDSHAKE: _NOW - timedelta(seconds=60)
    }
    assert wg._read_handshake("Now", _NOW) == {
        ARVpnPeerField.LATEST_HANDSHAKE: _NOW
    }
    assert wg._read_handshake("1 minute ago", _NOW) == {}


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [
        ("148", "B", 148),
        ("177.94", "KiB", 182211),
        ("1.00", "MiB", 2**20),
        ("1.50", "GiB", 3 * 2**29),
        ("2.00", "TiB", 2**41),
    ],
)
def test_read_size(value: str, unit: str, expected: int) -> None:
    """Every unit of the `wg show` text reads as bytes."""

    assert wg._read_size(value, unit) == expected


def test_read_transfer() -> None:
    """The peer downloads what the router sends, other text is skipped."""

    assert wg._read_transfer("1.00 KiB received, 148 B sent") == {
        ARVpnPeerField.DOWNLOAD: 148,
        ARVpnPeerField.RX: 1024,
        ARVpnPeerField.TX: 148,
        ARVpnPeerField.UPLOAD: 1024,
    }
    assert wg._read_transfer("nothing") == {}


class TestReadStats:
    """Tests for read_stats."""

    @pytest.mark.parametrize("content", [None, "", "{}", 42])
    def test_no_peers(self, content: Any) -> None:
        """A reply without peers yields nothing."""

        assert wg.read_stats(content, _NOW) == {}

    def test_peers(self) -> None:
        """Peers are keyed by public key, never connected ones are empty."""

        assert wg.read_stats(_STATS, _NOW) == {
            "PEERKEY+2/=": {
                ARVpnPeerField.REMOTE_ADDRESS: IpAddress("192.0.2.20"),
                ARVpnPeerField.REMOTE_PORT: 49303,
                ARVpnPeerField.LATEST_HANDSHAKE: _NOW - timedelta(seconds=63),
                ARVpnPeerField.DOWNLOAD: 2**19,
                ARVpnPeerField.RX: 3 * 2**29,
                ARVpnPeerField.TX: 2**19,
                ARVpnPeerField.UPLOAD: 3 * 2**29,
            },
            "PEERKEY+1/=": {},
        }


@pytest.mark.parametrize(
    ("data", "expected"),
    [({"wgs_enable": "1"}, True), ({"wgs_enable": "0"}, False), ({}, False)],
)
def test_server_enabled(data: dict[str, Any], expected: bool) -> None:
    """Only an enabled server counts."""

    assert wg.server_enabled(data) is expected


@pytest.mark.parametrize("previous", [None, {}, "text"])
def test_previous_peers_missing(previous: Any) -> None:
    """No previous result has no peers."""

    assert wg._previous_peers(previous) == {}


def test_previous_peers() -> None:
    """The peers come from the WireGuard server."""

    peers = {1: {ARVpnPeerField.RX: 1}}
    previous = {
        ARVpnProtocol.WIREGUARD: {wg.UNIT: {ARVpnServerField.CLIENTS: peers}}
    }
    assert wg._previous_peers(previous) == peers


@pytest.mark.parametrize(
    ("shift", "kept"), [(-5, True), (0, True), (5, True), (6, False)]
)
def test_keep_handshake(shift: int, kept: bool) -> None:
    """The same handshake keeps its time, a new one replaces it."""

    latest = _NOW + timedelta(seconds=shift)
    peer = {ARVpnPeerField.LATEST_HANDSHAKE: latest}
    wg._keep_handshake(peer, {ARVpnPeerField.LATEST_HANDSHAKE: _NOW})
    assert peer[ARVpnPeerField.LATEST_HANDSHAKE] == (_NOW if kept else latest)


def test_keep_handshake_missing() -> None:
    """A handshake no longer reported is not brought back."""

    peer: dict[ARVpnPeerField, Any] = {}
    wg._keep_handshake(peer, {ARVpnPeerField.LATEST_HANDSHAKE: _NOW})
    assert peer == {}


class TestPeerStatus:
    """Tests for _peer_status."""

    def test_non_dict_hook(self) -> None:
        """A missing/invalid hook yields no status."""

        assert wg._peer_status({}) == {}

    def test_maps_states(self) -> None:
        """Status 1 -> CONNECTED, otherwise DISCONNECTED; bad index skipped."""

        data = {
            wg.HOOK.value: {
                "client_status": [
                    {"index": 1, "status": 1},
                    {"index": 2, "status": 0},
                    {"index": None, "status": 1},
                ]
            }
        }
        assert wg._peer_status(data) == {
            1: ARVpnState.CONNECTED,
            2: ARVpnState.DISCONNECTED,
        }


class TestPeer:
    """Tests for _peer."""

    def test_empty_slot(self) -> None:
        """An empty slot returns None."""

        assert wg._peer({}, 5, {}) is None

    def test_populated_without_status(self) -> None:
        """A peer with no live status omits STATE."""

        peer = wg._peer(_DATA, 1, {})
        assert peer is not None
        assert ARVpnPeerField.STATE not in peer

    def test_populated_with_status(self) -> None:
        """A peer with live status carries STATE."""

        peer = wg._peer(_DATA, 1, {1: ARVpnState.CONNECTED})
        assert peer[ARVpnPeerField.STATE] is ARVpnState.CONNECTED


class TestTranslate:
    """Tests for translate."""

    def test_no_settings(self) -> None:
        """No server settings yields an empty result."""

        assert wg.translate({}) == {}

    def test_full(self) -> None:
        """A full payload maps server fields, keys, and the decoded peer."""

        server = wg.translate(_DATA)[wg.UNIT]

        assert server[ARVpnServerField.ENABLED] is True
        assert server[ARVpnServerField.ADDRESS] == IpInterface("10.9.0.1/24")
        assert server[ARVpnServerField.PORT] == 443
        assert server[ARVpnServerField.ALLOW_DNS] is True
        assert server[ARVpnServerField.PSK] is True
        assert server[ARVpnServerField.KEEPALIVE] == 25
        assert server[ARVpnServerField.PUBLIC_KEY] == "PUBKEYVALUE="
        assert isinstance(server[ARVpnServerField.PRIVATE_KEY], Password)

        # Peers keyed by their nvram slot
        assert list(server[ARVpnServerField.CLIENTS]) == [1]
        peer = server[ARVpnServerField.CLIENTS][1]
        assert peer[ARVpnPeerField.NAME] == "My/Peer"
        assert peer[ARVpnPeerField.ADDRESS] == [IpInterface("10.9.0.24/32")]
        assert peer[ARVpnPeerField.CLIENT_ALLOWED_IPS] == [
            IpInterface("0.0.0.0/0")
        ]
        assert peer[ARVpnPeerField.STATE] is ARVpnState.CONNECTED

    def test_stats(self) -> None:
        """Stats reach their slot by public key, stable between reads."""

        data = {
            **_DATA,
            "wgs1_c1_pub": "PEERKEY%2B1%2F%3D",
            "wgs1_c2_enable": "1",
            "wgs1_c2_pub": "PEERKEY+2/=",
            wg.STATS_KEY: _STATS,
        }
        with patch.object(wg, "datetime") as clock:
            clock.now.return_value = _NOW
            first = wg.translate(data)
            clock.now.return_value = _NOW + timedelta(seconds=1)
            second = wg.translate(data, {ARVpnProtocol.WIREGUARD: first})

        peers = first[wg.UNIT][ARVpnServerField.CLIENTS]
        assert ARVpnPeerField.LATEST_HANDSHAKE not in peers[1]
        assert peers[2][ARVpnPeerField.RX] == 3 * 2**29
        assert peers[2][ARVpnPeerField.LATEST_HANDSHAKE] == (
            _NOW - timedelta(seconds=63)
        )
        assert second == first

    def test_no_peers(self) -> None:
        """Server without peers omits the CLIENTS key."""

        server = wg.translate({"wgs_enable": "1"})[wg.UNIT]
        assert ARVpnServerField.CLIENTS not in server


@pytest.mark.parametrize(
    ("unit", "state"),
    [
        pytest.param(1, True, id="enable"),
        pytest.param(2, False, id="disable"),
    ],
)
def test_build_toggle_payload(unit: int, state: bool) -> None:
    """Both directions restart the server and dnsmasq, setting the flag."""

    services, arguments = wg.build_toggle_payload(unit, state)
    assert services == [
        ARService.WIREGUARD_SERVER_RESTART,
        ARService.DNS_RESTART,
    ]
    assert arguments == {
        "wgs_enable": int(state),
        "wgs_unit": unit,
        "id": unit,
    }
