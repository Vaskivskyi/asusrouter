"""Tests for the syslog daemon event translation."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.syslog import PATTERNS, AREventSyslog
from tests.modules.log.translate import unread

_KEY = AREventKey
_STARTED = "syslogd started: BusyBox v1.25.1"
_UNRECOGNIZED = "some future syslogd message we do not handle yet"


class TestTranslateSyslog:
    """The per-program dispatcher."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _STARTED,
                {
                    _KEY.EVENT_TYPE: AREventSyslog.STARTED,
                    _KEY.RAW: _STARTED,
                    _KEY.VERSION: "1.25.1",
                },
                id="started",
            ),
            pytest.param(
                _UNRECOGNIZED,
                {
                    _KEY.EVENT_TYPE: AREventSyslog.UNKNOWN,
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
