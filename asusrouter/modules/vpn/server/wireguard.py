"""WireGuard server backend for the VPN module."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
import re
from typing import Any
from urllib.parse import unquote

from asusrouter.modules.common.command import ARService
from asusrouter.modules.endpoint.hooks import ARHook, ARHookCall, hook_value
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
    ARVpnProtocol,
    ARVpnServerField,
    ARVpnState,
)
from asusrouter.tools.converters.raw import raw_to_bool, raw_to_int, raw_to_str
from asusrouter.tools.identifiers import IpAddress, IpInterface, Password
from asusrouter.tools.identifiers.ip import (
    read_ip_interface_list,
    split_host_port,
)
from asusrouter.tools.readers.table import read_table
from asusrouter.tools.units.data import UnitOfData, read_data

# Single WireGuard server unit on current firmware
UNIT = 1

# Peer slots to probe; the status hook on real devices exposes ten
MAX_PEERS = 10

HOOK = ARHook.WIREGUARD_SERVER_STATUS

# The `wg show` text, not JSON, so it is requested on its own
STATS_HOOK: ARHookCall = (ARHook.NVRAM_DUMP, '"wgs.log",""')

# Where the source keeps the raw `wg show` text
STATS_KEY = "wireguard_server_stats"

# Fields of the status hook reply
_KEY_CLIENT_STATUS = "client_status"
_KEY_INDEX = "index"
_KEY_STATUS = "status"

# Lines of a peer in the `wg show` text
_LINE_ENDPOINT = "endpoint"
_LINE_HANDSHAKE = "latest handshake"
_LINE_PEER = "peer"
_LINE_TRANSFER = "transfer"

# Seconds since the handshake, added by the firmware
_HANDSHAKE_RE = re.compile(r"\(sec:(\d+)\)")
_HANDSHAKE_NOW = "Now"
_TRANSFER_RE = re.compile(
    r"([\d.]+) (B|[KMGT]iB) received, ([\d.]+) (B|[KMGT]iB) sent"
)

# The age is in whole seconds, so the same handshake moves between reads
_HANDSHAKE_JITTER = timedelta(seconds=5)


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
        items.append(ARNvramIndexSource(ARNvramIndexType.WGS_PEER_PUB, index))
    return items


def _read_endpoint(value: str) -> dict[ARVpnPeerField, Any]:
    """Read the public address and port of a peer."""

    host, port = split_host_port(value)
    address = IpAddress.from_value_safe(host.strip("[]"))
    if address is None:
        return {}

    fields: dict[ARVpnPeerField, Any] = {
        ARVpnPeerField.REMOTE_ADDRESS: address
    }
    if port is not None:
        fields[ARVpnPeerField.REMOTE_PORT] = port
    return fields


def _read_handshake(value: str, now: datetime) -> dict[ARVpnPeerField, Any]:
    """Read when the latest handshake of a peer happened."""

    if value.startswith(_HANDSHAKE_NOW):
        return {ARVpnPeerField.LATEST_HANDSHAKE: now}

    match = _HANDSHAKE_RE.search(value)
    if match is None:
        return {}

    age = timedelta(seconds=int(match[1]))
    return {ARVpnPeerField.LATEST_HANDSHAKE: now - age}


def _read_size(value: str, unit: str) -> int | None:
    """Read a data size as bytes."""

    return read_data(UnitOfData(unit))(value)


def _read_transfer(value: str) -> dict[ARVpnPeerField, Any]:
    """Read the data received from and sent to a peer."""

    match = _TRANSFER_RE.search(value)
    if match is None:
        return {}

    rx = _read_size(match[1], match[2])
    tx = _read_size(match[3], match[4])
    # The router counts for itself, the peer has the other direction
    return {
        ARVpnPeerField.DOWNLOAD: tx,
        ARVpnPeerField.RX: rx,
        ARVpnPeerField.TX: tx,
        ARVpnPeerField.UPLOAD: rx,
    }


def read_stats(
    content: Any, now: datetime
) -> dict[str, dict[ARVpnPeerField, Any]]:
    """Read the live fields of every peer by its public key."""

    peers: dict[str, dict[ARVpnPeerField, Any]] = {}
    peer: dict[ARVpnPeerField, Any] | None = None

    for line in (raw_to_str(content) or "").splitlines():
        name, _, value = line.strip().partition(": ")
        if name == _LINE_PEER:
            peer = peers.setdefault(value, {})
        elif peer is None:
            continue
        elif name == _LINE_ENDPOINT:
            peer.update(_read_endpoint(value))
        elif name == _LINE_HANDSHAKE:
            peer.update(_read_handshake(value, now))
        elif name == _LINE_TRANSFER:
            peer.update(_read_transfer(value))

    return peers


def server_enabled(data: dict[str, Any]) -> bool:
    """Whether the WireGuard server is enabled."""

    return raw_to_bool(data.get(ARNvramType.WGS_ENABLE.value)) is True


def _previous_peers(previous: Any) -> dict[int, dict[ARVpnPeerField, Any]]:
    """Get the peers of the previous result."""

    if not isinstance(previous, dict):
        return {}

    server = previous.get(ARVpnProtocol.WIREGUARD, {}).get(UNIT, {})
    peers: dict[int, dict[ARVpnPeerField, Any]] = server.get(
        ARVpnServerField.CLIENTS, {}
    )
    return peers


def _keep_handshake(
    peer: dict[ARVpnPeerField, Any], previous: dict[ARVpnPeerField, Any]
) -> None:
    """Keep the previous time of the same handshake."""

    latest = peer.get(ARVpnPeerField.LATEST_HANDSHAKE)
    known = previous.get(ARVpnPeerField.LATEST_HANDSHAKE)
    if (
        latest is not None
        and known is not None
        and abs(latest - known) <= _HANDSHAKE_JITTER
    ):
        peer[ARVpnPeerField.LATEST_HANDSHAKE] = known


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


def translate(
    data: dict[str, Any], previous: Any = None
) -> dict[int, dict[ARVpnServerField, Any]]:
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
        stats = read_stats(
            data.get(STATS_KEY), datetime.now(UTC).replace(microsecond=0)
        )
        known = _previous_peers(previous)
        for index, peer in peers.items():
            key = _decode(data.get(ARNvramIndexType.WGS_PEER_PUB.key(index)))
            peer.update(stats.get(key or "", {}))
            _keep_handshake(peer, known.get(index, {}))
        fields[ARVpnServerField.CLIENTS] = peers

    return {UNIT: fields}
