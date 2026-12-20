"""Shared fixtures for the tools tests."""

from __future__ import annotations

import pytest

from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.firmware.version import ARFirmware


@pytest.fixture
def identity() -> ARDeviceIdentity:
    """Build a device identity complete enough to name written files."""

    value = ARDeviceIdentity()
    value._model = "RT-AX88U"
    value._firmware = ARFirmware(
        major=(3, 0, 0, 4), minor=388, build=24762, revision=1
    )
    return value
