"""Tests for the traffic enums."""

from __future__ import annotations

import pytest

from asusrouter.modules.traffic.enums import ARTrafficPath, ARTrafficType

_MEMBERS = [*ARTrafficPath, *ARTrafficType]


@pytest.mark.parametrize(
    "member", _MEMBERS, ids=lambda m: f"{type(m).__name__}.{m.name}"
)
def test_value_round_trips(member: ARTrafficPath | ARTrafficType) -> None:
    """Every member resolves from its own stored value."""

    assert type(member).from_value(member.value) is member


@pytest.mark.parametrize("enum", [ARTrafficPath, ARTrafficType])
def test_unknown_fallback(
    enum: type[ARTrafficPath | ARTrafficType],
) -> None:
    """An unrecognised value falls back to UNKNOWN."""

    assert enum.from_value("zzz-not-a-real-enum-value") is enum.UNKNOWN
