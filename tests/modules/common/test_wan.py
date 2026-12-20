"""Tests for the common WAN enums."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.common.wan import (
    ARWanAuxState,
    ARWanRealIpState,
    ARWanState,
    ARWanStopReason,
)
from asusrouter.modules.wan import enums

_ENUMS = [ARWanAuxState, ARWanRealIpState, ARWanState, ARWanStopReason]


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


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0", ARWanRealIpState.INITIALIZING),
        ("1", ARWanRealIpState.FAILED),
        ("2", ARWanRealIpState.SUCCESS),
        ("3", ARWanRealIpState.UNKNOWN),
        ("", ARWanRealIpState.UNKNOWN),
    ],
)
def test_real_ip_state_from_raw(raw: str, expected: ARWanRealIpState) -> None:
    """The raw nvram string maps to the external IP check state."""

    assert ARWanRealIpState.from_value(raw) is expected


@pytest.mark.parametrize("enum", _ENUMS, ids=lambda e: e.__name__)
def test_reexported(enum: Any) -> None:
    """The WAN module re-exports the same enums."""

    assert getattr(enums, enum.__name__) is enum
