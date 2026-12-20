"""Tests for the roaming assistant event translation."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.roaming_assistant import (
    PATTERNS,
    AREventRoamingAssistant,
)
from asusrouter.tools.identifiers import MacAddress, WiFiInterface
from tests.modules.log.translate import IDENTIFIER, classified, unread

_KEY = AREventKey
_NODE = "AA:BB:CC:00:00:01"
_CLIENT = "AA:BB:CC:00:00:02"
_CANDIDATE = (
    f"determine candidate node [{_NODE}](rssi: -46dbm) "
    f"for client [{_CLIENT}](rssi: -57dbm from client)"
    "(rssi: -71dbm from ap) to roam"
)
_CANDIDATE_SHORT = (
    f"determine candidate node [{_NODE}](rssi: -10dbm) "
    f"for client [{_CLIENT}](rssi: -32dbm) to roam"
)
_ROAM = f"Roam a client [{_CLIENT}], status [0]"
_WEAK = f"wl0.2: disconnect weak signal strength station [{_CLIENT}]"
_REMOVE = f"wl0.2: remove client [{_CLIENT}] from monitor list"
_BAND_BIND = f"wl0.2: sta-ap-band-bind deauth [{_CLIENT}]"
_ALREADY = (
    f"[EXAP]Deauth old sta in wl0.2: {_CLIENT}, "
    f"because sta is already connected to {_NODE}."
)
_DEAUTH_NODE = f"[EXAP]Deauth old sta in 0 2: {_CLIENT}"
_ROAMING_START = "ROAMING Start"
_UNRECOGNIZED = "some future roamast message we do not handle yet"


class TestCandidateSearch:
    """Candidate-search message translation."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _CANDIDATE,
                {
                    _KEY.EVENT_TYPE: AREventRoamingAssistant.CANDIDATE_SEARCH,
                    _KEY.RAW: classified(_CANDIDATE, IDENTIFIER),
                    _KEY.NODE_MAC: MacAddress.from_value(_NODE),
                    _KEY.NODE_RSSI: -46,
                    _KEY.CLIENT_MAC: MacAddress.from_value(_CLIENT),
                    _KEY.CLIENT_RSSI: -57,
                    _KEY.AP_RSSI: -71,
                },
                id="parses_fields",
            ),
            pytest.param(
                _CANDIDATE_SHORT,
                {
                    _KEY.EVENT_TYPE: AREventRoamingAssistant.CANDIDATE_SEARCH,
                    _KEY.RAW: classified(_CANDIDATE_SHORT, IDENTIFIER),
                    _KEY.NODE_MAC: MacAddress.from_value(_NODE),
                    _KEY.NODE_RSSI: -10,
                    _KEY.CLIENT_MAC: MacAddress.from_value(_CLIENT),
                    _KEY.CLIENT_RSSI: -32,
                },
                id="short_variant",
            ),
        ],
    )
    def test_translate(
        self, content: str, expected: dict[AREventKey, Any]
    ) -> None:
        """Both MACs and every rssi value present are extracted."""

        assert PATTERNS.translate(content) == expected


class TestClientRoaming:
    """Client-roaming message translation."""

    def test_parses_fields(self) -> None:
        """The client MAC and status are extracted, no empty keys."""

        assert PATTERNS.translate(_ROAM) == {
            _KEY.EVENT_TYPE: AREventRoamingAssistant.CLIENT_ROAMING,
            _KEY.RAW: classified(_ROAM, IDENTIFIER),
            _KEY.CLIENT_MAC: MacAddress.from_value(_CLIENT),
            _KEY.STATUS: 0,
        }


class TestDeauthOldSta:
    """Deauth-old-sta translation (reason and node optional)."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _ALREADY,
                {
                    _KEY.EVENT_TYPE: AREventRoamingAssistant.DEAUTH_OLD_STA,
                    _KEY.RAW: classified(_ALREADY, IDENTIFIER),
                    _KEY.WL_ID: WiFiInterface(0, 2),
                    _KEY.CLIENT_MAC: MacAddress.from_value(_CLIENT),
                    _KEY.NODE_MAC: MacAddress.from_value(_NODE),
                },
                id="router_with_reason",
            ),
            pytest.param(
                _DEAUTH_NODE,
                {
                    _KEY.EVENT_TYPE: AREventRoamingAssistant.DEAUTH_OLD_STA,
                    _KEY.RAW: classified(_DEAUTH_NODE, IDENTIFIER),
                    _KEY.WL_ID: WiFiInterface(0, 2),
                    _KEY.CLIENT_MAC: MacAddress.from_value(_CLIENT),
                },
                id="node_without_reason",
            ),
        ],
    )
    def test_translate(
        self, content: str, expected: dict[AREventKey, Any]
    ) -> None:
        """The connected-node MAC is kept only when the reason names it."""

        assert PATTERNS.translate(content) == expected


class TestMonitoredClient:
    """Messages about a client on a monitored radio."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _WEAK,
                {
                    _KEY.EVENT_TYPE: (
                        AREventRoamingAssistant.DISCONNECT_WEAK_SIGNAL
                    ),
                    _KEY.RAW: classified(_WEAK, IDENTIFIER),
                    _KEY.WL_ID: WiFiInterface(0, 2),
                    _KEY.CLIENT_MAC: MacAddress.from_value(_CLIENT),
                },
                id="disconnect_weak_signal",
            ),
            pytest.param(
                _REMOVE,
                {
                    _KEY.EVENT_TYPE: AREventRoamingAssistant.REMOVE_CLIENT,
                    _KEY.RAW: classified(_REMOVE, IDENTIFIER),
                    _KEY.WL_ID: WiFiInterface(0, 2),
                    _KEY.CLIENT_MAC: MacAddress.from_value(_CLIENT),
                },
                id="remove_client",
            ),
            pytest.param(
                _BAND_BIND,
                {
                    _KEY.EVENT_TYPE: (
                        AREventRoamingAssistant.STA_AP_BAND_BIND_DEAUTH
                    ),
                    _KEY.RAW: classified(_BAND_BIND, IDENTIFIER),
                    _KEY.WL_ID: WiFiInterface(0, 2),
                    _KEY.CLIENT_MAC: MacAddress.from_value(_CLIENT),
                },
                id="sta_ap_band_bind_deauth",
            ),
        ],
    )
    def test_translate(
        self, content: str, expected: dict[AREventKey, Any]
    ) -> None:
        """The message keeps the wl id and client MAC."""

        assert PATTERNS.translate(content) == expected


class TestTranslateRoamingAssistant:
    """The per-program dispatcher."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _ROAMING_START,
                {
                    _KEY.EVENT_TYPE: AREventRoamingAssistant.ROAMING_START,
                    _KEY.RAW: _ROAMING_START,
                },
                id="roaming_start",
            ),
            pytest.param(
                _UNRECOGNIZED,
                {
                    _KEY.EVENT_TYPE: AREventRoamingAssistant.UNKNOWN,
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
