"""Tests for the DDNS enums."""

from __future__ import annotations

from asusrouter.modules.ddns.enums import ARDdnsStatus


def test_blank_status_is_unknown() -> None:
    """The blank NONE status value resolves to UNKNOWN."""

    assert ARDdnsStatus.NONE.value == ""
    assert ARDdnsStatus.from_value("") is ARDdnsStatus.UNKNOWN
