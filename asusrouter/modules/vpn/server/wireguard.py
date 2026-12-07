"""WireGuard server backend for the VPN module."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from urllib.parse import unquote

from asusrouter.modules.common.command import ARService
from asusrouter.modules.endpoint.hooks import ARHook, hook_value
from asusrouter.modules.nvram import (
    ARNvramIndexSource,
    ARNvramIndexType,
    ARNvramItem,
    ARNvramType,
    nvram_arguments,
)
from asusrouter.modules.service.action import ID_KEY, ARServiceInput
from asusrouter.modules.vpn.enums import (
    ARVpnPeerField,
    ARVpnServerField,
    ARVpnState,
)
from asusrouter.tools.converters.raw import raw_to_bool, raw_to_int, raw_to_str
from asusrouter.tools.identifiers import IpInterface, Password
from asusrouter.tools.identifiers.ip import read_ip_interface_list
from asusrouter.tools.readers.table import read_table

# Single WireGuard server unit on current firmware
UNIT = 1

# Peer slots to probe; the status hook on real devices exposes ten
MAX_PEERS = 10

HOOK = ARHook.WIREGUARD_SERVER_STATUS

# Fields of the status hook reply
_KEY_CLIENT_STATUS = "client_status"
_KEY_INDEX = "index"
_KEY_STATUS = "status"


def _decode(value: Any) -> str | None:
    """URL-decode a percent-encoded nvram value (peer fields are encoded)."""

    text = raw_to_str(value)
    return unquote(text) if text is not None else None


def _decode_interfaces(value: Any) -> list[IpInterface]:
    """URL-decode then read a comma/whitespace list of IP interfaces."""

    return read_ip_interface_list(_decode(value))


# Server nvram key -> field, converter
_SETTINGS: tuple[
    tuple[ARNvramType, ARVpnServerField, Callable[[Any], Any]], ...
] = (
    (ARNvramType.WGS_ENABLE, ARVpnServerField.ENABLED, raw_to_bool),
    (
        ARNvramType.WGS_ADDR,
        ARVpnServerField.ADDRESS,
        IpInterface.from_value_safe,
    ),
    (ARNvramType.WGS_PORT, ARVpnServerField.PORT, raw_to_int),
    (ARNvramType.WGS_DNS, ARVpnServerField.ALLOW_DNS, raw_to_bool),
    (ARNvramType.WGS_NAT6, ARVpnServerField.NAT6, raw_to_bool),
    (ARNvramType.WGS_PSK, ARVpnServerField.PSK, raw_to_bool),
    (ARNvramType.WGS_ALIVE, ARVpnServerField.KEEPALIVE, raw_to_int),
    (ARNvramType.WGS_LANACCESS, ARVpnServerField.LAN_ACCESS, raw_to_bool),
    (ARNvramType.WGS_PUB, ARVpnServerField.PUBLIC_KEY, raw_to_str),
    (
        ARNvramType.WGS_PRIV,
        ARVpnServerField.PRIVATE_KEY,
        Password.from_value_safe,
    ),
)

# Per-peer nvram key -> field, converter (`wgs1_c{n}_*`)
_PEER: tuple[
    tuple[ARNvramIndexType, ARVpnPeerField, Callable[[Any], Any]], ...
] = (
    (ARNvramIndexType.WGS_PEER_ENABLE, ARVpnPeerField.ENABLED, raw_to_bool),
    (ARNvramIndexType.WGS_PEER_NAME, ARVpnPeerField.NAME, _decode),
    (
        ARNvramIndexType.WGS_PEER_ADDR,
        ARVpnPeerField.ADDRESS,
        _decode_interfaces,
    ),
    (
        ARNvramIndexType.WGS_PEER_AIPS,
        ARVpnPeerField.ALLOWED_IPS,
        _decode_interfaces,
    ),
    (
        ARNvramIndexType.WGS_PEER_CAIPS,
        ARVpnPeerField.CLIENT_ALLOWED_IPS,
        _decode_interfaces,
    ),
)


def build_toggle_payload(
    unit: int, state: bool
) -> tuple[list[ARServiceInput], dict[str, Any]]:
    """Build the `(services, arguments)` to enable/disable the WG server."""

    services: list[ARServiceInput] = [
        ARService.WIREGUARD_SERVER_RESTART,
        ARService.DNS_RESTART,
    ]
    arguments = nvram_arguments(
        {
            ARNvramType.WGS_ENABLE: state,
            ARNvramType.WGS_UNIT: unit,
            ID_KEY: unit,
        }
    )
    return services, arguments


def nvram_items() -> list[ARNvramItem]:
    """Return the nvram items to read the WireGuard server and its peers."""

    items: list[ARNvramItem] = [key for key, _, _ in _SETTINGS]
    for index in range(1, MAX_PEERS + 1):
        items.extend(ARNvramIndexSource(kind, index) for kind, _, _ in _PEER)
    return items


def _peer_status(data: dict[str, Any]) -> dict[int, ARVpnState]:
    """Map peer index -> live state from the status hook."""

    status: dict[int, ARVpnState] = {}
    hook = hook_value(data, HOOK)
    if not isinstance(hook, dict):
        return status

    for entry in hook.get(_KEY_CLIENT_STATUS, []):
        index = raw_to_int(entry.get(_KEY_INDEX))
        if index is None:
            continue
        state = raw_to_int(entry.get(_KEY_STATUS))
        status[index] = (
            ARVpnState.CONNECTED if state == 1 else ARVpnState.DISCONNECTED
        )

    return status


def _peer(
    data: dict[str, Any], index: int, status: dict[int, ARVpnState]
) -> dict[ARVpnPeerField, Any] | None:
    """Build a single peer entry, or None when the slot is empty."""

    fields = read_table(data, _PEER, key=lambda kind: kind.key(index))
    if not fields:
        return None

    if index in status:
        fields[ARVpnPeerField.STATE] = status[index]

    return fields


def translate(data: dict[str, Any]) -> dict[int, dict[ARVpnServerField, Any]]:
    """Translate raw data into the WireGuard server profile keyed by unit."""

    fields = read_table(data, _SETTINGS)
    if not fields:
        return {}

    status = _peer_status(data)
    peers = {
        index: peer
        for index in range(1, MAX_PEERS + 1)
        if (peer := _peer(data, index, status)) is not None
    }
    if peers:
        fields[ARVpnServerField.CLIENTS] = peers

    return {UNIT: fields}
