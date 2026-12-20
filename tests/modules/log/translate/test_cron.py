"""Tests for the cron event translation."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.cron import PATTERNS, AREventCron
from tests.modules.log.translate import unread

_KEY = AREventKey
_DISPARITY = "time disparity of 1191748 minutes detected"
_UNRECOGNIZED = "some future crond message we do not handle yet"


class TestTranslateCron:
    """The per-program dispatcher."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _DISPARITY,
                {
                    _KEY.EVENT_TYPE: AREventCron.TIME_DISPARITY,
                    _KEY.RAW: _DISPARITY,
                    _KEY.MINUTES: 1191748,
                },
                id="time_disparity",
            ),
            pytest.param(
                _UNRECOGNIZED,
                {
                    _KEY.EVENT_TYPE: AREventCron.UNKNOWN,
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

    def test_negative_disparity(self) -> None:
        """A backwards clock jump keeps the sign."""

        content = "time disparity of -42 minutes detected"

        assert PATTERNS.translate(content)[_KEY.MINUTES] == -42
