"""Tests for the disk monitor event translation."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.disk_monitor import (
    PATTERNS,
    AREventDiskMonitor,
)
from tests.modules.log.translate import unread

_KEY = AREventKey
_UNRECOGNIZED = "some future disk_monitor message"


class TestTranslateDiskMonitor:
    """The per-program dispatcher."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                "Finish",
                {
                    _KEY.EVENT_TYPE: AREventDiskMonitor.FINISH,
                    _KEY.RAW: "Finish",
                },
                id="finish",
            ),
            pytest.param(
                "Got SIGALRM...",
                {
                    _KEY.EVENT_TYPE: AREventDiskMonitor.SIGALRM,
                    _KEY.RAW: "Got SIGALRM...",
                },
                id="sigalrm",
            ),
            pytest.param(
                _UNRECOGNIZED,
                {
                    _KEY.EVENT_TYPE: AREventDiskMonitor.UNKNOWN,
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
