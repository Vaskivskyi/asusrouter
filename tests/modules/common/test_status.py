"""Tests for asusrouter.modules.common.status."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.common.status import ARStatusCode


class TestARStatusCode:
    """Tests for ARStatusCode."""

    def test_success_value(self) -> None:
        """SUCCESS and FAIL map to their string values."""

        assert ARStatusCode.SUCCESS.value == "success"
        assert ARStatusCode.FAIL.value == "fail"

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("success", ARStatusCode.SUCCESS),
            ("fail", ARStatusCode.FAIL),
            ("error", ARStatusCode.UNKNOWN),
            (None, ARStatusCode.UNKNOWN),
        ],
    )
    def test_from_value(self, value: Any, expected: ARStatusCode) -> None:
        """from_value maps known strings, falls back to UNKNOWN."""

        assert ARStatusCode.from_value(value) == expected
