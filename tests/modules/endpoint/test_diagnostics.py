"""Tests for the diagnostics endpoint helpers."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.endpoint import AREndpoint, diagnostics
from asusrouter.modules.endpoint.diagnostics import (
    DIAG_DURATION,
    DIAG_POINT,
    diag_request,
    diag_window,
    read_diag_contents,
)
from asusrouter.tools.identifiers import MacAddress


def test_diag_window(monkeypatch: pytest.MonkeyPatch) -> None:
    """The window carries the current time and the fixed span."""

    monkeypatch.setattr(diagnostics.time, "time", lambda: 1700000000.7)

    assert diag_window() == {
        "ts": 1700000000,
        "duration": DIAG_DURATION,
        "point": DIAG_POINT,
    }


_MAC = MacAddress.from_value("AA:BB:CC:00:00:01")


@pytest.mark.parametrize(
    ("endpoint", "kwargs", "expected"),
    [
        (
            AREndpoint.FETCH_DIAGNOSTICS_DATA,
            {"db": "dns_ping", "content": "a;b", "window": False},
            "db=dns_ping&content=a%3Bb",
        ),
        (
            AREndpoint.FETCH_DIAGNOSTICS_DATA,
            {"db": "sys_detect", "content": "x", "node": _MAC},
            (
                "ts=1700000000&duration=60&point=30&db=sys_detect&content=x"
                "&filter=node_mac%3Etxt%3EAA%3ABB%3ACC%3A00%3A00%3A01%3E0"
            ),
        ),
        (
            AREndpoint.FETCH_DIAGNOSTICS_ACTIVE_CLIENT,
            {"node": _MAC},
            (
                "ts=1700000000&duration=60&point=30"
                "&node_mac=AA%3ABB%3ACC%3A00%3A00%3A01"
            ),
        ),
        (
            AREndpoint.FETCH_DIAGNOSTICS_DATA,
            {},
            "ts=1700000000&duration=60&point=30",
        ),
    ],
    ids=["no-window", "data-filter", "active-client-field", "window-only"],
)
def test_diag_request(
    monkeypatch: pytest.MonkeyPatch,
    endpoint: AREndpoint,
    kwargs: dict[str, Any],
    expected: str,
) -> None:
    """Fields, window and node narrowing per endpoint."""

    monkeypatch.setattr(diagnostics.time, "time", lambda: 1700000000.7)

    assert diag_request(endpoint, **kwargs) == expected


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
