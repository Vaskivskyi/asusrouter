"""Tests for the support diagnostics module."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.support.diagnostics import translate_diagnostics
from asusrouter.modules.support.flag import ARSupportValue


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({ARSupportValue.CONNDIAG.value: 2}, True),
        ({ARSupportValue.CONNDIAG.value: "0"}, False),
        ({}, False),
    ],
)
def test_translate_diagnostics(data: Any, expected: bool) -> None:
    """Connection diagnostics support follows the `conndiag` flag."""

    assert translate_diagnostics(data) is expected
