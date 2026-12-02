"""Tests for the common parental control enums."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.common.parental_control import (
    ARParentalControlCapability,
    ARParentalControlType,
)
from asusrouter.modules.parental_control import enums

_ENUMS = [ARParentalControlCapability, ARParentalControlType]
_MEMBERS = [member for enum in _ENUMS for member in enum]


@pytest.mark.parametrize(
    "member", _MEMBERS, ids=lambda m: f"{type(m).__name__}.{m.name}"
)
def test_value_round_trips(member: Any) -> None:
    """Every member resolves from its own stored value."""

    assert type(member).from_value(member.value) is member


@pytest.mark.parametrize("enum", _ENUMS, ids=lambda e: e.__name__)
def test_unknown_fallback(enum: Any) -> None:
    """An unrecognised value falls back to UNKNOWN."""

    assert enum.from_value("zzz-not-a-real-enum-value") is enum.UNKNOWN


@pytest.mark.parametrize("enum", _ENUMS, ids=lambda e: e.__name__)
def test_reexported(enum: Any) -> None:
    """The parental control module re-exports the same enums."""

    assert getattr(enums, enum.__name__) is enum
