"""Legacy backend for the network module."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from asusrouter.modules.common.command import ARService
from asusrouter.modules.network.common import (
    bandwidth_limit,
    mac_filter_mode,
    read_mac_list,
)
from asusrouter.modules.network.enums import (
    ARNetworkBackend,
    ARNetworkField,
    ARNetworkType,
)
from asusrouter.modules.network.handle import ARNetworkHandle, ARNetworkKey
from asusrouter.modules.nvram import (
    ARNvramIndexSource,
    ARNvramIndexType,
    async_fetch_values,
)
from asusrouter.modules.service.action import ARServiceInput
from asusrouter.modules.wifi.enums import ARWiFiAuthMode, ARWiFiBand
from asusrouter.tools.converters.raw import (
    raw_to_bool,
    raw_to_int,
    raw_to_str,
    raw_to_str_list,
)
from asusrouter.tools.identifiers import Password, Ssid
from asusrouter.tools.readers import read_table
from asusrouter.tools.types import ARCallbackType

# Keys of both the main (`wl{unit}_*`) and guest (`wl{unit}.{slot}_*`) networks
_SHARED_KEYS = (
    ARNvramIndexType.WL_AP_ISOLATE,
    ARNvramIndexType.WL_AUTH_MODE,
    ARNvramIndexType.WL_CLOSED,
    ARNvramIndexType.WL_CRYPTO,
    ARNvramIndexType.WL_MACLIST_X,
    ARNvramIndexType.WL_MACMODE,
    ARNvramIndexType.WL_SSID,
    ARNvramIndexType.WL_WPA_PSK,
)
_MAIN_KEYS = (
    *_SHARED_KEYS,
    ARNvramIndexType.WL_RADIO,
)
_GUEST_KEYS = (
    *_SHARED_KEYS,
    ARNvramIndexType.WL_BSS_ENABLED,
    ARNvramIndexType.WL_BW_DL,
    ARNvramIndexType.WL_BW_ENABLED,
    ARNvramIndexType.WL_BW_UL,
    ARNvramIndexType.WL_EXPIRE,
    ARNvramIndexType.WL_EXPIRE_TMP,
    ARNvramIndexType.WL_LANACCESS,
)
# Guest slots of a band come from `wl{unit}_vifnames` (`wl0.1 wl0.2 ...`);
# the web UI shows only the first 3
_GUEST_LIMIT = 3

# Optional network fields, set only when reported (guest-only on legacy)
_OPTIONAL: tuple[
    tuple[ARNvramIndexType, ARNetworkField, Callable[[Any], Any]], ...
] = (
    (ARNvramIndexType.WL_EXPIRE, ARNetworkField.EXPIRE, raw_to_int),
    (
        ARNvramIndexType.WL_EXPIRE_TMP,
        ARNetworkField.EXPIRE_REMAINING,
        raw_to_int,
    ),
    (ARNvramIndexType.WL_LANACCESS, ARNetworkField.LAN_ACCESS, raw_to_bool),
    (
        ARNvramIndexType.WL_WPA_PSK,
        ARNetworkField.PASSWORD,
        Password.from_value_safe,
    ),
)


def _index(unit: int, slot: int | None) -> int | str:
    """Build the nvram index of a main (`unit`) or guest (`unit.slot`) band."""

    return unit if slot is None else f"{unit}.{slot}"


def _band_items(unit: int, slot: int | None) -> list[ARNvramIndexSource]:
    """List every nvram item of one main or guest band."""

    keys = _MAIN_KEYS if slot is None else _GUEST_KEYS
    return [ARNvramIndexSource(kind, _index(unit, slot)) for kind in keys]


def _vifnames(unit: int) -> ARNvramIndexSource:
    """Build the nvram item listing the guest interfaces of a band."""

    return ARNvramIndexSource(ARNvramIndexType.WL_VIFNAMES, unit)


def _guest_slots(data: dict[Any, Any], unit: int) -> list[int]:
    """List the guest slots of a band as the web UI shows them."""

    prefix = f"wl{unit}."
    slots: list[int] = []
    for name in raw_to_str_list(data.get(_vifnames(unit))):
        slot = name.removeprefix(prefix)
        if slot != name and slot.isdigit():
            slots.append(int(slot))
    return slots[:_GUEST_LIMIT]


async def async_fetch(
    fetch_data_callback: ARCallbackType | None, wifi: dict[ARWiFiBand, int]
) -> dict[Any, Any]:
    """Fetch the per-band main and guest nvram for all bands."""

    if not wifi:
        return {}

    vifnames = await async_fetch_values(
        fetch_data_callback, [_vifnames(unit) for unit in wifi.values()]
    )

    items: list[ARNvramIndexSource] = []
    for unit in wifi.values():
        items.extend(_band_items(unit, None))
        for slot in _guest_slots(vifnames, unit):
            items.extend(_band_items(unit, slot))

    values = await async_fetch_values(fetch_data_callback, items)
    return {**vifnames, **values}


def _new_network(
    data: dict[Any, Any],
    index: int | str,
    ssid: Ssid,
) -> dict[ARNetworkField, Any]:
    """Build the network-level fields for a new SSID group."""

    def _get(kind: ARNvramIndexType) -> Any:
        return data.get(ARNvramIndexSource(kind, index))

    fields: dict[ARNetworkField, Any] = {
        ARNetworkField.SSID: ssid,
        # Aggregated from every band in the group by `_group`; a multi-band
        # network is on if any of its bands is on
        ARNetworkField.ENABLED: False,
        ARNetworkField.HIDDEN: (
            raw_to_bool(_get(ARNvramIndexType.WL_CLOSED)) or False
        ),
        ARNetworkField.AP_ISOLATE: (
            raw_to_bool(_get(ARNvramIndexType.WL_AP_ISOLATE)) or False
        ),
        ARNetworkField.BANDS: [],
        ARNetworkField.SECURITY: {},
        **read_table(
            data, _OPTIONAL, key=lambda kind: ARNvramIndexSource(kind, index)
        ),
    }

    fields.update(
        bandwidth_limit(
            _get(ARNvramIndexType.WL_BW_ENABLED),
            _get(ARNvramIndexType.WL_BW_DL),
            _get(ARNvramIndexType.WL_BW_UL),
        )
    )

    mode = mac_filter_mode(_get(ARNvramIndexType.WL_MACMODE))
    if mode is not None:
        fields[ARNetworkField.MAC_FILTER_MODE] = mode
    macs = read_mac_list(_get(ARNvramIndexType.WL_MACLIST_X))
    if macs:
        fields[ARNetworkField.MAC_FILTER_LIST] = macs

    return fields


def _group(
    data: dict[Any, Any],
    band_specs: list[tuple[ARWiFiBand, int, int | None]],
    enable_key: ARNvramIndexType,
) -> dict[ARNetworkKey, dict[ARNetworkField, Any]]:
    """Group per-band configs by SSID into networks by their key."""

    groups: dict[str, dict[ARNetworkField, Any]] = {}
    order: list[str] = []
    units: dict[str, list[tuple[int, int | None]]] = {}

    for band, unit, slot in band_specs:
        index = _index(unit, slot)

        def _get(kind: ARNvramIndexType, index: int | str = index) -> Any:
            return data.get(ARNvramIndexSource(kind, index))

        raw_ssid = _get(ARNvramIndexType.WL_SSID)
        ssid = Ssid.from_value_safe(raw_ssid)
        if ssid is None:
            continue

        key = str(raw_ssid)
        network = groups.get(key)
        if network is None:
            # Network-level fields come from the first band of the group;
            # bands sharing an SSID share these settings
            network = _new_network(data, index, ssid)
            groups[key] = network
            order.append(key)
            units[key] = []

        units[key].append((unit, slot))

        # Enable is per-band (main uses the radio state); the network is on
        # when any of its bands is on, so a single disabled band never hides it
        if raw_to_bool(_get(enable_key)):
            network[ARNetworkField.ENABLED] = True

        network[ARNetworkField.BANDS].append(band)
        band_security: dict[ARNetworkField, Any] = {
            ARNetworkField.AUTH: ARWiFiAuthMode.from_value(
                _get(ARNvramIndexType.WL_AUTH_MODE)
            ),
        }
        if cipher := raw_to_str(_get(ARNvramIndexType.WL_CRYPTO)):
            band_security[ARNetworkField.CIPHER] = cipher
        network[ARNetworkField.SECURITY][band] = band_security

    networks: dict[ARNetworkKey, dict[ARNetworkField, Any]] = {}
    for key in order:
        handle = ARNetworkHandle(
            backend=ARNetworkBackend.LEGACY, units=tuple(units[key])
        )
        groups[key][ARNetworkField.HANDLE] = handle
        networks[handle.key] = groups[key]

    return networks


def translate(
    data: dict[Any, Any], wifi: dict[ARWiFiBand, int]
) -> dict[ARNetworkType, dict[ARNetworkKey, dict[ARNetworkField, Any]]]:
    """Translate raw per-band nvram into networks grouped by type."""

    result: dict[
        ARNetworkType, dict[ARNetworkKey, dict[ARNetworkField, Any]]
    ] = {}

    main = _group(
        data,
        [(band, unit, None) for band, unit in wifi.items()],
        ARNvramIndexType.WL_RADIO,
    )
    if main:
        result[ARNetworkType.MAINFH] = main

    # Slot-major, so each slot groups across bands in wifi order
    slots = {unit: _guest_slots(data, unit) for unit in wifi.values()}
    guests = _group(
        data,
        [
            (band, unit, slot)
            for slot in sorted({s for found in slots.values() for s in found})
            for band, unit in wifi.items()
            if slot in slots[unit]
        ],
        ARNvramIndexType.WL_BSS_ENABLED,
    )
    if guests:
        result[ARNetworkType.GUEST] = guests

    return result


def build_toggle_payload(
    handle: ARNetworkHandle, state: bool
) -> tuple[list[ARServiceInput], dict[str, Any]]:
    """Build the `(services, arguments)` to enable/disable a network."""

    arguments: dict[str, Any] = {}
    services: list[ARServiceInput] = [ARService.WIRELESS_RESTART]
    for unit, slot in handle.units:
        if slot is None:
            arguments[ARNvramIndexType.WL_RADIO.key(unit)] = int(state)
            continue
        index = _index(unit, slot)
        arguments[ARNvramIndexType.WL_BSS_ENABLED.key(index)] = int(state)
        if state:
            arguments[ARNvramIndexType.WL_EXPIRE.key(index)] = 0

    # Guest networks also need the firewall rules refreshed; enabling one
    # also rebuilds its bandwidth limiter, which only `restart_qos` sets up
    if any(slot is not None for _, slot in handle.units):
        services.append(ARService.FIREWALL_RESTART)
        if state:
            services.append(ARService.QOS_RESTART)
    return services, arguments


def build_hidden_payload(
    handle: ARNetworkHandle, hidden: bool
) -> tuple[list[ARServiceInput], dict[str, Any]]:
    """Build the `(services, arguments)` to hide/show a network's SSID."""

    arguments: dict[str, Any] = {
        ARNvramIndexType.WL_CLOSED.key(_index(unit, slot)): int(hidden)
        for unit, slot in handle.units
    }
    services: list[ARServiceInput] = [ARService.WIRELESS_RESTART]
    # The guest network page restarts QoS and the firewall as well
    if any(slot is not None for _, slot in handle.units):
        services += [ARService.QOS_RESTART, ARService.FIREWALL_RESTART]
    return services, arguments


def hidden_items(handle: ARNetworkHandle) -> list[ARNvramIndexSource]:
    """List the nvram items a hide/show of the network changes."""

    return [
        ARNvramIndexSource(ARNvramIndexType.WL_CLOSED, _index(unit, slot))
        for unit, slot in handle.units
    ]


def toggled_items(handle: ARNetworkHandle) -> list[ARNvramIndexSource]:
    """List the nvram items a toggle of the network can change."""

    return [
        item for unit, slot in handle.units for item in _band_items(unit, slot)
    ]
