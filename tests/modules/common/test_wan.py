"""Tests for the common WAN enums."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.common.wan import (
    ARWanAuxState,
    ARWanState,
    ARWanStopReason,
)
from asusrouter.modules.wan import enums

_ENUMS = [ARWanAuxState, ARWanState, ARWanStopReason]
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


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0", ARWanState.INITIALIZING),
        ("2", ARWanState.CONNECTED),
        ("4", ARWanState.STOPPED),
        ("6", ARWanState.STOPPING),
        ("7", ARWanState.UNKNOWN),
    ],
)
def test_state_from_raw(raw: str, expected: ARWanState) -> None:
    """The raw nvram string maps to the FW `WAN_STATE_*` value."""

    assert ARWanState.from_value(raw) is expected


@pytest.mark.parametrize("enum", _ENUMS, ids=lambda e: e.__name__)
def test_reexported(enum: Any) -> None:
    """The WAN module re-exports the same enums."""

    assert getattr(enums, enum.__name__) is enum
