"""Tests for the MiniUPnP daemon event translation."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.miniupnp import PATTERNS, AREventMiniupnp
from asusrouter.tools.identifiers import IpAddress
from tests.modules.log.translate import IDENTIFIER, classified, unread

_KEY = AREventKey
_PEER = "HTTP peer 10.1.0.2:46167 is not from a LAN, closing the connection"
_SUBSCRIBER = (
    "upnpevents_processfds: 0x210fe8, remove subscriber "
    "uuid:3ddcd1d3-2380-45f5-b069-cc28aaf405c3 after an ERROR cb: "
    "http://192.168.0.2:2869/upnp/eventing/fyumvcmqvt"
)
_CHAIN = "chain VUPNP not found"
_RECV_TIMEOUT = "upnp_event_recv: recv(): Connection timed out"
_IP_FAILED = "Failed to get ip address for interface"
_NOTIFY_FAILED = (
    "upnp_event_process_notify: connect(192.168.0.2:2869): "
    "Connection timed out"
)
_HTTP_LISTENING = "HTTP listening on port 39733"
_NAT_PMP_LISTENING = "Listening for NAT-PMP/PCP traffic on port 5351"
_IP_FAILED_LEGACY = "Cannot get IP address for ext interface . Network is down"
_NAME_ADVISED = (
    "it is advised to use network interface name instead of "
    "192.168.1.1/255.255.255.0"
)
_PUBLIC_FAILED = (
    "SendNATPMPPublicAddressChangeNotification: cannot get public "
    "IP address, stopping"
)
_SHUTDOWN = "shutting down MiniUPnPd"
_UNRECOGNIZED = "some future miniupnpd message we do not handle yet"


class TestTranslateMiniupnp:
    """The per-program dispatcher."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _CHAIN,
                {
                    _KEY.EVENT_TYPE: AREventMiniupnp.CHAIN_NOT_FOUND,
                    _KEY.RAW: _CHAIN,
                    _KEY.CHAIN: "VUPNP",
                },
                id="chain_not_found",
            ),
            pytest.param(
                _RECV_TIMEOUT,
                {
                    _KEY.EVENT_TYPE: AREventMiniupnp.EVENT_RECV_TIMEOUT,
                    _KEY.RAW: _RECV_TIMEOUT,
                },
                id="event_recv_timeout",
            ),
            pytest.param(
                _IP_FAILED,
                {
                    _KEY.EVENT_TYPE: AREventMiniupnp.INTERFACE_IP_FAILED,
                    _KEY.RAW: _IP_FAILED,
                },
                id="interface_ip_failed",
            ),
            pytest.param(
                _PEER,
                {
                    _KEY.EVENT_TYPE: AREventMiniupnp.PEER_NOT_LAN,
                    _KEY.RAW: classified(_PEER, IDENTIFIER),
                    _KEY.CLIENT_IP: IpAddress.from_value("10.1.0.2"),
                    _KEY.PORT: 46167,
                },
                id="peer_not_lan",
            ),
            pytest.param(
                _SUBSCRIBER,
                {
                    _KEY.EVENT_TYPE: AREventMiniupnp.SUBSCRIBER_REMOVED,
                    _KEY.RAW: classified(_SUBSCRIBER, IDENTIFIER),
                    _KEY.UUID: "3ddcd1d3-2380-45f5-b069-cc28aaf405c3",
                    _KEY.CLIENT_IP: IpAddress.from_value("192.168.0.2"),
                    _KEY.PORT: 2869,
                    _KEY.PATH: "/upnp/eventing/fyumvcmqvt",
                },
                id="subscriber_removed",
            ),
            pytest.param(
                _NOTIFY_FAILED,
                {
                    _KEY.EVENT_TYPE: AREventMiniupnp.EVENT_NOTIFY_FAILED,
                    _KEY.RAW: classified(_NOTIFY_FAILED, IDENTIFIER),
                    _KEY.CLIENT_IP: IpAddress.from_value("192.168.0.2"),
                    _KEY.PORT: 2869,
                },
                id="event_notify_failed",
            ),
            pytest.param(
                _HTTP_LISTENING,
                {
                    _KEY.EVENT_TYPE: AREventMiniupnp.HTTP_LISTENING,
                    _KEY.RAW: _HTTP_LISTENING,
                    _KEY.PORT: 39733,
                },
                id="http_listening",
            ),
            pytest.param(
                _NAT_PMP_LISTENING,
                {
                    _KEY.EVENT_TYPE: AREventMiniupnp.NAT_PMP_LISTENING,
                    _KEY.RAW: _NAT_PMP_LISTENING,
                    _KEY.PORT: 5351,
                },
                id="nat_pmp_listening",
            ),
            # Older firmware words the same failure differently
            pytest.param(
                _IP_FAILED_LEGACY,
                {
                    _KEY.EVENT_TYPE: AREventMiniupnp.INTERFACE_IP_FAILED,
                    _KEY.RAW: _IP_FAILED_LEGACY,
                },
                id="interface_ip_failed_legacy_wording",
            ),
            pytest.param(
                _NAME_ADVISED,
                {
                    _KEY.EVENT_TYPE: AREventMiniupnp.INTERFACE_NAME_ADVISED,
                    _KEY.RAW: classified(_NAME_ADVISED, IDENTIFIER),
                    _KEY.LOCAL_IP: IpAddress.from_value("192.168.1.1"),
                    _KEY.NETMASK: IpAddress.from_value("255.255.255.0"),
                },
                id="interface_name_advised",
            ),
            pytest.param(
                _PUBLIC_FAILED,
                {
                    _KEY.EVENT_TYPE: AREventMiniupnp.PUBLIC_ADDRESS_FAILED,
                    _KEY.RAW: _PUBLIC_FAILED,
                },
                id="public_address_failed",
            ),
            pytest.param(
                _SHUTDOWN,
                {
                    _KEY.EVENT_TYPE: AREventMiniupnp.SHUTDOWN,
                    _KEY.RAW: _SHUTDOWN,
                },
                id="shutdown",
            ),
            pytest.param(
                _UNRECOGNIZED,
                {
                    _KEY.EVENT_TYPE: AREventMiniupnp.UNKNOWN,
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
