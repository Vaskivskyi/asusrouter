"""Tests for the system init event translation."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.init import PATTERNS, AREventInit
from asusrouter.tools.identifiers import MacAddress, Serial
from tests.modules.log.translate import IDENTIFIER, classified, unread

_KEY = AREventKey
_BANNER = (
    "fwver: 3.0.0.6_102_34735 (sn:R2FAKE000000ABC /ha:C8:7F:54:00:00:01 )"
)
_UNRECOGNIZED = "some future init message we do not handle yet"


class TestTranslateInit:
    """The per-program dispatcher."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _BANNER,
                {
                    _KEY.EVENT_TYPE: AREventInit.FIRMWARE_BANNER,
                    _KEY.RAW: classified(_BANNER, IDENTIFIER),
                    _KEY.VERSION: "3.0.0.6_102_34735",
                    _KEY.DEVICE_SERIAL: Serial("R2FAKE000000ABC"),
                    _KEY.DEVICE_MAC: MacAddress("C8:7F:54:00:00:01"),
                },
                id="firmware_banner",
            ),
            pytest.param(
                _UNRECOGNIZED,
                {
                    _KEY.EVENT_TYPE: AREventInit.UNKNOWN,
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

    def test_banner_without_hardware(self) -> None:
        """A banner naming only the firmware still reports the version."""

        event = PATTERNS.translate("fwver: 3.0.0.4_388_24333-ga030aaf")

        assert event[_KEY.VERSION] == "3.0.0.4_388_24333-ga030aaf"
        assert _KEY.DEVICE_SERIAL not in event
        assert _KEY.DEVICE_MAC not in event
