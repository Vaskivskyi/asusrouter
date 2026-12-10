"""Tests for the USB enums."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.usb.enums import ARUSBDeviceType


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("modem", ARUSBDeviceType.MODEM),
        ("printer", ARUSBDeviceType.PRINTER),
        ("storage", ARUSBDeviceType.STORAGE),
        ("nope", ARUSBDeviceType.UNKNOWN),
        (None, ARUSBDeviceType.UNKNOWN),
    ],
)
def test_device_type_from_value(value: Any, expected: ARUSBDeviceType) -> None:
    """Known device types resolve; others fall back."""

    assert ARUSBDeviceType.from_value(value) is expected
