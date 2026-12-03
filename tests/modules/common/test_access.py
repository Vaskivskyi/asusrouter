"""Tests for the common access module."""

from __future__ import annotations

import pytest

from asusrouter.modules.common.access import ARAccessError
from asusrouter.modules.endpoint import error as endpoint_error


@pytest.mark.parametrize("member", list(ARAccessError), ids=lambda m: m.name)
def test_value_round_trips(member: ARAccessError) -> None:
    """Every member resolves from its own stored value."""

    assert ARAccessError.from_value(member.value) is member


def test_unknown_fallback() -> None:
    """An unrecognised value falls back to UNKNOWN."""

    assert ARAccessError.from_value(-12345) is ARAccessError.UNKNOWN


def test_endpoint_reexport() -> None:
    """The endpoint error module keeps exporting the enum."""

    assert endpoint_error.ARAccessError is ARAccessError
