"""Tests for the file path tokens."""

from __future__ import annotations

import pytest

from asusrouter.tools.writers.path import UNKNOWN_IDENTITY, path_token


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("RT-AX88U", "RT-AX88U"),
        ("3.0.0.4.388_24762", "3.0.0.4.388_24762"),
        ("GT/BE19000 AI", "GT_BE19000_AI"),
        ("", UNKNOWN_IDENTITY),
        (None, UNKNOWN_IDENTITY),
        # Nothing survives the substitution but the separators
        ("///", UNKNOWN_IDENTITY),
    ],
)
def test_path_token(value: str | None, expected: str) -> None:
    """A value is reduced to a token usable in a file name."""

    assert path_token(value) == expected
