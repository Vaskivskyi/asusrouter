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


@pytest.mark.parametrize("enum", _ENUMS, ids=lambda e: e.__name__)
def test_reexported(enum: Any) -> None:
    """The parental control module re-exports the same enums."""

    assert getattr(enums, enum.__name__) is enum
