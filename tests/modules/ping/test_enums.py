"""Tests for the ping enums."""

from __future__ import annotations

from asusrouter.modules.ping.enums import ARPingStatus


def test_finished_code() -> None:
    """`3` maps to FINISHED."""

    assert ARPingStatus.from_value("3") is ARPingStatus.FINISHED


def test_unknown_fallback() -> None:
    """An unrecognised value falls back to UNKNOWN."""

    assert ARPingStatus.from_value("1") is ARPingStatus.UNKNOWN
