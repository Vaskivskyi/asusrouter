"""Tests for asusrouter.modules.ports.base."""

from __future__ import annotations

import logging
from typing import Any

import pytest

from asusrouter.modules.ports import (
    ARPortCapability,
    ARPortFlag,
    ARPortSpeed,
    ARPortType,
    ARUSBSpeed,
    base,
    read_port_capabilities,
    read_port_flags,
    read_port_kind,
    read_port_speed,
    read_port_type,
)


def _caps(*true_caps: ARPortCapability) -> dict[ARPortCapability, bool]:
    """Build full capability dict with given caps True, rest False."""

    true_set = set(true_caps)
    return {cap: cap in true_set for cap in ARPortCapability if cap.value >= 0}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # Non-int and negative -> early return
        (None, {}),
        ("str", {}),
        (-1, {}),
        # Zero -> all False
        (0, _caps()),
        # Single capability bits
        (1, _caps(ARPortCapability.WAN)),
        (2, _caps(ARPortCapability.LAN)),
        (128, _caps(ARPortCapability.USB)),
        (1 << 11, _caps(ARPortCapability.POE)),
        (1 << 12, _caps(ARPortCapability.WANAUTO)),
        (1 << 13, _caps(ARPortCapability.INTRAMODULE)),
        (1 << 30, _caps(ARPortCapability.DUALWAN_PRIMARY)),
        # Multiple capability bits
        (3, _caps(ARPortCapability.WAN, ARPortCapability.LAN)),
        (
            (1 << 0) | (1 << 1) | (1 << 30),
            _caps(
                ARPortCapability.WAN,
                ARPortCapability.LAN,
                ARPortCapability.DUALWAN_PRIMARY,
            ),
        ),
    ],
)
def test_read_port_capabilities(
    raw: Any, expected: dict[ARPortCapability, bool]
) -> None:
    """Test read_port_capabilities."""

    assert read_port_capabilities(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, []),
        ("", []),
        ("-1", []),
        ("0", []),
        ("1", [ARPortFlag.BYPASS_CABLE_DIAG]),
        ("2", [ARPortFlag.CANNOT_USE_AS_WAN]),
        ("3", [ARPortFlag.BYPASS_CABLE_DIAG, ARPortFlag.CANNOT_USE_AS_WAN]),
        # Unknown bits are dropped
        ("5", [ARPortFlag.BYPASS_CABLE_DIAG]),
    ],
)
def test_read_port_flags(raw: Any, expected: list[ARPortFlag]) -> None:
    """Port flag bits read into named flags."""

    assert read_port_flags(raw) == expected


@pytest.mark.parametrize(
    ("capabilities", "expected"),
    [
        # Empty dict -> UNKNOWN
        ({}, ARPortType.UNKNOWN),
        # Each mapped capability
        ({ARPortCapability.WAN: True}, ARPortType.WAN),
        ({ARPortCapability.LAN: True}, ARPortType.LAN),
        ({ARPortCapability.USB: True}, ARPortType.USB),
        ({ARPortCapability.MOCA: True}, ARPortType.MOCA),
        # Order: WAN checked before LAN -> WAN wins
        (
            {ARPortCapability.WAN: True, ARPortCapability.LAN: True},
            ARPortType.WAN,
        ),
        # Unmapped capability -> UNKNOWN
        ({ARPortCapability.GAME: True}, ARPortType.UNKNOWN),
        ({ARPortCapability.POE: True}, ARPortType.UNKNOWN),
        ({ARPortCapability.WANAUTO: True}, ARPortType.UNKNOWN),
        ({ARPortCapability.INTRAMODULE: True}, ARPortType.UNKNOWN),
        # Mapped caps all False -> UNKNOWN
        (
            {ARPortCapability.WAN: False, ARPortCapability.LAN: False},
            ARPortType.UNKNOWN,
        ),
    ],
)
def test_read_port_type(
    capabilities: dict[ARPortCapability, bool], expected: ARPortType
) -> None:
    """Test read_port_type."""

    assert read_port_type(capabilities) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("U1", ARPortType.USB),
        ("L1", ARPortType.ETHERNET),
        ("W0", ARPortType.ETHERNET),
        ("AI", ARPortType.ETHERNET),
        ("SFP", ARPortType.ETHERNET),
    ],
)
def test_read_port_kind(name: str, expected: ARPortType) -> None:
    """Test read_port_kind."""

    assert read_port_kind(name) is expected


@pytest.mark.parametrize(
    ("port_type", "raw", "expected"),
    [
        # USB branch
        (ARPortType.USB, 5000, ARUSBSpeed.USB3),
        (ARPortType.USB, 0, ARUSBSpeed.DOWN),
        (ARPortType.USB, 999, ARUSBSpeed.UNKNOWN),
        # Ethernet branch - various non-USB port types
        (ARPortType.LAN, 1000, ARPortSpeed.MBPS_1000),
        (ARPortType.WAN, 0, ARPortSpeed.DOWN),
        (ARPortType.ETHERNET, 100, ARPortSpeed.MBPS_100),
        (ARPortType.SFPP, 10000, ARPortSpeed.MBPS_10000),
        (ARPortType.LAN, 999, ARPortSpeed.UNKNOWN),
    ],
)
def test_read_port_speed(
    port_type: ARPortType,
    raw: int,
    expected: ARPortSpeed | ARUSBSpeed,
) -> None:
    """Test read_port_speed."""

    assert read_port_speed(port_type, raw) == expected


class TestWarnUnknownPort:
    """Tests for warn_unknown_port."""

    def test_warns_on_first_occurrence(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A new unknown value is logged once."""

        with caplog.at_level(logging.WARNING, logger=base._LOGGER.name):
            base.warn_unknown_port("ZZ9")

        assert sum("ZZ9" in r.getMessage() for r in caplog.records) == 1

    def test_does_not_repeat_same_value(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The same value is logged only once across calls."""

        with caplog.at_level(logging.WARNING, logger=base._LOGGER.name):
            base.warn_unknown_port("ZZ9")
            base.warn_unknown_port("ZZ9")

        assert sum("ZZ9" in r.getMessage() for r in caplog.records) == 1

    def test_warns_each_distinct_value(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Distinct unknown values are each logged once."""

        with caplog.at_level(logging.WARNING, logger=base._LOGGER.name):
            base.warn_unknown_port("ZZ9")
            base.warn_unknown_port("YY8")

        messages = [r.getMessage() for r in caplog.records]
        assert sum("ZZ9" in m for m in messages) == 1
        assert sum("YY8" in m for m in messages) == 1
