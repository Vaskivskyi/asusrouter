"""Base definitions for the ports module."""

# Port models and readers shared by the port_status and ethernet parsers;
# kept out of the package __init__ to avoid a circular import

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any

from asusrouter.modules.ports.enums import (
    ARPortCableStatus,
    ARPortCapability,
    ARPortFlag,
    ARPortProperty,
    ARPortsInfo,
    ARPortSpeed,
    ARPortType,
)
from asusrouter.modules.usb import ARUSBSpeed
from asusrouter.tools.converters.int import int_to_bits
from asusrouter.tools.converters.raw import raw_to_int
from asusrouter.tools.seen import ARSeenSet

_LOGGER = logging.getLogger(__name__)

# Top-level payload keys that also pick the parser: their presence tells
# the modern reply from the legacy one, so both readers share them
KEY_PORT_INFO = "port_info"
KEY_PORT_SPEED = "portSpeed"

# Raw port labels already reported as unknown, to warn only once each
_reported_unknown_ports = ARSeenSet()


def warn_unknown_port(value: str) -> None:
    """Warn once per distinct unknown raw port label."""

    if _reported_unknown_ports.add(value):
        _LOGGER.warning(
            "We found an unknown port type. Please, report this value: `%s`",
            value,
        )


@dataclass(frozen=True)
class ARPortCableState:
    """Diagnostic state of a single ethernet cable pair."""

    status: ARPortCableStatus
    length: int


@dataclass(frozen=True)
class ARPortsData:
    """Ports and node-level info reported by a single device.

    Each entry in `ports` is a property mapping that always carries
    `ARPortProperty.NATIVE_NAME`.
    """

    info: dict[ARPortsInfo, Any]
    ports: list[dict[ARPortProperty, Any]]


_FLAGS: list[ARPortFlag] = [flag for flag in ARPortFlag if flag.value >= 0]

_CAPABILITIES: list[ARPortCapability] = [
    cap for cap in ARPortCapability if cap.value >= 0
]

# The order is important: first matching capability wins
_PORT_CAPABILITY_TO_TYPE: dict[ARPortCapability, ARPortType] = {
    ARPortCapability.WAN: ARPortType.WAN,
    ARPortCapability.LAN: ARPortType.LAN,
    ARPortCapability.USB: ARPortType.USB,
    ARPortCapability.MOCA: ARPortType.MOCA,
}


def read_port_type(capabilities: dict[ARPortCapability, bool]) -> ARPortType:
    """Read port type from capability bits."""

    return next(
        (
            port_type
            for cap, port_type in _PORT_CAPABILITY_TO_TYPE.items()
            if capabilities.get(cap) is True
        ),
        ARPortType.UNKNOWN,
    )


def read_port_kind(name: str) -> ARPortType:
    """Read whether a port is USB or Ethernet from its native name."""

    # Both endpoints label the USB ports U1 and up
    return ARPortType.USB if name.startswith("U") else ARPortType.ETHERNET


def read_port_speed(
    port_type: ARPortType,
    raw: int,
) -> ARPortSpeed | ARUSBSpeed:
    """Read port link rate for the given port type."""

    if port_type == ARPortType.USB:
        return ARUSBSpeed.from_value(raw)
    return ARPortSpeed.from_value(raw)


def read_port_flags(raw: Any) -> list[ARPortFlag]:
    """Read the set port flag bits from raw integer."""

    value = raw_to_int(raw)
    if not isinstance(value, int) or value < 0:
        return []
    bits = int_to_bits(value)
    return [flag for flag in _FLAGS if flag.value in bits]


def read_port_capabilities(raw: Any) -> dict[ARPortCapability, bool]:
    """Read port capabilities from raw integer."""

    value = raw_to_int(raw)
    if not isinstance(value, int) or value < 0:
        return {}
    bits = int_to_bits(value)
    return {cap: cap.value in bits for cap in _CAPABILITIES}


__all__ = [
    "KEY_PORT_INFO",
    "KEY_PORT_SPEED",
    "ARPortCableState",
    "ARPortsData",
    "read_port_capabilities",
    "read_port_flags",
    "read_port_kind",
    "read_port_speed",
    "read_port_type",
]
