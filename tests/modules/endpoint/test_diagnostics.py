"""Tests for the diagnostics endpoint helpers."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.endpoint import diagnostics
from asusrouter.modules.endpoint.diagnostics import (
    DIAG_DURATION,
    DIAG_POINT,
    diag_window,
    read_diag_contents,
)


def test_diag_window(monkeypatch: pytest.MonkeyPatch) -> None:
    """The window carries the current time and the fixed span."""

    monkeypatch.setattr(diagnostics.time, "time", lambda: 1700000000.7)

    assert diag_window() == {
        "ts": 1700000000,
        "duration": DIAG_DURATION,
        "point": DIAG_POINT,
    }


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({"contents": [["a"]]}, [["a"]]),
        ({"contents": []}, []),
        ({"contents": "rows"}, None),
        ({}, None),
        (None, None),
    ],
    ids=["rows", "empty", "not-list", "missing", "not-dict"],
)
def test_read_diag_contents(data: Any, expected: list[Any] | None) -> None:
    """Rows are returned only when the reply holds a list."""

    assert read_diag_contents(data) == expected
