"""Tests for the host AP daemon (hostapd) event translation."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.hostapd import PATTERNS, AREventHostapd
from asusrouter.tools.identifiers import MacAddress, WiFiInterface
from tests.modules.log.translate import IDENTIFIER, classified, unread

_KEY = AREventKey
_MAC = "aa:bb:cc:3f:8d:15"
_ADD_FAILED = (
    f"wl0.1: STA {_MAC} IEEE 802.11: Could not add STA to kernel driver"
)
_UNRECOGNIZED = "wl0.1: STA aa:bb:cc:3f:8d:15 IEEE 802.11: authenticated"


class TestTranslateHostapd:
    """The per-program dispatcher."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _ADD_FAILED,
                {
                    _KEY.EVENT_TYPE: AREventHostapd.STA_ADD_FAILED,
                    _KEY.RAW: classified(_ADD_FAILED, IDENTIFIER),
                    _KEY.WL_ID: WiFiInterface.from_value("0.1"),
                    _KEY.CLIENT_MAC: MacAddress.from_value(_MAC),
                },
                id="sta_add_failed",
            ),
            pytest.param(
                _UNRECOGNIZED,
                {
                    _KEY.EVENT_TYPE: AREventHostapd.UNKNOWN,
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
