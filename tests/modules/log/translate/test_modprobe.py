"""Tests for the kernel module loader event translation."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.modprobe import PATTERNS, AREventModprobe
from tests.modules.log.translate import unread

_KEY = AREventKey
_NOT_FOUND = "module scsi_wait_scan not found in modules.dep"
_UNRECOGNIZED = "some future modprobe message we do not handle yet"


class TestTranslateModprobe:
    """The per-program dispatcher."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _NOT_FOUND,
                {
                    _KEY.EVENT_TYPE: AREventModprobe.MODULE_NOT_FOUND,
                    _KEY.RAW: _NOT_FOUND,
                    _KEY.MODULE: "scsi_wait_scan",
                },
                id="module_not_found",
            ),
            pytest.param(
                _UNRECOGNIZED,
                {
                    _KEY.EVENT_TYPE: AREventModprobe.UNKNOWN,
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

    def test_dashed_module(self) -> None:
        """A module name holding a dash is read whole."""

        content = "module ledtrig-usbdev not found in modules.dep"

        assert PATTERNS.translate(content)[_KEY.MODULE] == "ledtrig-usbdev"
