"""Tests for the wireless client event daemon event translation."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.wireless_client_daemon import (
    PATTERNS,
    AREventWirelessClientDaemon,
)
from asusrouter.tools.identifiers import MacAddress, WiFiInterface
from tests.modules.log.translate import IDENTIFIER, classified, unread

_KEY = AREventKey
_CLIENT = "AA:BB:CC:00:00:01"
_PREFIX = "wlceventd_proc_event(722):"
_ASSOC = f"{_PREFIX} wl2.1: Assoc {_CLIENT}, status: Successful (0), rssi:-42"
_AUTH = f"{_PREFIX} wl0.1: Auth {_CLIENT}, status: Successful (0), rssi:0"
_DEAUTH = (
    f"{_PREFIX} wl0.1: Deauth_ind {_CLIENT}, status: 0, "
    "reason: Deauthenticated because sending station is leaving "
    "(or has left) IBSS or ESS (3), rssi:-55"
)
_DISASSOC = (
    f"{_PREFIX} wl2.1: Disassoc {_CLIENT}, status: 0, "
    "reason: Unspecified reason (1), rssi:0"
)
_START = "main(1239): wlceventd Start..."
_UNRECOGNIZED = "some future wlceventd message we do not handle yet"


class TestConnect:
    """Auth/assoc/reassoc message translation."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _ASSOC,
                {
                    _KEY.EVENT_TYPE: AREventWirelessClientDaemon.ASSOC,
                    _KEY.RAW: classified(_ASSOC, IDENTIFIER),
                    _KEY.WL_ID: WiFiInterface(2, 1),
                    _KEY.CLIENT_MAC: MacAddress.from_value(_CLIENT),
                    _KEY.STATUS: 0,
                    _KEY.STATUS_TEXT: "Successful",
                    _KEY.RSSI: -42,
                },
                id="assoc",
            ),
            pytest.param(
                _AUTH,
                {
                    _KEY.EVENT_TYPE: AREventWirelessClientDaemon.AUTH,
                    _KEY.RAW: classified(_AUTH, IDENTIFIER),
                    _KEY.WL_ID: WiFiInterface(0, 1),
                    _KEY.CLIENT_MAC: MacAddress.from_value(_CLIENT),
                    _KEY.STATUS: 0,
                    _KEY.STATUS_TEXT: "Successful",
                    _KEY.RSSI: 0,
                },
                id="auth",
            ),
        ],
    )
    def test_translate(
        self, content: str, expected: dict[AREventKey, Any]
    ) -> None:
        """The wl id, MAC, status and rssi are extracted."""

        assert PATTERNS.translate(content) == expected

    def test_reassoc(self) -> None:
        """ReAssoc maps to the REASSOC event type."""

        content = (
            f"{_PREFIX} wl0.1: ReAssoc {_CLIENT}, "
            "status: Successful (0), rssi:-47"
        )

        assert (
            PATTERNS.translate(content)[_KEY.EVENT_TYPE]
            is AREventWirelessClientDaemon.REASSOC
        )


class TestDisconnect:
    """Deauth/disassoc message translation."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _DEAUTH,
                {
                    _KEY.EVENT_TYPE: AREventWirelessClientDaemon.DEAUTH,
                    _KEY.RAW: classified(_DEAUTH, IDENTIFIER),
                    _KEY.WL_ID: WiFiInterface(0, 1),
                    _KEY.CLIENT_MAC: MacAddress.from_value(_CLIENT),
                    _KEY.STATUS: 0,
                    _KEY.REASON: 3,
                    _KEY.REASON_TEXT: (
                        "Deauthenticated because sending station is leaving "
                        "(or has left) IBSS or ESS"
                    ),
                    _KEY.RSSI: -55,
                },
                id="deauth",
            ),
            pytest.param(
                _DISASSOC,
                {
                    _KEY.EVENT_TYPE: AREventWirelessClientDaemon.DISASSOC,
                    _KEY.RAW: classified(_DISASSOC, IDENTIFIER),
                    _KEY.WL_ID: WiFiInterface(2, 1),
                    _KEY.CLIENT_MAC: MacAddress.from_value(_CLIENT),
                    _KEY.STATUS: 0,
                    _KEY.REASON: 1,
                    _KEY.REASON_TEXT: "Unspecified reason",
                    _KEY.RSSI: 0,
                },
                id="disassoc",
            ),
        ],
    )
    def test_translate(
        self, content: str, expected: dict[AREventKey, Any]
    ) -> None:
        """The reason text and its parenthesised code are kept."""

        assert PATTERNS.translate(content) == expected

    @pytest.mark.parametrize(
        ("content", "reason", "reason_text"),
        [
            pytest.param(
                (
                    f"{_PREFIX} wl0.1: Deauth_ind {_CLIENT}, status: 0, "
                    "reason: 4-way handshake timeout (f), rssi:-46"
                ),
                15,
                "4-way handshake timeout",
                id="reason_hex_code",
            ),
            pytest.param(
                (
                    f"{_PREFIX} wl0.1: Deauth_ind {_CLIENT}, status: 0, "
                    "reason: UNKNOWN (7b7c), rssi:-68"
                ),
                0x7B7C,
                "UNKNOWN",
                id="reason_unmapped",
            ),
        ],
    )
    def test_reason(self, content: str, reason: int, reason_text: str) -> None:
        """The parenthesised reason code is read as hexadecimal."""

        event = PATTERNS.translate(content)

        assert event[_KEY.REASON] == reason
        assert event[_KEY.REASON_TEXT] == reason_text


class TestTranslateWirelessClientDaemon:
    """The per-program dispatcher."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _START,
                {
                    _KEY.EVENT_TYPE: AREventWirelessClientDaemon.START,
                    _KEY.RAW: _START,
                },
                id="start",
            ),
            pytest.param(
                _UNRECOGNIZED,
                {
                    _KEY.EVENT_TYPE: AREventWirelessClientDaemon.UNKNOWN,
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
