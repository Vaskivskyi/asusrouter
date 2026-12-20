"""USB device model for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from asusrouter.modules.usb.enums import ARUSBDeviceType, ARUSBSpeed
from asusrouter.tools.converters.raw import raw_to_int, raw_to_str
from asusrouter.tools.units import UnitOfData, read_data

# Asus reports sizes in KiB despite labelling them `_kb`
_kib_to_bytes = read_data(UnitOfData.KIBIBYTE)
# Sentinel the device uses for unavailable string fields
_UNAVAILABLE = "-1"

# Fields of a raw `devices` entry
_KEY_DEV_NAME = "dev_name"
_KEY_MANU = "manu"
_KEY_PRODUCT = "product"
_KEY_SERIAL = "serial"
_KEY_SIZE_KB = "size_kb"
_KEY_SPEED = "speed"
_KEY_TYPE = "type"
_KEY_USED_KB = "used_kb"


def _clean_str(value: Any) -> str | None:
    """Read a string field, mapping the `-1` sentinel to None."""

    text = raw_to_str(value)
    if text is None or text == _UNAVAILABLE:
        return None
    return text


@dataclass(frozen=True)
class ARUSBDevice:
    """A device connected to a USB port.

    Identity is the raw serial and manufacturer; everything else
    (location, capacity, negotiated speed, usage) is descriptive and
    excluded from equality so the same device matches across fetches
    and reconnects.
    """

    # Identity
    serial: str | None = None
    manufacturer_raw: str | None = None

    # Descriptive — not part of identity
    type: ARUSBDeviceType = field(
        default=ARUSBDeviceType.UNKNOWN, compare=False
    )
    product: str | None = field(default=None, compare=False)
    name: str | None = field(default=None, compare=False)
    speed: ARUSBSpeed = field(default=ARUSBSpeed.UNKNOWN, compare=False)
    position: str | None = field(default=None, compare=False)
    size: int | None = field(default=None, compare=False)
    used: int | None = field(default=None, compare=False)

    @classmethod
    def from_raw(cls, position: str, raw: dict[str, Any]) -> ARUSBDevice:
        """Build a device from a raw `devices` entry."""

        return cls(
            serial=_clean_str(raw.get(_KEY_SERIAL)),
            manufacturer_raw=_clean_str(raw.get(_KEY_MANU)),
            type=ARUSBDeviceType.from_value(raw.get(_KEY_TYPE)),
            product=_clean_str(raw.get(_KEY_PRODUCT)),
            name=_clean_str(raw.get(_KEY_DEV_NAME)),
            speed=ARUSBSpeed.from_value(raw_to_int(raw.get(_KEY_SPEED))),
            position=position,
            size=_kib_to_bytes(raw.get(_KEY_SIZE_KB)),
            used=_kib_to_bytes(raw.get(_KEY_USED_KB)),
        )


__all__ = ["ARUSBDevice"]
