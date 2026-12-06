"""Tests for the ahs daemon event translation."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.ahs import PATTERNS, AREventAhs
from tests.modules.log.translate import unread

_KEY = AREventKey
_JSON_UPDATE = "[read_json]Update ahs JSON file."
_TERMINATE = "===Terminate ahs daemon==="
_UNRECOGNIZED = "some future ahs message we do not handle yet"


class TestTranslateAhs:
    """The per-program dispatcher."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _JSON_UPDATE,
                {
                    _KEY.EVENT_TYPE: AREventAhs.JSON_UPDATE,
                    _KEY.RAW: _JSON_UPDATE,
                },
                id="json_update",
            ),
            pytest.param(
                _TERMINATE,
                {
                    _KEY.EVENT_TYPE: AREventAhs.TERMINATE,
                    _KEY.RAW: _TERMINATE,
                },
                id="terminate",
            ),
            pytest.param(
                _UNRECOGNIZED,
                {
                    _KEY.EVENT_TYPE: AREventAhs.UNKNOWN,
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
