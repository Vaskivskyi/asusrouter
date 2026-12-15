"""Classic (non-Fusion) VPN client backend for the VPN module."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, tzinfo
import re
from typing import Any

from asusrouter.modules.common.command import ARService
from asusrouter.modules.nvram import (
    ARNvramIndexSource,
    ARNvramIndexType,
    ARNvramItem,
    ARNvramType,
    nvram_arguments,
)
from asusrouter.modules.service.action import (
    ID_KEY,
    ARServiceInput,
    service_with_arg,
)
from asusrouter.modules.vpn.client import wireguard
from asusrouter.modules.vpn.enums import (
    ARVpnClientField,
    ARVpnError,
    ARVpnProtocol,
    ARVpnState,
)
from asusrouter.tools.converters.raw import raw_convert, raw_to_int, raw_to_str
from asusrouter.tools.identifiers import IpAddress, Username
from asusrouter.tools.identifiers.ip import split_host_port
from asusrouter.tools.readers.table import read_table

# OpenVPN client units exposed by the firmware
UNITS = (1, 2, 3, 4, 5)

# Key under which the source stashes the FETCH_VPN_STATUS result
STATUS_KEY = "_vpn_status"

# FETCH_VPN_STATUS JS variables per OpenVPN client unit
_STATUS_IP = "vpn_client{}_ip"
_STATUS_TEXT = "vpn_client{}_status"

# Values that mean "no data" in the status endpoint
_EMPTY = ("", "None")

# OpenVPN status `Updated` stamp, device local time: 2.5+ first, then 2.4
_SINCE_FORMATS = ("%Y-%m-%d %H:%M:%S", "%a %b %d %H:%M:%S %Y")

# OpenVPN client nvram key -> field, converter (`vpn_client{unit}_*`)
_OVPN: tuple[
    tuple[ARNvramIndexType, ARVpnClientField, Callable[[Any], Any]], ...
] = (
    (ARNvramIndexType.VPN_CLIENT_DESC, ARVpnClientField.NAME, raw_to_str),
    (ARNvramIndexType.VPN_CLIENT_ADDR, ARVpnClientField.SERVER, raw_to_str),
    (
        ARNvramIndexType.VPN_CLIENT_PORT,
        ARVpnClientField.SERVER_PORT,
        raw_to_int,
    ),
    (
        ARNvramIndexType.VPN_CLIENT_USERNAME,
        ARVpnClientField.USERNAME,
        Username.from_value_safe,
    ),
)

# Status token -> field, converter (parsed from the unit's status text)
_STATS: tuple[tuple[str, ARVpnClientField, Callable[[Any], Any]], ...] = (
    ("TCP/UDP read bytes", ARVpnClientField.RX_BYTES, raw_to_int),
    ("TCP/UDP write bytes", ARVpnClientField.TX_BYTES, raw_to_int),
    ("TUN/TAP read bytes", ARVpnClientField.TUN_TAP_RX_BYTES, raw_to_int),
    ("TUN/TAP write bytes", ARVpnClientField.TUN_TAP_TX_BYTES, raw_to_int),
    ("Auth read bytes", ARVpnClientField.AUTH_RX_BYTES, raw_to_int),
    ("pre-compress bytes", ARVpnClientField.PRE_COMPRESS_BYTES, raw_to_int),
    ("post-compress bytes", ARVpnClientField.POST_COMPRESS_BYTES, raw_to_int),
    (
        "pre-decompress bytes",
        ARVpnClientField.PRE_DECOMPRESS_BYTES,
        raw_to_int,
    ),
    (
        "post-decompress bytes",
        ARVpnClientField.POST_DECOMPRESS_BYTES,
        raw_to_int,
    ),
)


def nvram_items() -> list[ARNvramItem]:
    """Return the nvram items required to read every classic client unit."""

    items: list[ARNvramItem] = [ARNvramType.VPN_CLIENT_EAS]
    for unit in UNITS:
        items.append(
            ARNvramIndexSource(ARNvramIndexType.VPN_CLIENT_STATE, unit)
        )
        items.append(
            ARNvramIndexSource(ARNvramIndexType.VPN_CLIENT_ERRNO, unit)
        )
        items.extend(ARNvramIndexSource(kind, unit) for kind, _, _ in _OVPN)
    for unit in wireguard.UNITS:
        items.append(ARNvramIndexSource(ARNvramIndexType.WGC_ENABLE, unit))
        items.extend(wireguard.nvram_items(unit))
    return items


def read_errno(data: dict[str, Any], unit: int) -> ARVpnError | None:
    """Read the OpenVPN error of a client unit."""

    errno: ARVpnError | None = raw_convert(
        data.get(ARNvramIndexType.VPN_CLIENT_ERRNO.key(unit)),
        ARVpnError.from_value,
    )
    return errno


def _clean(value: Any) -> str | None:
    """Return a status value, or None when it is a placeholder."""

    text = raw_to_str(value)
    return None if text is None or text in _EMPTY else text


def _ip(value: Any) -> IpAddress | None:
    """Parse an IP, treating the unspecified address (all-zero) as absent."""

    ip = IpAddress.from_value_safe(_clean(value))
    return ip if ip is not None and ip.to_int() != 0 else None


def _status_data(data: dict[str, Any]) -> dict[str, Any]:
    """Return the FETCH_VPN_STATUS block the source stashed, if any."""

    status = data.get(STATUS_KEY)
    return status if isinstance(status, dict) else {}


def _enabled_units(data: dict[str, Any]) -> set[int]:
    """Parse `vpn_clientx_eas` into the set of active OpenVPN units."""

    return _eas_units(data.get(ARNvramType.VPN_CLIENT_EAS.value))


def _eas_units(value: Any) -> set[int]:
    """Parse a `vpn_clientx_eas` value into its set of units."""

    text = raw_to_str(value)
    if text is None:
        return set()
    return {n for part in text.split(",") if (n := raw_to_int(part))}


def _since(value: str, zone: tzinfo | None) -> datetime | None:
    """Read the `Updated` stamp in the device's zone, None without one."""

    if zone is None:
        return None
    for fmt in _SINCE_FORMATS:
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=zone)
        except ValueError:
            continue
    return None


def _parse_status(
    raw: Any, zone: tzinfo | None = None
) -> dict[ARVpnClientField, Any]:
    """Parse a unit's OpenVPN status text into live fields."""

    text = _clean(raw)
    if text is None:
        return {}

    fields: dict[ARVpnClientField, Any] = {}
    remote = re.search(r"REMOTE,(.*?)(?=>)", text)
    if remote:
        host = remote[1].partition(",")[0]
        address, remote_port = split_host_port(host)
        ip = _ip(address)
        if ip is not None:
            fields[ARVpnClientField.REMOTE_ADDRESS] = ip
        if remote_port is not None:
            fields[ARVpnClientField.REMOTE_PORT] = remote_port

    updated = re.search(r"Updated,(.*?)(?=>|$)", text)
    since = _since(updated[1].strip(), zone) if updated else None
    if since is not None:
        fields[ARVpnClientField.CONNECTED_SINCE] = since

    for token, field, converter in _STATS:
        match = re.search(rf"{re.escape(token)},(.*?)(?=>)", text)
        value = raw_convert(match[1] if match else None, converter)
        if value is not None:
            fields[field] = value

    return fields


def _openvpn(
    data: dict[str, Any],
    status: dict[str, Any],
    unit: int,
    enabled: set[int],
    zone: tzinfo | None,
) -> dict[ARVpnClientField, Any] | None:
    """Build an OpenVPN client profile, or None when the unit is empty."""

    fields = read_table(data, _OVPN, key=lambda kind: kind.key(unit))

    state = raw_convert(
        data.get(ARNvramIndexType.VPN_CLIENT_STATE.key(unit)),
        ARVpnState.from_value,
    )
    if state is not None:
        fields[ARVpnClientField.STATE] = state
        if state is ARVpnState.ERROR:
            errno = read_errno(data, unit)
            if errno is not None:
                fields[ARVpnClientField.STATE_REASON] = errno

    if not fields:
        return None

    fields[ARVpnClientField.PROTOCOL] = ARVpnProtocol.OPENVPN
    fields[ARVpnClientField.UNIT] = unit
    fields[ARVpnClientField.ENABLED] = unit in enabled

    address = _ip(status.get(_STATUS_IP.format(unit)))
    if address is not None:
        fields[ARVpnClientField.ADDRESS] = address
    fields.update(_parse_status(status.get(_STATUS_TEXT.format(unit)), zone))

    return fields


def _wireguard(
    data: dict[str, Any], unit: int
) -> dict[ARVpnClientField, Any] | None:
    """Build a WireGuard client profile, or None when the unit is empty."""

    fields = wireguard.read_peer(data, unit)

    enable = raw_convert(
        data.get(ARNvramIndexType.WGC_ENABLE.key(unit)), raw_to_int
    )
    if enable is None and not fields:
        return None

    fields[ARVpnClientField.PROTOCOL] = ARVpnProtocol.WIREGUARD
    fields[ARVpnClientField.UNIT] = unit
    fields[ARVpnClientField.ENABLED] = enable == 1
    return fields


def translate(
    data: dict[str, Any], zone: tzinfo | None = None
) -> dict[ARVpnProtocol, dict[int, dict[ARVpnClientField, Any]]]:
    """Translate raw data into classic client profiles grouped by protocol.

    `zone` is the device clock's offset; status stamps carry none.
    """

    status = _status_data(data)
    enabled = _enabled_units(data)

    result: dict[ARVpnProtocol, dict[int, dict[ARVpnClientField, Any]]] = {}
    for unit in UNITS:
        ovpn = _openvpn(data, status, unit, enabled, zone)
        if ovpn is not None:
            result.setdefault(ARVpnProtocol.OPENVPN, {})[unit] = ovpn
    for unit in wireguard.UNITS:
        wg = _wireguard(data, unit)
        if wg is not None:
            result.setdefault(ARVpnProtocol.WIREGUARD, {})[unit] = wg

    return result


def build_toggle_payload(
    protocol: ARVpnProtocol, unit: int, state: bool, eas: Any = None
) -> tuple[list[ARServiceInput], dict[str, Any]] | None:
    """Build the `(services, arguments)` to toggle a classic client, or None.

    OpenVPN clients use the per-unit `OPENVPN_CLIENT_*` service and the
    enabled units in `eas`, the current `vpn_clientx_eas`; WireGuard
    clients use `WIREGUARD_CLIENT_*` with the unit and the enable flag.
    Both reapply their routing rules, as the web panel does.
    """

    if protocol is ARVpnProtocol.OPENVPN:
        # Without the current list the other units would be lost
        if eas is None:
            return None
        current = _eas_units(eas)
        units = current | {unit} if state else current - {unit}
        service = (
            ARService.OPENVPN_CLIENT_START
            if state
            else ARService.OPENVPN_CLIENT_STOP
        )
        arguments = nvram_arguments(
            {
                ARNvramType.VPN_CLIENT_EAS: "".join(
                    f"{n}," for n in sorted(units)
                ),
                ID_KEY: unit,
            }
        )
        return [
            service_with_arg(service, unit, separator=""),
            service_with_arg(ARService.VPN_ROUTING_START, unit, separator=""),
        ], arguments

    if protocol is ARVpnProtocol.WIREGUARD:
        service = (
            ARService.WIREGUARD_CLIENT_START
            if state
            else ARService.WIREGUARD_CLIENT_STOP
        )
        arguments = nvram_arguments(
            {
                ARNvramType.WGC_ENABLE: state,
                ARNvramType.WGC_UNIT: unit,
                ID_KEY: unit,
            }
        )
        # The web panel reapplies the rules of all units for WireGuard
        return [
            service_with_arg(service, unit),
            service_with_arg(ARService.VPN_ROUTING_START, 0, separator=""),
        ], arguments

    return None
