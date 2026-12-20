"""Tests for the DHCP client event translation."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.dhcp_client import (
    PATTERNS,
    AREventDhcpClient,
)
from asusrouter.tools.identifiers import IpAddress
from tests.modules.log.translate import IDENTIFIER, classified, unread

_KEY = AREventKey
_BOUND = "bound 192.168.0.2/255.255.255.0 via 192.168.0.1 for 86400 seconds."


class TestTranslateDhcpClient:
    """The per-program dispatcher."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _BOUND,
                {
                    _KEY.EVENT_TYPE: AREventDhcpClient.BOUND,
                    _KEY.RAW: classified(_BOUND, IDENTIFIER),
                    _KEY.LOCAL_IP: IpAddress.from_value("192.168.0.2"),
                    _KEY.NETMASK: IpAddress.from_value("255.255.255.0"),
                    _KEY.GATEWAY: IpAddress.from_value("192.168.0.1"),
                    _KEY.LEASE_SECONDS: 86400,
                },
                id="bound",
            ),
            pytest.param(
                "deconfig",
                {
                    _KEY.EVENT_TYPE: AREventDhcpClient.DECONFIG,
                    _KEY.RAW: "deconfig",
                },
                id="deconfig",
            ),
            pytest.param(
                "leasefail",
                {
                    _KEY.EVENT_TYPE: AREventDhcpClient.LEASE_FAIL,
                    _KEY.RAW: "leasefail",
                },
                id="lease_fail",
            ),
            pytest.param(
                "renew",
                {
                    _KEY.EVENT_TYPE: AREventDhcpClient.UNKNOWN,
                    _KEY.RAW: unread("renew"),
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
