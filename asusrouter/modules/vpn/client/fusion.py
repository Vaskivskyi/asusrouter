"""VPN Fusion client backend for the VPN module."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from asusrouter.modules.common.command import ARService
from asusrouter.modules.common.wan import ARWanStopReason
from asusrouter.modules.endpoint.hooks import ARHook
from asusrouter.modules.firmware import ARFirmwareType
from asusrouter.modules.nvram import (
    ARNvramIndexSource,
    ARNvramIndexType,
    ARNvramItem,
    ARNvramType,
    nvram_arguments,
)
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.support.helpers import support_value
from asusrouter.modules.vpn.client import classic, wireguard
from asusrouter.modules.vpn.enums import (
    ARVpnCapability,
    ARVpnClientField,
    ARVpnError,
    ARVpnProtocol,
    ARVpnState,
)
from asusrouter.tools.converters.raw import raw_convert, raw_to_int, raw_to_str
from asusrouter.tools.identifiers import Password, Username
from asusrouter.tools.readers.nvram_list import (
    get_field,
    split_rows,
    split_table,
)

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity
    from asusrouter.modules.service.action import ARServiceInput

STATUS_HOOK = ARHook.VPNC_STATUS
NONDEF_WAN_HOOK = ARHook.VPNC_NONDEF_WAN_PROFILES

# clientlist `>`-field positions
_F_NAME = 0
_F_PROTO = 1
_F_SERVER = 2
_F_USERNAME = 3
_F_PASSWORD = 4
_F_ACTIVATE = 5
_F_VPNC_IDX = 6
_F_REGION = 7

# Status hook `>`-field positions
_S_STATUS = 0
_S_REASON = 1
_S_VPNC_IDX = 2

# Live status code -> unified state
_STATE_MAP = {
    0: ARVpnState.ERROR,
    1: ARVpnState.CONNECTING,
    2: ARVpnState.CONNECTED,
    4: ARVpnState.ERROR,
    5: ARVpnState.DISCONNECTED,
    6: ARVpnState.ERROR,
}

# Providers with one active profile at a time in the web UI
_SINGLE_PROTOCOLS = frozenset({ARVpnProtocol.NORDVPN, ARVpnProtocol.SURFSHARK})

# Protocols reporting the WAN stop reason (`vpnc{idx}_sbstate_t`)
_WAN_REASON_PROTOCOLS = frozenset(
    {ARVpnProtocol.IPSEC, ARVpnProtocol.L2TP, ARVpnProtocol.PPTP}
)

# clientlist string field -> profile field, converter
_INFO: tuple[tuple[int, ARVpnClientField, Callable[[Any], Any]], ...] = (
    (_F_USERNAME, ARVpnClientField.USERNAME, Username.from_value_safe),
    (_F_PASSWORD, ARVpnClientField.PASSWORD, Password.from_value_safe),
    (_F_REGION, ARVpnClientField.REGION, raw_to_str),
)


@dataclass(frozen=True)
class _Context:
    """Router-global data shared by every profile in one translate pass."""

    data: dict[str, Any]
    pptp_options: list[str]
    status: dict[int, tuple[ARVpnState, int | None]]
    support: dict[int, bool]
    default_wan: int | None


def _capabilities(
    identity: ARDeviceIdentity | None,
) -> dict[ARVpnCapability, bool | int] | None:
    """VPN capabilities of the device, None when not known."""

    if identity is None:
        return None
    capabilities = support_value(
        identity.support, ARSupportType.VPN_CAPABILITIES
    )
    return capabilities if isinstance(capabilities, dict) else None


def max_active(identity: ARDeviceIdentity | None) -> int | None:
    """Max profiles active at once, None when not known."""

    return (_capabilities(identity) or {}).get(
        ARVpnCapability.FUSION_CONNECTIONS
    )


def in_use(clientlist: Any, identity: ARDeviceIdentity | None) -> bool:
    """Whether the device runs the Fusion backend."""

    # Merlin sets the `vpn_fusion` flag, but runs the classic clients
    if (
        identity is not None
        and identity.firmware.firmware_type is ARFirmwareType.MERLIN
    ):
        return False

    # The `vpn_fusion` flag decides; pre-Fusion builds keep a 5-column
    # `vpnc_clientlist`, so a filled list alone does not mean Fusion
    capabilities = _capabilities(identity)
    if capabilities is not None:
        return ARVpnCapability.FUSION in capabilities
    # Support not known yet: Fusion devices report a clientlist
    return raw_to_str(clientlist) is not None


def nvram_items() -> list[ARNvramItem]:
    """Return the nvram items required to read all Fusion client profiles."""

    items: list[ARNvramItem] = [
        ARNvramType.VPNC_CLIENTLIST,
        ARNvramType.VPNC_PPTP_OPTIONS,
        ARNvramType.VPNC_DEFAULT_WAN,
    ]
    # OpenVPN client config is in the clientlist, its error per unit
    items.extend(
        ARNvramIndexSource(ARNvramIndexType.VPN_CLIENT_ERRNO, unit)
        for unit in classic.UNITS
    )
    # WireGuard client config is per unit
    for unit in wireguard.UNITS:
        items.extend(wireguard.nvram_items(unit))
    return items


def _status(data: dict[str, Any]) -> dict[int, tuple[ARVpnState, int | None]]:
    """Map vpnc_idx -> (state, reason) from the status hook."""

    status: dict[int, tuple[ARVpnState, int | None]] = {}
    for parts in split_table(data.get(STATUS_HOOK.value)):
        vpnc_idx = raw_to_int(get_field(parts, _S_VPNC_IDX))
        if vpnc_idx is None:
            continue
        code = raw_to_int(get_field(parts, _S_STATUS))
        state = (
            _STATE_MAP.get(code, ARVpnState.UNKNOWN)
            if code is not None
            else ARVpnState.UNKNOWN
        )
        status[vpnc_idx] = (state, raw_to_int(get_field(parts, _S_REASON)))
    return status


def _default_wan_support(data: dict[str, Any]) -> dict[int, bool]:
    """Map vpnc_idx -> whether the profile supports default-WAN routing."""

    support: dict[int, bool] = {}
    for parts in split_table(data.get(NONDEF_WAN_HOOK.value)):
        vpnc_idx = raw_to_int(get_field(parts, 0))
        if vpnc_idx is None:
            continue
        # `0` means the profile is allowed on the default WAN
        support[vpnc_idx] = get_field(parts, 1) == "0"
    return support


def _base_fields(
    parts: list[str], position: int
) -> dict[ARVpnClientField, Any]:
    """Build the clientlist-derived fields of a profile."""

    protocol = ARVpnProtocol.from_value(get_field(parts, _F_PROTO))

    fields: dict[ARVpnClientField, Any] = {
        ARVpnClientField.NAME: raw_to_str(get_field(parts, _F_NAME)),
        ARVpnClientField.PROTOCOL: protocol,
        ARVpnClientField.POSITION: position,
        ARVpnClientField.ENABLED: get_field(parts, _F_ACTIVATE) == "1",
    }

    # WG/OVPN store their client unit here, PPTP/L2TP the server host
    server = get_field(parts, _F_SERVER)
    unit = raw_to_int(server)
    if unit is not None:
        fields[ARVpnClientField.UNIT] = unit
    elif server not in (None, ""):
        fields[ARVpnClientField.SERVER] = server

    vpnc_idx = raw_to_int(get_field(parts, _F_VPNC_IDX))
    if vpnc_idx is not None:
        fields[ARVpnClientField.VPNC_INDEX] = vpnc_idx

    for index, field, converter in _INFO:
        value = raw_convert(get_field(parts, index), converter)
        if value is not None:
            fields[field] = value

    return fields


def _reason(
    fields: dict[ARVpnClientField, Any], code: int | None, data: dict[str, Any]
) -> ARVpnError | ARWanStopReason | None:
    """Read why a profile failed, by its protocol."""

    protocol = fields[ARVpnClientField.PROTOCOL]
    # The status hook folds the OpenVPN error into conflict / auth only
    if protocol is ARVpnProtocol.OPENVPN:
        unit = fields.get(ARVpnClientField.UNIT)
        return classic.read_errno(data, unit) if unit is not None else None
    if protocol in _WAN_REASON_PROTOCOLS and code is not None:
        return ARWanStopReason.from_value(code)
    return None


def _apply_routing(
    fields: dict[ARVpnClientField, Any], vpnc_idx: int, ctx: _Context
) -> None:
    """Add live status and default-WAN routing keyed by vpnc_idx."""

    state = ctx.status.get(vpnc_idx)
    if state is not None:
        fields[ARVpnClientField.STATE] = state[0]
        # The reason is only meaningful for a failed connection
        if state[0] is ARVpnState.ERROR:
            reason = _reason(fields, state[1], ctx.data)
            if reason is not None:
                fields[ARVpnClientField.STATE_REASON] = reason
    if vpnc_idx in ctx.support:
        fields[ARVpnClientField.DEFAULT_WAN_SUPPORT] = ctx.support[vpnc_idx]
    if ctx.default_wan is not None:
        fields[ARVpnClientField.DEFAULT_WAN] = vpnc_idx == ctx.default_wan


def _profile(
    row: str, position: int, ctx: _Context
) -> dict[ARVpnClientField, Any] | None:
    """Build a single client profile, or None when the row is empty."""

    parts = row.split(">")
    if raw_to_str(get_field(parts, _F_NAME)) is None:
        return None

    fields = _base_fields(parts, position)

    option = (
        ctx.pptp_options[position]
        if position < len(ctx.pptp_options)
        else None
    )
    if option not in (None, "", "auto"):
        fields[ARVpnClientField.PPTP_OPTIONS] = option

    vpnc_idx = fields.get(ARVpnClientField.VPNC_INDEX)
    if vpnc_idx is not None:
        _apply_routing(fields, vpnc_idx, ctx)

    unit = fields.get(ARVpnClientField.UNIT)
    if (
        fields[ARVpnClientField.PROTOCOL] is ARVpnProtocol.WIREGUARD
        and unit is not None
    ):
        fields.update(wireguard.read_peer(ctx.data, unit))

    return fields


def translate(
    data: dict[str, Any],
) -> dict[ARVpnProtocol, dict[int, dict[ARVpnClientField, Any]]]:
    """Translate raw data into client profiles grouped by protocol."""

    rows = split_rows(data.get(ARNvramType.VPNC_CLIENTLIST.value))
    if not rows:
        return {}

    # Parallel list; a leading empty aligns it one ahead of the clientlist
    ctx = _Context(
        data=data,
        pptp_options=split_rows(data.get(ARNvramType.VPNC_PPTP_OPTIONS.value))[
            1:
        ],
        status=_status(data),
        support=_default_wan_support(data),
        default_wan=raw_to_int(data.get(ARNvramType.VPNC_DEFAULT_WAN.value)),
    )

    result: dict[ARVpnProtocol, dict[int, dict[ARVpnClientField, Any]]] = {}
    # Nameless rows still take a position
    for position, row in enumerate(row for row in rows if row != ""):
        fields = _profile(row, position, ctx)
        if fields is None:
            continue
        vpnc_idx = fields.get(ARVpnClientField.VPNC_INDEX, position)
        protocol = fields[ARVpnClientField.PROTOCOL]
        result.setdefault(protocol, {})[vpnc_idx] = fields

    return result


def _can_enable(
    rows: list[str], protocol: ARVpnProtocol, maximum: int | None
) -> bool:
    """Whether the web UI limits allow one more active profile."""

    active = [
        ARVpnProtocol.from_value(get_field(parts, _F_PROTO))
        for parts in (row.split(">") for row in rows)
        if get_field(parts, _F_ACTIVATE) == "1"
    ]
    if maximum is not None and len(active) >= maximum:
        return False
    return protocol not in _SINGLE_PROTOCOLS or protocol not in active


def build_toggle_payload(
    clientlist_raw: Any,
    protocol: ARVpnProtocol,
    unit: int,
    state: bool,
    maximum: int | None = None,
) -> tuple[list[ARServiceInput], dict[str, Any]] | None:
    """Build the `(services, arguments)` to toggle a Fusion client, or None.

    Locates the profile of `protocol` with client unit `unit`, flips its
    activate flag in a rewritten `vpnc_clientlist`, and targets it by position
    (`vpnc_unit`), mirroring the web UI's `VPNC_RESTART` / `VPNC_STOP` toggle.
    Enabling a profile over the web UI limits gives None.
    """

    rows = split_rows(clientlist_raw)
    position = 0
    target: int | None = None
    for index, row in enumerate(rows):
        if row == "":
            continue
        parts = row.split(">")
        if (
            ARVpnProtocol.from_value(get_field(parts, _F_PROTO)) is protocol
            and raw_to_int(get_field(parts, _F_SERVER)) == unit
            and len(parts) > _F_ACTIVATE
        ):
            # An active profile can be restarted at the limit
            if (
                state
                and parts[_F_ACTIVATE] != "1"
                and not _can_enable(rows, protocol, maximum)
            ):
                return None
            parts[_F_ACTIVATE] = "1" if state else "0"
            rows[index] = ">".join(parts)
            target = position
            break
        position += 1

    if target is None:
        return None

    service = ARService.VPNC_RESTART if state else ARService.VPNC_STOP
    arguments = nvram_arguments(
        {
            ARNvramType.VPNC_UNIT: target,
            ARNvramType.VPNC_CLIENTLIST: "<".join(rows),
        }
    )
    return [service], arguments
