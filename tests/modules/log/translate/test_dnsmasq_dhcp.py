"""Tests for the DHCP server (dnsmasq-dhcp) event translation."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.dnsmasq_dhcp import (
    PATTERNS,
    AREventDnsmasqDhcp,
)
from asusrouter.tools.identifiers import IpAddress, MacAddress
from tests.modules.log.translate import IDENTIFIER, classified, unread

_KEY = AREventKey
_IP = "192.168.1.11"
_MAC = "aa:bb:cc:00:00:24"
_REQUEST = f"DHCPREQUEST(br0) {_IP} {_MAC}"
_ACK = f"DHCPACK(br0) {_IP} {_MAC} my-device"
_UNRECOGNIZED = "DHCP range 192.168.1.2 -- 192.168.1.254"


class TestTranslateDnsmasqDhcp:
    """The per-program dispatcher."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _REQUEST,
                {
                    _KEY.EVENT_TYPE: AREventDnsmasqDhcp.REQUEST,
                    _KEY.RAW: classified(_REQUEST, IDENTIFIER),
                    _KEY.INTERFACE: "br0",
                    _KEY.CLIENT_IP: IpAddress.from_value(_IP),
                    _KEY.CLIENT_MAC: MacAddress.from_value(_MAC),
                },
                id="request",
            ),
            pytest.param(
                _ACK,
                {
                    _KEY.EVENT_TYPE: AREventDnsmasqDhcp.ACK,
                    _KEY.RAW: classified(_ACK, IDENTIFIER),
                    _KEY.INTERFACE: "br0",
                    _KEY.CLIENT_IP: IpAddress.from_value(_IP),
                    _KEY.CLIENT_MAC: MacAddress.from_value(_MAC),
                    _KEY.HOSTNAME: "my-device",
                },
                id="ack_with_hostname",
            ),
            pytest.param(
                _UNRECOGNIZED,
                {
                    _KEY.EVENT_TYPE: AREventDnsmasqDhcp.UNKNOWN,
                    _KEY.RAW: unread(_UNRECOGNIZED),
                },
                id="unrecognized",
            ),
        ],
    )
    def test_translate(
        self, content: str, expected: dict[AREventKey, Any]
    ) -> None:
        """Each message maps to its typed event."""

        assert PATTERNS.translate(content) == expected

    def test_unknown_verb_keeps_data(self) -> None:
        """An unconfirmed verb still yields parsed fields, typed UNKNOWN."""

        event = PATTERNS.translate(f"DHCPRELEASE(br0) {_IP} {_MAC}")

        assert event[_KEY.EVENT_TYPE] is AREventDnsmasqDhcp.UNKNOWN
        assert event[_KEY.CLIENT_IP] == IpAddress.from_value(_IP)
        assert _KEY.HOSTNAME not in event
