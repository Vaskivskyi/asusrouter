"""Tests for the Hook endpoint module."""

import pytest

from asusrouter.modules.endpoint.hook import process_port_forwarding, read
from asusrouter.modules.port_forwarding import (
    KEY_PORT_FORWARDING_LIST,
    KEY_PORT_FORWARDING_STATE,
    PortForwardingRule,
)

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
