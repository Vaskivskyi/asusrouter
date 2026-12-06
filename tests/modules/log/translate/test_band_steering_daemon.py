"""Tests for the band steering daemon (bsd) event translation."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.band_steering_daemon import (
    PATTERNS,
    AREventBandSteeringDaemon,
)
from asusrouter.tools.identifiers import MacAddress, WiFiInterface
from tests.modules.log.translate import IDENTIFIER, classified, unread

_KEY = AREventKey
_CLIENT = "aa:bb:cc:00:00:01"
_BSSID = "aa:bb:cc:00:00:02"
_STATUS_WORD = "bsd: BSS Transit Response: STA reject"
_OTHER_INTERFACE = "bsd: BSS Transit Response: not for interface wl0.1"
_DETAILED = (
    "bsd: BSS Transit Response: ifname=wl1.1, event=156, "
    f"token=e0, status=7, mac={_CLIENT}"
)
_TOKEN_ONLY = "bsd: BSS Transit Response: not for token e4"
_NO_RESPONSE = f"bsd: STA:{_CLIENT} no response"
_SKIPPED = f"bsd: Skip STA:{_CLIENT} reject BSSID"


class TestActFrameSent:
    """The steering request."""

    def test_parses_radios_and_client(self) -> None:
        """Source radio, client and transition target are extracted."""

        content = (
            f"bsd: wl0.1 Sending act Frame to {_CLIENT} "
            f"with transition target wl1.1 ssid {_BSSID}"
        )

        assert PATTERNS.translate(content) == {
            _KEY.EVENT_TYPE: AREventBandSteeringDaemon.ACT_FRAME_SENT,
            _KEY.RAW: classified(content, IDENTIFIER),
            _KEY.WL_ID: WiFiInterface(0, 1),
            _KEY.CLIENT_MAC: MacAddress.from_value(_CLIENT),
            _KEY.TARGET: WiFiInterface(1, 1),
        }

    def test_source_radio_optional(self) -> None:
        """Some builds omit the source radio, so no wl id is carried."""

        content = (
            f"bsd: Sending act Frame to {_CLIENT} "
            f"with transition target wl1.1 ssid {_BSSID}"
        )

        event = PATTERNS.translate(content)

        assert _KEY.WL_ID not in event
        assert event[_KEY.TARGET] == WiFiInterface(1, 1)


class TestTransitResponse:
    """Every shape of the transition response line."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _STATUS_WORD,
                {
                    _KEY.EVENT_TYPE: (
                        AREventBandSteeringDaemon.TRANSIT_RESPONSE
                    ),
                    _KEY.RAW: _STATUS_WORD,
                    _KEY.STATUS_TEXT: "reject",
                },
                id="status_word",
            ),
            pytest.param(
                _OTHER_INTERFACE,
                {
                    _KEY.EVENT_TYPE: (
                        AREventBandSteeringDaemon.TRANSIT_RESPONSE
                    ),
                    _KEY.RAW: _OTHER_INTERFACE,
                    _KEY.WL_ID: WiFiInterface(0, 1),
                },
                id="other_interface",
            ),
            pytest.param(
                _DETAILED,
                {
                    _KEY.EVENT_TYPE: (
                        AREventBandSteeringDaemon.TRANSIT_RESPONSE
                    ),
                    _KEY.RAW: classified(_DETAILED, IDENTIFIER),
                    _KEY.WL_ID: WiFiInterface(1, 1),
                    _KEY.STATUS: 7,
                    _KEY.CLIENT_MAC: MacAddress.from_value(_CLIENT),
                },
                id="detailed_form",
            ),
            pytest.param(
                _TOKEN_ONLY,
                {
                    _KEY.EVENT_TYPE: (
                        AREventBandSteeringDaemon.TRANSIT_RESPONSE
                    ),
                    _KEY.RAW: _TOKEN_ONLY,
                },
                id="token_only_form",
            ),
        ],
    )
    def test_translate(
        self, content: str, expected: dict[AREventKey, Any]
    ) -> None:
        """Each response shape keeps only the fields of known meaning."""

        assert PATTERNS.translate(content) == expected


class TestStation:
    """Per-station outcomes."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _NO_RESPONSE,
                {
                    _KEY.EVENT_TYPE: (
                        AREventBandSteeringDaemon.STA_NO_RESPONSE
                    ),
                    _KEY.RAW: classified(_NO_RESPONSE, IDENTIFIER),
                    _KEY.CLIENT_MAC: MacAddress.from_value(_CLIENT),
                },
                id="no_response",
            ),
            pytest.param(
                _SKIPPED,
                {
                    _KEY.EVENT_TYPE: AREventBandSteeringDaemon.STA_SKIPPED,
                    _KEY.RAW: classified(_SKIPPED, IDENTIFIER),
                    _KEY.CLIENT_MAC: MacAddress.from_value(_CLIENT),
                },
                id="skipped",
            ),
        ],
    )
    def test_translate(
        self, content: str, expected: dict[AREventKey, Any]
    ) -> None:
        """The station outcome is reported with its MAC."""

        assert PATTERNS.translate(content) == expected


class TestTranslateBandSteeringDaemon:
    """The per-program dispatcher."""

    def test_unrecognized(self) -> None:
        """An unhandled message becomes an UNKNOWN event keeping the raw."""

        content = "bsd: some future bsd message we do not handle yet"

        assert PATTERNS.translate(content) == {
            _KEY.EVENT_TYPE: AREventBandSteeringDaemon.UNKNOWN,
            _KEY.RAW: unread(content),
        }
