"""Clients translation for AsusRouter."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
import re
from typing import Any

from asusrouter.modules.clients.models import (
    ARClient,
    ARClientConnection,
    ARClientLink,
)
from asusrouter.modules.common.connection import ARConnectionType
from asusrouter.modules.common.device import ARDeviceType
from asusrouter.modules.common.internet import ARInternetMode
from asusrouter.modules.common.ip import ARIPMethod
from asusrouter.modules.common.parental_control import ARParentalControlType
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.endpoint.hooks import ARHook, hook_value
from asusrouter.modules.network.enums import ARNetworkType
from asusrouter.modules.nvram import ARNvramType
from asusrouter.modules.wifi import ARWiFiAuth, ARWiFiBand, ARWiFiFrequency
from asusrouter.tools.converters.raw import raw_to_bool, raw_to_int, raw_to_str
from asusrouter.tools.identifiers import IpAddress, MacAddress, Ssid
from asusrouter.tools.readers.nvram_list import split_parallel
from asusrouter.tools.units import UnitOfDataRate, read_data_rate

# Link rates come as decimal Mbit/s; read them as bits/s
_read_mbps = read_data_rate(UnitOfDataRate.MEGABIT_PER_SECOND)

# Raw hook keys that are not clients
_SKIP_KEYS = frozenset({"maclist", "ClientAPILevel"})

# `isWL` / `wireless` value -> frequency (0 = wired; 3 normalizes to 5G)
_WL_FREQUENCY: dict[int, ARWiFiFrequency] = {
    1: ARWiFiFrequency.FREQ_2G,
    2: ARWiFiFrequency.FREQ_5G,
    4: ARWiFiFrequency.FREQ_6G,
}

# Live `isWL` value -> band, as the device UI (`isWL_map`)
_WL_BAND: dict[int, ARWiFiBand] = {
    1: ARWiFiBand.BAND_2G1,
    2: ARWiFiBand.BAND_5G1,
    3: ARWiFiBand.BAND_5G2,
    4: ARWiFiBand.BAND_6G1,
    5: ARWiFiBand.BAND_6G2,
}

# Asus band tag, e.g. `5G1` / `6G` / `2G2`; the index is 1-based and a
# bare tag (`5G`) means the first band (`5G1`)
_BAND_TAG_RE = re.compile(r"^(\d)G(\d*)$", re.IGNORECASE)

# `isWL` value reported by some dualband firmwares for 5G
_ISWL_DUALBAND = 3

# Fields read from either client source
_KEY_AMESH_BIND_MAC = "amesh_bind_mac"
_KEY_AMESH_IS_RE = "amesh_isRe"
_KEY_IS_AIBOARD = "isAiBoard"
_KEY_MLO = "mlo"
_KEY_NAME = "name"
_KEY_NICKNAME = "nickName"
_KEY_TYPE = "type"
_KEY_VENDOR = "vendor"

# Fields read from a live entry
_KEY_AMESH_PAP_MAC = "amesh_papMac"
_KEY_CUR_RX = "curRx"
_KEY_CUR_TX = "curTx"
_KEY_INTERNET_MODE = "internetMode"
_KEY_INTERNET_STATE = "internetState"
_KEY_IP = "ip"
_KEY_IP_METHOD = "ipMethod"
_KEY_IS_GN = "isGN"
_KEY_IS_ONLINE = "isOnline"
_KEY_IS_WL = "isWL"
_KEY_MLO_LINKS = "mlo_links"
_KEY_SDN_TYPE = "sdn_type"
_KEY_SSID = "ssid"
_KEY_WL_AUTH = "wlAuth"
_KEY_WL_CONNECT_TIME = "wlConnectTime"

# Fields read from a database entry
_KEY_MLO_ALL_MAC = "mlo_all_mac"
_KEY_OS_TYPE = "os_type"
_KEY_VENDOR_CLASS = "vendorclass"
_KEY_WIRELESS = "wireless"

# Fields of one live MLO link, nested under `mlo_links`
_KEY_CONN_TIME = "conn_time"
_KEY_MAC = "mac"
_KEY_RSSI = "rssi"
_KEY_RX = "rx"
_KEY_TX = "tx"

# The main link of an MLO client comes first, as in the device UI
_MLO_ORDER_DEFAULT = (
    ARWiFiBand.BAND_6G1,
    ARWiFiBand.BAND_5G1,
    ARWiFiBand.BAND_5G2,
    ARWiFiBand.BAND_2G1,
)
_MLO_ORDER_BT = (
    ARWiFiBand.BAND_5G2,
    ARWiFiBand.BAND_5G1,
    ARWiFiBand.BAND_2G1,
)
_MLO_ORDER = {
    "BQ16": (
        ARWiFiBand.BAND_6G1,
        ARWiFiBand.BAND_5G2,
        ARWiFiBand.BAND_5G1,
        ARWiFiBand.BAND_2G1,
    ),
    "BQ16_PRO": (
        ARWiFiBand.BAND_6G1,
        ARWiFiBand.BAND_5G1,
        ARWiFiBand.BAND_6G2,
        ARWiFiBand.BAND_2G1,
    ),
    "BT6": _MLO_ORDER_BT,
    "BT8": _MLO_ORDER_BT,
    "RT-BE95U": (
        ARWiFiBand.BAND_5G1,
        ARWiFiBand.BAND_6G1,
        ARWiFiBand.BAND_2G1,
    ),
}

# Per-band MLO MAC fields of a database entry: `mlo_<band tag>_mac`
_MLO_MAC_PREFIX = "mlo_"
_MLO_MAC_SUFFIX = "_mac"


def _clean(entry: dict[str, Any]) -> dict[str, Any]:
    """Strip the firmware's trailing-space keys (e.g. `conn_ts `)."""

    return {(raw_to_str(key) or key): value for key, value in entry.items()}


def _rate(value: Any) -> float | None:
    """Convert a Mbit/s link rate to bits/s, or None when absent."""

    return _read_mbps(value) if raw_to_str(value) is not None else None


def _signal(value: Any) -> int | None:
    """Read a signal strength in dBm, or None when the router has none."""

    # 0 is sent without a measurement, e.g. while the client roams
    return raw_to_int(value) or None


def _uptime_timedelta(value: str) -> timedelta:
    """Parse a `HH:MM:SS` uptime string into a timedelta."""

    part = value.split(":")
    try:
        return timedelta(
            hours=int(part[-3]), minutes=int(part[-2]), seconds=int(part[-1])
        )
    except (ValueError, IndexError):
        return timedelta()


def _since_duration(duration: timedelta) -> datetime:
    """Convert a connection duration to its start."""

    return datetime.now(UTC).replace(microsecond=0) - duration


def _since_delta(value: Any) -> datetime | None:
    """Convert a `HH:MM:SS` connection duration to a datetime."""

    text = raw_to_str(value)
    return _since_duration(_uptime_timedelta(text)) if text else None


def _wireless_duration(live: dict[str, Any]) -> timedelta | None:
    """Read the live wireless connection duration, if reported."""

    # `00:00:00` is also the value for clients without wireless data
    text = raw_to_str(live.get(_KEY_WL_CONNECT_TIME))
    return (_uptime_timedelta(text) or None) if text else None


def _band_frequency(band: ARWiFiBand) -> ARWiFiFrequency:
    """Map a specific band to its frequency."""

    return ARWiFiFrequency.from_value(band.value[:2])


def _tag_to_band(tag: str) -> ARWiFiBand | None:
    """Resolve an Asus band tag (`5G1`, `6G`, ...) to a band, or None."""

    match = _BAND_TAG_RE.match(tag)
    if match is None:
        return None
    freq, index = match.group(1), match.group(2) or "1"
    return ARWiFiBand.from_value_known(f"{freq}g{index}")


def _is_mesh_node(entry: dict[str, Any]) -> bool:
    """Whether the entry is an AiMesh node rather than a client."""

    return raw_to_bool(entry.get(_KEY_AMESH_IS_RE)) is True


def _is_aiboard(entry: dict[str, Any]) -> bool:
    """Whether the entry is the device's own AI board."""

    return raw_to_bool(entry.get(_KEY_IS_AIBOARD)) is True


def _name(*entries: dict[str, Any]) -> str | None:
    """Pick a display name: nickName, then name, across entries."""

    for key in (_KEY_NICKNAME, _KEY_NAME):
        for entry in entries:
            value = raw_to_str(entry.get(key))
            if value:
                return value
    return None


def _mlo_live_links(mlo_links: dict[str, Any]) -> list[ARClientLink]:
    """Build MLO links from the live per-link metrics."""

    links = []
    for radio, info in mlo_links.items():
        if not isinstance(info, dict):
            continue
        band = _tag_to_band(radio)
        links.append(
            ARClientLink(
                frequency=(
                    _band_frequency(band) if band else ARWiFiFrequency.UNKNOWN
                ),
                band=band,
                mac=MacAddress.from_value_safe(info.get(_KEY_MAC)),
                rssi=_signal(info.get(_KEY_RSSI)),
                rx_speed=_rate(info.get(_KEY_RX)),
                tx_speed=_rate(info.get(_KEY_TX)),
                connected_since=_since_delta(info.get(_KEY_CONN_TIME)),
            )
        )
    return links


def _mlo_db_links(db: dict[str, Any]) -> list[ARClientLink]:
    """Build MLO links from the database per-band MAC fields."""

    links = []
    for field, value in db.items():
        if field == _KEY_MLO_ALL_MAC or not (
            field.startswith(_MLO_MAC_PREFIX)
            and field.endswith(_MLO_MAC_SUFFIX)
        ):
            continue
        band = _tag_to_band(
            field[len(_MLO_MAC_PREFIX) : -len(_MLO_MAC_SUFFIX)]
        )
        mac = MacAddress.from_value_safe(value)
        if band is not None and mac is not None:
            links.append(
                ARClientLink(
                    frequency=_band_frequency(band), band=band, mac=mac
                )
            )
    return links


def _live_band(raw: Any, *, dualband: bool) -> ARWiFiBand | None:
    """Resolve the band of a live `isWL` value, or None."""

    unit = raw_to_int(raw)
    if unit == _ISWL_DUALBAND and dualband:
        unit = 2
    return _WL_BAND.get(unit) if unit is not None else None


def _db_frequency(db: dict[str, Any]) -> ARWiFiFrequency | None:
    """Resolve the frequency of a database `wireless` value, or None."""

    unit = raw_to_int(db.get(_KEY_WIRELESS))
    if unit == _ISWL_DUALBAND:
        unit = 2
    return _WL_FREQUENCY.get(unit) if unit is not None else None


def _single_link(
    live: dict[str, Any], db: dict[str, Any], *, dualband: bool
) -> list[ARClientLink]:
    """Build the single wireless link; only the live value names the band."""

    band: ARWiFiBand | None = None
    raw = live.get(_KEY_IS_WL)
    if raw:
        band = _live_band(raw, dualband=dualband)
        frequency = _band_frequency(band) if band else None
    else:
        frequency = _db_frequency(db)
    if frequency is None:
        return []
    return [
        ARClientLink(
            frequency=frequency,
            band=band,
            rssi=_signal(live.get(_KEY_RSSI)),
            rx_speed=_rate(live.get(_KEY_CUR_RX)),
            tx_speed=_rate(live.get(_KEY_CUR_TX)),
        )
    ]


def _build_links(
    live: dict[str, Any], db: dict[str, Any], *, dualband: bool
) -> tuple[bool, list[ARClientLink]]:
    """Build wireless links, modelling MLO as one link per radio."""

    mlo = (
        raw_to_bool(live.get(_KEY_MLO))
        or raw_to_bool(db.get(_KEY_MLO))
        or False
    )
    mlo_links = live.get(_KEY_MLO_LINKS)

    # Also sent without the flag, the client's own signal is 0 then
    if isinstance(mlo_links, dict) and mlo_links:
        return mlo, _mlo_live_links(mlo_links)
    if mlo and (links := _mlo_db_links(db)):
        return True, links
    return False, _single_link(live, db, dualband=dualband)


def _build_connection(
    live: dict[str, Any],
    db: dict[str, Any],
    router: MacAddress | None,
    *,
    dualband: bool,
) -> ARClientConnection:
    """Build the current connection from the live (and db) entry."""

    wired = raw_to_int(live.get(_KEY_IS_WL) or db.get(_KEY_WIRELESS)) == 0
    mlo, links = (
        (False, []) if wired else _build_links(live, db, dualband=dualband)
    )

    # The database `conn_ts` is the last access time, not the start
    duration = None if wired else _wireless_duration(live)

    sdn_raw = raw_to_str(live.get(_KEY_SDN_TYPE))
    sdn = ARNetworkType.from_value(sdn_raw) if sdn_raw else None
    # A client on the main fronthaul is not a guest
    guest = (
        bool(raw_to_str(live.get(_KEY_IS_GN)))
        and sdn is not ARNetworkType.MAINFH
    )

    # wlAuth / ipMethod arrive upper/mixed case; the enums are lowercase
    auth = raw_to_str(live.get(_KEY_WL_AUTH))
    ip_method = raw_to_str(live.get(_KEY_IP_METHOD))

    return ARClientConnection(
        type=(ARConnectionType.WIRED if wired else ARConnectionType.WIRELESS),
        ip=IpAddress.from_value_safe(live.get(_KEY_IP)),
        ip_method=ARIPMethod.from_value(
            ip_method.lower() if ip_method else None
        ),
        internet_access=raw_to_bool(live.get(_KEY_INTERNET_STATE)),
        node=MacAddress.from_value_safe(live.get(_KEY_AMESH_PAP_MAC))
        or router,
        ssid=Ssid.from_value_safe(live.get(_KEY_SSID)),
        security=ARWiFiAuth.from_value(auth.lower()) if auth else None,
        guest=guest,
        sdn=sdn,
        mlo=mlo,
        connected_since=(
            None if duration is None else _since_duration(duration)
        ),
        duration=duration,
        links=links,
    )


def _build_client(
    mac: MacAddress,
    live: dict[str, Any],
    db: dict[str, Any],
    router: MacAddress | None,
    *,
    dualband: bool,
) -> ARClient:
    """Build a single client from its live and database entries."""

    online = raw_to_bool(live.get(_KEY_IS_ONLINE)) is True

    client = ARClient(
        mac=mac,
        online=online,
        name=_name(live, db),
        vendor=raw_to_str(live.get(_KEY_VENDOR))
        or raw_to_str(db.get(_KEY_VENDOR)),
        vendor_class=raw_to_str(db.get(_KEY_VENDOR_CLASS)),
        device_type=ARDeviceType.from_value(
            live.get(_KEY_TYPE) or db.get(_KEY_TYPE)
        ),
        os_type=raw_to_int(db.get(_KEY_OS_TYPE)),
        bound_node=MacAddress.from_value_safe(
            live.get(_KEY_AMESH_BIND_MAC) or db.get(_KEY_AMESH_BIND_MAC)
        ),
        internet_mode=ARInternetMode.from_value(live.get(_KEY_INTERNET_MODE)),
    )
    if online:
        client.connection = _build_connection(
            live, db, router, dualband=dualband
        )
    return client


def _entries(
    raw: dict[str, Any], key: str
) -> dict[MacAddress, dict[str, Any]]:
    """Extract the per-MAC entries of one hook, MAC-keyed and cleaned."""

    section = raw.get(key)
    result: dict[MacAddress, dict[str, Any]] = {}
    if not isinstance(section, dict):
        return result
    for mac_raw, entry in section.items():
        if mac_raw in _SKIP_KEYS or not isinstance(entry, dict):
            continue
        mac = MacAddress.from_value_safe(mac_raw)
        if mac is not None:
            result[mac] = _clean(entry)
    return result


def _excluded(
    live: dict[MacAddress, dict[str, Any]],
    db: dict[MacAddress, dict[str, Any]],
    identity: ARDeviceIdentity | None,
) -> set[MacAddress]:
    """Collect the MACs that are not clients: the router, nodes, AI board."""

    excluded = {
        mac
        for section in (live, db)
        for mac, entry in section.items()
        if _is_mesh_node(entry) or _is_aiboard(entry)
    }
    if identity is not None:
        if identity.mac is not None:
            excluded.add(identity.mac)
        # Nodes by topology too, so a node entry missing its flag is still
        # not listed as a client
        excluded.update(identity.aimesh.macs())
    return excluded


def radio_macs(raw: Any) -> set[MacAddress]:
    """Collect the MACs the radios of the router and its nodes list."""

    nodes = raw.get(ARHook.ALLCLIENTLIST) if isinstance(raw, dict) else None
    if not isinstance(nodes, dict):
        return set()
    return {
        mac
        for node in nodes.values()
        if isinstance(node, dict)
        for radio, listed in node.items()
        if _BAND_TAG_RE.match(radio.partition("_")[0])
        and isinstance(listed, dict)
        for mac_raw in listed
        if (mac := MacAddress.from_value_safe(mac_raw)) is not None
    }


def link_macs(raw: dict[str, Any], mac: MacAddress) -> set[MacAddress]:
    """Get the MACs a client uses on the radios, its own and of MLO links."""

    live = _entries(raw, ARHook.CLIENTLIST).get(mac, {})
    db = _entries(raw, ARHook.CLIENTLIST_DATABASE).get(mac, {})
    links = _mlo_db_links(db)
    mlo_links = live.get(_KEY_MLO_LINKS)
    if isinstance(mlo_links, dict):
        links += _mlo_live_links(mlo_links)
    return {mac, *(link.mac for link in links if link.mac is not None)}


def rule_types(raw: Any) -> dict[MacAddress, ARParentalControlType]:
    """Map each parental control rule's MAC to its rule type."""

    if not isinstance(raw, dict):
        return {}

    result: dict[MacAddress, ARParentalControlType] = {}
    # A missing type reads as UNKNOWN
    for mac_raw, type_raw in split_parallel(
        hook_value(raw, ARNvramType.PARENTAL_CONTROL_MAC),
        hook_value(raw, ARNvramType.PARENTAL_CONTROL_TYPE),
    ):
        mac = MacAddress.from_value_safe(mac_raw)
        # One rule per MAC; the first one wins, as on write
        if mac is not None and mac not in result:
            result[mac] = ARParentalControlType.from_value(type_raw)
    return result


def _sort_links(clients: Iterable[ARClient], model: str | None) -> None:
    """Sort the links of every client, the main one first."""

    order = _MLO_ORDER.get(model or "", _MLO_ORDER_DEFAULT)
    rank = {band: index for index, band in enumerate(order)}
    for client in clients:
        if client.connection is not None:
            client.connection.links.sort(
                key=lambda link: (
                    len(rank)
                    if link.band is None
                    else rank.get(link.band, len(rank))
                )
            )


def build_clients(
    raw: Any, identity: ARDeviceIdentity | None
) -> dict[MacAddress, ARClient]:
    """Build all clients from the two hook payloads, merged.

    `get_clientlist` is the primary (live) source; the database adds
    identity-only clients not present there. The router itself, AiMesh
    nodes and the AI board are excluded, as in the device UI.
    """

    if not isinstance(raw, dict):
        return {}

    router = identity.mac if identity is not None else None
    # Without a second 5 GHz radio, `isWL` 3 is the first one
    dualband = identity is None or ARWiFiBand.BAND_5G2 not in identity.wifi
    live = _entries(raw, ARHook.CLIENTLIST)
    db = _entries(raw, ARHook.CLIENTLIST_DATABASE)
    excluded = _excluded(live, db, identity)

    clients: dict[MacAddress, ARClient] = {}
    for mac, entry in live.items():
        if mac not in excluded:
            clients[mac] = _build_client(
                mac, entry, db.get(mac, {}), router, dualband=dualband
            )
    for mac, entry in db.items():
        if mac not in excluded and mac not in clients:
            clients[mac] = _build_client(
                mac, {}, entry, router, dualband=dualband
            )
    _sort_links(
        clients.values(), identity.model if identity is not None else None
    )
    return clients
