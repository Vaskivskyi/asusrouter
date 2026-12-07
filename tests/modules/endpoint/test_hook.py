"""Tests for the Hook endpoint module."""

import pytest

from asusrouter.modules.data import AsusData
from asusrouter.modules.endpoint.hook import (
    process,
    process_port_forwarding,
    process_vpnc,
    read,
)
from asusrouter.modules.port_forwarding import (
    KEY_PORT_FORWARDING_LIST,
    KEY_PORT_FORWARDING_STATE,
    PortForwardingRule,
)
from asusrouter.modules.vpnc import AsusVPNC, AsusVPNType

from ._test_default import _test_read


def test_read():
    """Test read function."""

    _test_read(read)


@pytest.mark.parametrize(
    ("rule", "expected"),
    [
        # Full row
        (
            "web&#628080&#62192.0.2.10&#6280&#62TCP&#62198.51.100.1",
            PortForwardingRule(
                "web", "192.0.2.10", "80", "TCP", "198.51.100.1", "8080"
            ),
        ),
        # Older FW: no source IP field
        (
            "web&#628080&#62192.0.2.10&#6280&#62TCP",
            PortForwardingRule("web", "192.0.2.10", "80", "TCP", None, "8080"),
        ),
        # Short row
        (
            "web&#628080",
            PortForwardingRule("web", "", None, "", None, "8080"),
        ),
    ],
)
def test_process_port_forwarding_rules(
    rule: str, expected: PortForwardingRule
) -> None:
    """Test reading port forwarding rules with missing fields."""

    result = process_port_forwarding(
        {
            KEY_PORT_FORWARDING_STATE: "1",
            KEY_PORT_FORWARDING_LIST: f"&#60{rule}",
        }
    )

    assert result["rules"] == [expected]


@pytest.mark.parametrize(
    "status",
    [
        # Status of a client missing from the client list
        "2>0>3",
        # Short row
        "2>0",
    ],
)
def test_process_vpnc_skips_unknown_status(status: str) -> None:
    """Test that a status without a matching client is skipped."""

    vpn, _ = process_vpnc(
        {
            "vpnc_clientlist": "test&#62OpenVPN&#621&#62&#62&#621&#621",
            "get_vpnc_status": f"2>0>1<{status}",
        }
    )

    assert vpn[AsusVPNType.OPENVPN][1]["state"] == AsusVPNC.CONNECTED
    assert vpn[AsusVPNType.OPENVPN][1]["vpnc_id"] == 1


def test_process_clients() -> None:
    """Test that the client list received via hook is processed."""

    mac = "00:00:00:00:00:01"
    result = process(
        {
            "get_clientlist": {mac: {"name": "test"}},
            "get_clientlist_from_json_database": {},
        }
    )

    assert result[AsusData.CLIENTS] == {mac: {"name": "test"}}
