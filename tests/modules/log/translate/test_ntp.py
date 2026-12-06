"""Tests for the NTP event translation."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.ntp import PATTERNS, AREventNtp
from tests.modules.log.translate import unread

_KEY = AREventKey
_START = "start NTP update"
_UNRECOGNIZED = "some future ntp message"


class TestTranslateNtp:
    """The per-program dispatcher."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _START,
                {
                    _KEY.EVENT_TYPE: AREventNtp.START_UPDATE,
                    _KEY.RAW: _START,
                },
                id="start_update",
            ),
            pytest.param(
                _UNRECOGNIZED,
                {
                    _KEY.EVENT_TYPE: AREventNtp.UNKNOWN,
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
