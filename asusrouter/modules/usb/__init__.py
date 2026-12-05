"""USB module for AsusRouter."""

from __future__ import annotations

from asusrouter.modules.usb.device import ARUSBDevice
from asusrouter.modules.usb.enums import (
    ARUSBCapability,
    ARUSBDeviceType,
    ARUSBGeneration,
    ARUSBSpeed,
)

__all__ = [
    "ARUSBCapability",
    "ARUSBDevice",
    "ARUSBDeviceType",
    "ARUSBGeneration",
    "ARUSBSpeed",
]
