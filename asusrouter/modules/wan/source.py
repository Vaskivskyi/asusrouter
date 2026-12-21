"""WAN data source for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass, field
from ipaddress import IPv4Address, IPv4Network
from typing import Any

from asusrouter.modules.common.connection import (
    ARConnectionMethod,
    ARConnectionStatus,
)
from asusrouter.modules.nvram import (
    ARNvramIndexSource,
    ARNvramIndexType,
    ARNvramItem,
    ARNvramType,
    async_fetch_values,
)
from asusrouter.modules.source import ARDataSource
from asusrouter.modules.wan.enums import (
    ARDualWanMode,
    ARWanAutoDetectState,
    ARWanAuxState,
    ARWanRealIpState,
    ARWanState,
    ARWanStopReason,
)
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_int, raw_to_str
from asusrouter.tools.identifiers import MacAddress
from asusrouter.tools.identifiers.ip import IpAddress
from asusrouter.tools.types import ARCallbackType

__all__ = [
    "WAN_UNITS",
    "ARDualWan",
    "ARWan",
    "ARWanAddress",
    "ARWanAggregation",
    "ARWanPPP",
    "ARWanSoftwire",
    "ARWanSource",
    "ARWanSourceUniversal",
    "ARWanUnit",
    "ARWanVlan",
    "ARWanWatchdog",
    "fetch_state",
    "translate_state",
]


# Units fetched for WAN (primary and secondary)
WAN_UNITS = (0, 1)

_IPV4 = 4

# Private WAN ranges as the FW counts them (`is_private_subnet`); unlike
# `ipaddress.is_private` this includes the CGNAT range 100.64.0.0/10
_PRIVATE_NETWORKS: tuple[IPv4Network, ...] = tuple(
    IPv4Network(network)
    for network in (
        "10.0.0.0/8",
        "100.64.0.0/10",
        "172.16.0.0/12",
        "192.0.0.0/29",
        "192.168.0.0/16",
    )
)


@dataclass
class ARWanAddress:
    """A WAN address block (the runtime `main` or configured `extra` set)."""

    ip: IpAddress | None = None
    gateway: IpAddress | None = None
    mask: IpAddress | None = None
    dns: list[IpAddress] = field(default_factory=list)
    lease: int | None = None
    expires: int | None = None


@dataclass
class ARWanVlan:
    """WAN VLAN tagging configuration."""

    tagged: bool = False
    vid: int | None = None


@dataclass
class ARWanPPP:
    """WAN PPP / PPPoE configuration."""

    echo: int | None = None
    echo_interval: int | None = None
    echo_failure: int | None = None
    conn: str | None = None
    heartbeat: str | None = None
    pppoe_ac: str | None = None
    pppoe_hostuniq: str | None = None
    pppoe_idletime: int | None = None
    pppoe_mru: int | None = None
    pppoe_mtu: int | None = None
    pppoe_options: str | None = None
    pppoe_service: str | None = None


@dataclass
class ARWanSoftwire:
    """WAN Softwire46 (IPv4-over-IPv6 transition) configuration."""

    dslite_mode: int | None = None
    dslite_service: str | None = None
    aftr: IpAddress | None = None
    b4addr: IpAddress | None = None
    peer: IpAddress | None = None
    prefix4: IpAddress | None = None
    prefix4_len: int | None = None
    prefix6: IpAddress | None = None
    prefix6_len: int | None = None
    ea_len: int | None = None
    offset: int | None = None
    psid: int | None = None
    psid_len: int | None = None


@dataclass
class ARWanUnit:
    """A single WAN unit (runtime status and configuration)."""

    index: int
    enable: bool = False
    primary: bool = False
    protocol: ARConnectionMethod = ARConnectionMethod.UNKNOWN
    state: ARWanState = ARWanState.UNKNOWN
    stop_reason: ARWanStopReason = ARWanStopReason.UNKNOWN
    aux_state: ARWanAuxState = ARWanAuxState.UNKNOWN
    link: bool = False
    real_ip: IpAddress | None = None
    real_ip_state: ARWanRealIpState = ARWanRealIpState.UNKNOWN
    main: ARWanAddress = field(default_factory=ARWanAddress)
    extra: ARWanAddress = field(default_factory=ARWanAddress)

    # Configuration
    mtu: int | None = None
    nat: bool = False
    dhcp_enable: bool = False
    dns_auto: bool = False
    dns_servers: list[IpAddress] = field(default_factory=list)
    hostname: str | None = None
    client_id: str | None = None
    vendor_id: str | None = None
    mac_clone: MacAddress | None = None
    vlan: ARWanVlan = field(default_factory=ARWanVlan)
    ppp: ARWanPPP = field(default_factory=ARWanPPP)
    softwire: ARWanSoftwire = field(default_factory=ARWanSoftwire)
    routing_isp: str | None = None
    routing_isp_enable: bool = False
    isp_country: str | None = None
    isp_list: str | None = None
    isp_num: str | None = None

    @property
    def private_address(self) -> bool | None:
        """Whether the WAN IP is private (FW rule), None when unknown."""

        if self.main.ip is None or self.main.ip.version != _IPV4:
            return None
        address = IPv4Address(str(self.main.ip))
        return any(address in network for network in _PRIVATE_NETWORKS)

    @property
    def connected(self) -> bool | None:
        """Whether the unit is up, None when its state is unknown."""

        if self.state is ARWanState.UNKNOWN:
            return None
        # FW UI rule (`state.js`)
        # TODO: a dual WAN standby unit (failover/fallback, not active) is
        # also reported connected here, while the UI shows it as standby
        return (
            self.state is ARWanState.CONNECTED
            and self.stop_reason is ARWanStopReason.NONE
            and self.aux_state is not ARWanAuxState.NO_PHY
        )


@dataclass
class ARDualWan:
    """Dual WAN configuration."""

    mode: ARDualWanMode = ARDualWanMode.UNKNOWN
    priority: list[str] = field(default_factory=list)
    state: bool = False
    capability: list[str] = field(default_factory=list)
    lan_port: int | None = None
    lb_ratio: tuple[int, int] | None = None
    standby: bool = False
    routing: bool = False
    usb_backup: bool = False
    autodetect: bool = False
    extwan: bool = False


@dataclass
class ARWanAggregation:
    """WAN link aggregation configuration."""

    state: bool = False
    ports: list[str] = field(default_factory=list)


@dataclass
class ARWanWatchdog:
    """WAN failover watchdog configuration."""

    enable: bool = False
    target: str | None = None
    interval: int | None = None
    max_fail: int | None = None
    failback_count: int | None = None


@dataclass
class ARWan:
    """The WAN state of the router."""

    active_unit: int | None = None
    units: dict[int, ARWanUnit] = field(default_factory=dict)
    dualwan: ARDualWan | None = None
    aggregation: ARWanAggregation | None = None
    watchdog: ARWanWatchdog | None = None
    internet_status: ARConnectionStatus = ARConnectionStatus.UNKNOWN
    autodetect_state: ARWanAutoDetectState = ARWanAutoDetectState.UNKNOWN

    @property
    def active(self) -> ARWanUnit | None:
        """The active WAN unit, None when unknown."""

        if self.active_unit is None:
            return None
        return self.units.get(self.active_unit)

    @property
    def internet(self) -> bool | None:
        """Whether the router has internet, None when unknown."""

        if self.internet_status is ARConnectionStatus.UNKNOWN:
            return None
        # `link_internet` can be stale
        unit = self.active
        connected = unit.connected if unit is not None else None
        if connected is None:
            return None
        return (
            connected and self.internet_status is ARConnectionStatus.CONNECTED
        )


# Flat (global) NVRAM members for the WAN state
_WAN_FLAT: tuple[ARNvramType, ...] = (
    ARNvramType.DUAL_WAN_CAPABILITY,
    ARNvramType.DUAL_WAN_CONFIG,
    ARNvramType.DUAL_WAN_EXTWAN,
    ARNvramType.DUAL_WAN_LANPORT,
    ARNvramType.DUAL_WAN_LB_RATIO,
    ARNvramType.DUAL_WAN_MODE,
    ARNvramType.DUAL_WAN_ROUTING,
    ARNvramType.DUAL_WAN_STANDBY,
    ARNvramType.DUAL_WAN_USB_BACKUP,
    ARNvramType.LINK_INTERNET,
    ARNvramType.LINK_WAN0,
    ARNvramType.LINK_WAN1,
    ARNvramType.WAN_AGGREGATION,
    ARNvramType.WAN_AGGREGATION_PORTS,
    ARNvramType.WAN_AUTODETECT,
    ARNvramType.WAN_AUTODETECT_STATE,
    ARNvramType.WAN_S46_AFTR,
    ARNvramType.WAN_S46_B4ADDR,
    ARNvramType.WATCHDOG_ENABLE,
    ARNvramType.WATCHDOG_FAILBACK_COUNT,
    ARNvramType.WATCHDOG_INTERVAL,
    ARNvramType.WATCHDOG_MAX_FAIL,
    ARNvramType.WATCHDOG_TARGET,
)

# Per-unit `(attribute, kind)` tables, one per dataclass
_ADDRESS: tuple[tuple[str, ARNvramIndexType, ARNvramIndexType], ...] = (
    # (attribute, main kind, extra kind)
    ("dns", ARNvramIndexType.WAN_DNS, ARNvramIndexType.WAN_DNS_X),
    ("expires", ARNvramIndexType.WAN_EXPIRES, ARNvramIndexType.WAN_EXPIRES_X),
    ("gateway", ARNvramIndexType.WAN_GATEWAY, ARNvramIndexType.WAN_GATEWAY_X),
    ("ip", ARNvramIndexType.WAN_IPADDR, ARNvramIndexType.WAN_IPADDR_X),
    ("lease", ARNvramIndexType.WAN_LEASE, ARNvramIndexType.WAN_LEASE_X),
    ("mask", ARNvramIndexType.WAN_NETMASK, ARNvramIndexType.WAN_NETMASK_X),
)
_PPP: tuple[tuple[str, ARNvramIndexType], ...] = (
    ("conn", ARNvramIndexType.WAN_PPP_CONN),
    ("echo", ARNvramIndexType.WAN_PPP_ECHO),
    ("echo_failure", ARNvramIndexType.WAN_PPP_ECHO_FAILURE),
    ("echo_interval", ARNvramIndexType.WAN_PPP_ECHO_INTERVAL),
    ("heartbeat", ARNvramIndexType.WAN_HEARTBEAT),
    ("pppoe_ac", ARNvramIndexType.WAN_PPPOE_AC),
    ("pppoe_hostuniq", ARNvramIndexType.WAN_PPPOE_HOSTUNIQ),
    ("pppoe_idletime", ARNvramIndexType.WAN_PPPOE_IDLETIME),
    ("pppoe_mru", ARNvramIndexType.WAN_PPPOE_MRU),
    ("pppoe_mtu", ARNvramIndexType.WAN_PPPOE_MTU),
    ("pppoe_options", ARNvramIndexType.WAN_PPPOE_OPTIONS),
    ("pppoe_service", ARNvramIndexType.WAN_PPPOE_SERVICE),
)
_SOFTWIRE: tuple[tuple[str, ARNvramIndexType], ...] = (
    ("dslite_mode", ARNvramIndexType.WAN_S46_DSLITE_MODE),
    ("dslite_service", ARNvramIndexType.WAN_S46_DSLITE_SVC),
    ("ea_len", ARNvramIndexType.WAN_S46_EALEN),
    ("offset", ARNvramIndexType.WAN_S46_OFFSET),
    ("peer", ARNvramIndexType.WAN_S46_PEER),
    ("prefix4", ARNvramIndexType.WAN_S46_PREFIX4),
    ("prefix4_len", ARNvramIndexType.WAN_S46_PREFIX4LEN),
    ("prefix6", ARNvramIndexType.WAN_S46_PREFIX6),
    ("prefix6_len", ARNvramIndexType.WAN_S46_PREFIX6LEN),
    ("psid", ARNvramIndexType.WAN_S46_PSID),
    ("psid_len", ARNvramIndexType.WAN_S46_PSIDLEN),
)
_UNIT: tuple[tuple[str, ARNvramIndexType], ...] = (
    ("aux_state", ARNvramIndexType.WAN_STATE_AUX),
    ("client_id", ARNvramIndexType.WAN_CLIENTID),
    ("hostname", ARNvramIndexType.WAN_HOSTNAME),
    ("isp_country", ARNvramIndexType.WAN_ISP_COUNTRY),
    ("isp_list", ARNvramIndexType.WAN_ISP_LIST),
    ("isp_num", ARNvramIndexType.WAN_ISP_NUM),
    ("mac_clone", ARNvramIndexType.WAN_MAC_CLONE),
    ("mtu", ARNvramIndexType.WAN_MTU),
    ("protocol", ARNvramIndexType.WAN_PROTO),
    ("real_ip", ARNvramIndexType.WAN_REALIP),
    ("real_ip_state", ARNvramIndexType.WAN_REALIP_STATE),
    ("routing_isp", ARNvramIndexType.WAN_ROUTING_ISP),
    ("state", ARNvramIndexType.WAN_STATE),
    ("stop_reason", ARNvramIndexType.WAN_STATE_SUB),
    ("vendor_id", ARNvramIndexType.WAN_VENDORID),
)
_UNIT_FLAGS: tuple[tuple[str, ARNvramIndexType], ...] = (
    ("dhcp_enable", ARNvramIndexType.WAN_DHCP_ENABLE),
    ("dns_auto", ARNvramIndexType.WAN_DNS_ENABLE),
    ("enable", ARNvramIndexType.WAN_ENABLE),
    ("nat", ARNvramIndexType.WAN_NAT),
    ("primary", ARNvramIndexType.WAN_PRIMARY),
    ("routing_isp_enable", ARNvramIndexType.WAN_ROUTING_ISP_ENABLE),
)
_UNIT_DNS = (ARNvramIndexType.WAN_DNS1, ARNvramIndexType.WAN_DNS2)
_VLAN: tuple[tuple[str, ARNvramIndexType], ...] = (
    ("tagged", ARNvramIndexType.WAN_DOT1Q),
    ("vid", ARNvramIndexType.WAN_VID),
)

# Indexed (per-unit) NVRAM members for the WAN state, from the tables
_WAN_INDEXED: tuple[ARNvramIndexType, ...] = (
    *(kind for _, main, extra in _ADDRESS for kind in (main, extra)),
    *(
        kind
        for table in (_PPP, _SOFTWIRE, _UNIT, _UNIT_FLAGS, _VLAN)
        for _, kind in table
    ),
    *_UNIT_DNS,
)


# Full NVRAM request for the WAN state, built once
_WAN_REQUEST: tuple[ARNvramItem, ...] = (
    *_WAN_FLAT,
    *(
        ARNvramIndexSource(kind, index)
        for index in WAN_UNITS
        for kind in _WAN_INDEXED
    ),
)


class ARWanSource(ARDataSource):
    """WAN data source for the connected router."""


# Universal instance - preferred
ARWanSourceUniversal: ARWanSource = ARWanSource()


_Indexed = dict[tuple[ARNvramIndexType, int | str], Any]


def _idx(
    indexed: _Indexed,
    kind: ARNvramIndexType,
    index: int,
    default: Any = None,
) -> Any:
    """Look up a translated indexed value, or `default` if absent."""

    value = indexed.get((kind, index))
    return default if value is None else value


def _read(
    indexed: _Indexed,
    index: int,
    table: tuple[tuple[str, ARNvramIndexType], ...],
) -> dict[str, Any]:
    """Read a `(attribute, kind)` table; absent values keep the defaults."""

    return {
        attr: value
        for attr, kind in table
        if (value := indexed.get((kind, index))) is not None
    }


def _parse_lb_ratio(raw: Any) -> tuple[int, int] | None:
    """Parse a `primary:secondary` load-balance ratio into two ints."""

    text = raw_to_str(raw)
    if not text:
        return None
    try:
        primary_raw, secondary_raw = text.split(":")
    except ValueError:
        return None
    primary, secondary = raw_to_int(primary_raw), raw_to_int(secondary_raw)
    if primary is None or secondary is None:
        return None
    return (primary, secondary)


def _build_address(
    indexed: _Indexed, index: int, *, extra: bool
) -> ARWanAddress:
    """Build a WAN address block for a unit (main or extra set)."""

    table = tuple(
        (attr, extra_kind if extra else main_kind)
        for attr, main_kind, extra_kind in _ADDRESS
    )
    return ARWanAddress(**_read(indexed, index, table))


def _build_vlan(indexed: _Indexed, index: int) -> ARWanVlan:
    """Build the VLAN config for a unit."""

    values = _read(indexed, index, _VLAN)
    return ARWanVlan(tagged=bool(values.get("tagged")), vid=values.get("vid"))


def _build_softwire(
    values: dict[Any, Any], indexed: _Indexed, index: int
) -> ARWanSoftwire:
    """Build the Softwire46 config for a unit (global AFTR/B4 included)."""

    return ARWanSoftwire(
        **_read(indexed, index, _SOFTWIRE),
        aftr=values.get(ARNvramType.WAN_S46_AFTR),
        b4addr=values.get(ARNvramType.WAN_S46_B4ADDR),
    )


def _build_unit(
    values: dict[Any, Any], indexed: _Indexed, index: int
) -> ARWanUnit:
    """Build a single WAN unit from translated values."""

    link_member = (
        ARNvramType.LINK_WAN0 if index == 0 else ARNvramType.LINK_WAN1
    )

    fields: dict[str, Any] = _read(indexed, index, _UNIT)
    for attr, kind in _UNIT_FLAGS:
        fields[attr] = bool(_idx(indexed, kind, index))

    return ARWanUnit(
        index=index,
        **fields,
        link=bool(values.get(link_member)),
        main=_build_address(indexed, index, extra=False),
        extra=_build_address(indexed, index, extra=True),
        dns_servers=[
            dns
            for kind in _UNIT_DNS
            if (dns := _idx(indexed, kind, index)) is not None
        ],
        vlan=_build_vlan(indexed, index),
        ppp=ARWanPPP(**_read(indexed, index, _PPP)),
        softwire=_build_softwire(values, indexed, index),
    )


def _build_dualwan(values: dict[Any, Any]) -> ARDualWan | None:
    """Build the dual WAN config, or None when not reported."""

    mode = values.get(ARNvramType.DUAL_WAN_MODE)
    priority = [
        item
        for item in (values.get(ARNvramType.DUAL_WAN_CONFIG) or [])
        if item
    ]
    if mode is None and not priority:
        return None

    state = len(priority) > 1 and priority[1] != "none"
    return ARDualWan(
        mode=ARDualWanMode.from_value(mode),
        priority=priority,
        state=state,
        capability=values.get(ARNvramType.DUAL_WAN_CAPABILITY) or [],
        lan_port=values.get(ARNvramType.DUAL_WAN_LANPORT),
        lb_ratio=_parse_lb_ratio(values.get(ARNvramType.DUAL_WAN_LB_RATIO)),
        standby=bool(values.get(ARNvramType.DUAL_WAN_STANDBY)),
        routing=bool(values.get(ARNvramType.DUAL_WAN_ROUTING)),
        usb_backup=bool(values.get(ARNvramType.DUAL_WAN_USB_BACKUP)),
        autodetect=bool(values.get(ARNvramType.WAN_AUTODETECT)),
        extwan=bool(values.get(ARNvramType.DUAL_WAN_EXTWAN)),
    )


def _build_aggregation(values: dict[Any, Any]) -> ARWanAggregation | None:
    """Build the WAN aggregation config, or None when not reported."""

    state = values.get(ARNvramType.WAN_AGGREGATION)
    ports = values.get(ARNvramType.WAN_AGGREGATION_PORTS)
    if state is None and not ports:
        return None

    return ARWanAggregation(state=bool(state), ports=ports or [])


def _build_watchdog(values: dict[Any, Any]) -> ARWanWatchdog | None:
    """Build the failover watchdog config, or None when not reported."""

    enable = values.get(ARNvramType.WATCHDOG_ENABLE)
    if enable is None:
        return None

    return ARWanWatchdog(
        enable=bool(enable),
        target=values.get(ARNvramType.WATCHDOG_TARGET) or None,
        interval=values.get(ARNvramType.WATCHDOG_INTERVAL),
        max_fail=values.get(ARNvramType.WATCHDOG_MAX_FAIL),
        failback_count=values.get(ARNvramType.WATCHDOG_FAILBACK_COUNT),
    )


def _active_unit(
    units: dict[int, ARWanUnit], dualwan: ARDualWan | None
) -> int:
    """Resolve the active unit as the device does (`get_wan_unit`)."""

    # Load balance: the first connected unit
    if dualwan is not None and dualwan.mode is ARDualWanMode.LOAD_BALANCE:
        candidates = (index for index, unit in units.items() if unit.connected)
    # Otherwise the primary unit, which a failover switch moves
    else:
        candidates = (index for index, unit in units.items() if unit.primary)
    return next(candidates, WAN_UNITS[0])


async def fetch_state(
    callback: ARCallbackType,
    source: ARWanSource,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> dict[Any, Any]:
    """Fetch the WAN state in a single batched NVRAM request."""

    return await async_fetch_values(fetch_data_callback, _WAN_REQUEST)


def translate_state(data: Any, **kwargs: Any) -> ARWan:
    """Translate the fetched WAN state into an `ARWan`."""

    if not isinstance(data, dict) or not data:
        return ARWan()

    # Re-key indexed values by (kind, index) once, so per-field lookups
    # are plain dict gets and not fresh source-object constructions
    indexed: _Indexed = {
        (key.kind, key.index): value
        for key, value in data.items()
        if isinstance(key, ARNvramIndexSource)
    }

    units = {index: _build_unit(data, indexed, index) for index in WAN_UNITS}
    dualwan = _build_dualwan(data)
    return ARWan(
        active_unit=_active_unit(units, dualwan),
        units=units,
        dualwan=dualwan,
        aggregation=_build_aggregation(data),
        watchdog=_build_watchdog(data),
        internet_status=data.get(
            ARNvramType.LINK_INTERNET, ARConnectionStatus.UNKNOWN
        ),
        autodetect_state=data.get(
            ARNvramType.WAN_AUTODETECT_STATE, ARWanAutoDetectState.UNKNOWN
        ),
    )


ARCallReg.register_source(
    ARWanSource, fetch_state=fetch_state, translate_state=translate_state
)
