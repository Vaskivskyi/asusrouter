"""WireGuard client config shared by the VPN client backends."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from asusrouter.modules.nvram import (
    ARNvramIndexSource,
    ARNvramIndexType,
    ARNvramItem,
)
from asusrouter.modules.vpn.enums import ARVpnClientField
from asusrouter.tools.converters.raw import raw_to_bool, raw_to_int, raw_to_str
from asusrouter.tools.identifiers import IpAddress, IpInterface, Password
from asusrouter.tools.identifiers.ip import read_ip_interface_list
from asusrouter.tools.readers.table import read_table

# Client units exposed by the firmware
UNITS = (1, 2, 3, 4, 5)

# Peer config nvram key -> field, converter
_FIELDS: tuple[
    tuple[ARNvramIndexType, ARVpnClientField, Callable[[Any], Any]], ...
] = (
    (
        ARNvramIndexType.WGC_PRIV,
        ARVpnClientField.PRIVATE_KEY,
        Password.from_value_safe,
    ),
    (
        ARNvramIndexType.WGC_ADDR,
        ARVpnClientField.ADDRESS,
        IpInterface.from_value_safe,
    ),
    (
        ARNvramIndexType.WGC_DNS,
        ARVpnClientField.DNS,
        IpAddress.from_value_safe,
    ),
    (ARNvramIndexType.WGC_MTU, ARVpnClientField.MTU, raw_to_int),
    (ARNvramIndexType.WGC_PPUB, ARVpnClientField.PUBLIC_KEY, raw_to_str),
    (
        ARNvramIndexType.WGC_PSK,
        ARVpnClientField.PSK,
        Password.from_value_safe,
    ),
    (
        ARNvramIndexType.WGC_AIPS,
        ARVpnClientField.ALLOWED_IPS,
        read_ip_interface_list,
    ),
    (
        ARNvramIndexType.WGC_EP_ADDR,
        ARVpnClientField.ENDPOINT_ADDRESS,
        IpAddress.from_value_safe,
    ),
    (
        ARNvramIndexType.WGC_EP_PORT,
        ARVpnClientField.ENDPOINT_PORT,
        raw_to_int,
    ),
    (ARNvramIndexType.WGC_ALIVE, ARVpnClientField.KEEPALIVE, raw_to_int),
    (ARNvramIndexType.WGC_NAT, ARVpnClientField.NAT, raw_to_bool),
)


def nvram_items(unit: int) -> list[ARNvramItem]:
    """Return the peer config nvram items of a client unit."""

    return [ARNvramIndexSource(kind, unit) for kind, _, _ in _FIELDS]


def read_peer(data: dict[str, Any], unit: int) -> dict[ARVpnClientField, Any]:
    """Read the peer config of a client unit."""

    return read_table(data, _FIELDS, key=lambda kind: kind.key(unit))


__all__ = [
    "UNITS",
    "nvram_items",
    "read_peer",
]
