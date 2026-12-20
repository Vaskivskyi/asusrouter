"""Tests for the WiFi scheduler event translation."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.wifi_scheduler import (
    PATTERNS,
    AREventWifiScheduler,
)
from asusrouter.tools.identifiers import WiFiInterface
from tests.modules.log.translate import unread

_KEY = AREventKey
_RADIO_ON = "Turn radio [band_index=0, subunit=2] on."
_RADIO_OFF = "Turn radio [band_index=1, subunit=4] off."
_UNRECOGNIZED = "some future scheduler message we do not handle yet"


class TestTranslateWifiScheduler:
    """The per-program dispatcher."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _RADIO_ON,
                {
                    _KEY.EVENT_TYPE: AREventWifiScheduler.RADIO_ON,
                    _KEY.RAW: _RADIO_ON,
                    _KEY.WL_ID: WiFiInterface(0, 2),
                },
                id="radio_on",
            ),
            pytest.param(
                _RADIO_OFF,
                {
                    _KEY.EVENT_TYPE: AREventWifiScheduler.RADIO_OFF,
                    _KEY.RAW: _RADIO_OFF,
                    _KEY.WL_ID: WiFiInterface(1, 4),
                },
                id="radio_off",
            ),
            pytest.param(
                _UNRECOGNIZED,
                {
                    _KEY.EVENT_TYPE: AREventWifiScheduler.UNKNOWN,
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

    @pytest.mark.parametrize(
        ("band", "subunit"), [(0, 2), (0, 3), (0, 4), (1, 2), (1, 3), (1, 4)]
    )
    def test_every_observed_radio(self, band: int, subunit: int) -> None:
        """Each radio the scheduler drives resolves to its interface."""

        content = f"Turn radio [band_index={band}, subunit={subunit}] on."

        assert PATTERNS.translate(content)[_KEY.WL_ID] == WiFiInterface(
            band, subunit
        )
