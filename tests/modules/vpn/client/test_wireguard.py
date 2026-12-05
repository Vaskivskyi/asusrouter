"""Tests for the shared WireGuard client config."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.vpn.client import wireguard
from asusrouter.modules.vpn.enums import ARVpnClientField
from asusrouter.tools.identifiers import IpAddress, IpInterface, Password

# One configured unit (fake identifiers)
_DATA: dict[str, Any] = {
    "wgc2_priv": "cHJpdmZha2U=",
    "wgc2_addr": "10.9.0.2/32",
    "wgc2_dns": "10.9.0.1",
    "wgc2_mtu": "1420",
    "wgc2_ppub": "cHViZmFrZQ==",
    "wgc2_psk": "",
    "wgc2_aips": "0.0.0.0/0",
    "wgc2_ep_addr": "203.0.113.5",
    "wgc2_ep_port": "51820",
    "wgc2_alive": "25",
    "wgc2_nat": "1",
}


def test_nvram_items() -> None:
    """Items cover every peer config key of the unit."""

    keys = [item.as_hook()[1] for item in wireguard.nvram_items(3)]
    assert keys[0] == "wgc3_priv"
    assert keys[-1] == "wgc3_nat"
    assert len(keys) == len(set(keys))


class TestReadPeer:
    """Tests for read_peer."""

    def test_reads_unit(self) -> None:
        """The unit config maps to typed fields; empty psk absent."""

        fields = wireguard.read_peer(_DATA, 2)
        assert isinstance(fields[ARVpnClientField.PRIVATE_KEY], Password)
        assert fields[ARVpnClientField.ADDRESS] == IpInterface("10.9.0.2/32")
        assert fields[ARVpnClientField.DNS] == IpAddress("10.9.0.1")
        assert fields[ARVpnClientField.ENDPOINT_ADDRESS] == IpAddress(
            "203.0.113.5"
        )
        assert fields[ARVpnClientField.ENDPOINT_PORT] == 51820
        assert fields[ARVpnClientField.NAT] is True
        assert ARVpnClientField.PSK not in fields

    def test_empty_unit(self) -> None:
        """An absent unit yields no fields."""

        assert wireguard.read_peer(_DATA, 4) == {}
