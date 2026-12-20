"""SDN backend for the network module."""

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
    ARNetworkSchedule,
    ARNetworkType,
)
from asusrouter.modules.network.handle import ARNetworkHandle, ARNetworkKey
from asusrouter.modules.nvram import (
    ARNvramIndexSource,
    ARNvramIndexType,
    ARNvramType,
    async_fetch_values,
    async_get_value,
    nvram_arguments,
)
from asusrouter.modules.service.action import ARServiceInput, service_with_arg
from asusrouter.modules.wifi.enums import ARWiFiAuthMode, ARWiFiBand
from asusrouter.tools.converters.raw import raw_to_bool, raw_to_int, raw_to_str
from asusrouter.tools.identifiers import Password, Ssid
from asusrouter.tools.readers import read_table
from asusrouter.tools.readers.nvram_list import get_field, split_table
from asusrouter.tools.types import ARCallbackType

# `sdn_rl` column indices (see `set_sdn_profile` in the firmware)
_COL_IDX = 0
_COL_NAME = 1
_COL_ENABLE = 2
_COL_APG_IDX = 5

# SDN profile types that store their AP group under the `apm` prefix
_MAIN_TYPES = frozenset({ARNetworkType.MAINBH, ARNetworkType.MAINFH})

# Minimum `>`-columns in a security / dut_list row to be usable
_SECURITY_COLS = 4
_DUT_COLS = 2

# `bw_limit` row columns (`<enabled>up>down`)
_BW_ENABLED_COL = 0
_BW_UPLOAD_COL = 1
_BW_DOWNLOAD_COL = 2

# Per-profile AP-group keys we read and parse
_AP_KEYS = (
    ARNvramIndexType.AP_ENABLE,
    ARNvramIndexType.AP_SSID,
    ARNvramIndexType.AP_HIDE_SSID,
    ARNvramIndexType.AP_SECURITY,
    ARNvramIndexType.AP_AP_ISOLATE,
    ARNvramIndexType.AP_MACMODE,
    ARNvramIndexType.AP_MLO,
    ARNvramIndexType.AP_MACLIST,
    ARNvramIndexType.AP_DUT_LIST,
    ARNvramIndexType.AP_11BE,
    ARNvramIndexType.AP_TIMESCHED,
    ARNvramIndexType.AP_SCHED,
    ARNvramIndexType.AP_EXPIRETIME,
    ARNvramIndexType.AP_BW_LIMIT,
)

# Optional network fields, set only when reported
_OPTIONAL: tuple[
    tuple[ARNvramIndexType, ARNetworkField, Callable[[Any], Any]], ...
] = (
    (ARNvramIndexType.AP_MLO, ARNetworkField.MLO, raw_to_int),
    (ARNvramIndexType.AP_SSID, ARNetworkField.SSID, Ssid.from_value_safe),
)


def _ap_index(prefix: str | None, idx: int | None) -> str:
    """Build the AP-group template index (`g1` for `apg1`)."""

    return f"{(prefix or '').removeprefix('ap')}{idx}"


# WiFi band bitmask -> band (`wifi_band_options_cb`): a band matches any of
# its bits (single vs dual-band variants)
_BAND_BITS: dict[ARWiFiBand, int] = {
    ARWiFiBand.BAND_2G1: 1,
    ARWiFiBand.BAND_5G1: 2 | 4,
    ARWiFiBand.BAND_5G2: 8,
    ARWiFiBand.BAND_6G1: 16 | 32,
    ARWiFiBand.BAND_6G2: 64,
}


def _parse_sdn_rl(
    raw: Any,
) -> list[tuple[ARNetworkType, ARNetworkHandle, bool]]:
    """Parse `sdn_rl` into `(type, handle, enabled)` per profile."""

    profiles: list[tuple[ARNetworkType, ARNetworkHandle, bool]] = []
    for cols in split_table(raw):
        if len(cols) <= _COL_APG_IDX or cols[_COL_IDX] == "0":
            continue
        apg_idx = raw_to_int(cols[_COL_APG_IDX])
        sdn_idx = raw_to_int(cols[_COL_IDX])
        if apg_idx is None or sdn_idx is None:
            continue
        net_type = ARNetworkType.from_value(cols[_COL_NAME])
        handle = ARNetworkHandle(
            backend=ARNetworkBackend.SDN,
            sdn_idx=sdn_idx,
            ap_prefix="apm" if net_type in _MAIN_TYPES else "apg",
            ap_idx=apg_idx,
        )
        enabled = raw_to_bool(cols[_COL_ENABLE]) or False
        profiles.append((net_type, handle, enabled))
    return profiles


def _parse_security(
    raw: Any, bands: list[ARWiFiBand]
) -> tuple[Password | None, dict[ARWiFiBand, dict[ARNetworkField, Any]]]:
    """Decode `security` into the network password and per-band auth/cipher.

    The password is shared by the whole network (each band group repeats it);
    only auth and cipher vary per band (6G forces SAE).
    """

    entries = [
        (raw_to_int(cols[0]) or 0, cols[1], cols[2], cols[3])
        for cols in split_table(raw)
        if len(cols) >= _SECURITY_COLS
    ]

    password: Password | None = None
    for *_, raw_password in entries:
        password = Password.from_value_safe(raw_password)
        if password is not None:
            break

    per_band: dict[ARWiFiBand, dict[ARNetworkField, Any]] = {}
    for band in bands:
        band_bits = _BAND_BITS.get(band, 0)
        for bitmask, auth, cipher, _ in entries:
            if bitmask & band_bits:
                per_band[band] = {
                    ARNetworkField.AUTH: ARWiFiAuthMode.from_value(auth),
                    ARNetworkField.CIPHER: cipher,
                }
                break

    return password, per_band


def _dut_bands(raw: Any, bands: list[ARWiFiBand]) -> list[ARWiFiBand]:
    """Decode `dut_list` into the device bands the profile is bound to."""

    union = 0
    for cols in split_table(raw):
        if len(cols) >= _DUT_COLS:
            union |= raw_to_int(cols[1]) or 0

    return [band for band in bands if _BAND_BITS.get(band, 0) & union]


def _bandwidth(raw: Any) -> dict[ARNetworkField, Any]:
    """Decode `bw_limit` (`<enabled>up>down`, Kib/s) into rate fields."""

    rows = split_table(raw)
    if not rows:
        return {}

    row = rows[0]
    return bandwidth_limit(
        get_field(row, _BW_ENABLED_COL),
        get_field(row, _BW_DOWNLOAD_COL),
        get_field(row, _BW_UPLOAD_COL),
    )


def _schedule(
    timesched: Any, sched: Any, expiretime: Any
) -> dict[ARNetworkField, Any]:
    """Build the scheduling fields, empty when scheduling is off."""

    mode = ARNetworkSchedule.from_value(timesched)
    if mode in (ARNetworkSchedule.UNKNOWN, ARNetworkSchedule.DISABLED):
        return {}

    fields: dict[ARNetworkField, Any] = {ARNetworkField.SCHEDULE_MODE: mode}
    if weekly := raw_to_str(sched):
        fields[ARNetworkField.SCHEDULE] = weekly
    if expiry := raw_to_str(expiretime):
        fields[ARNetworkField.EXPIRY] = expiry
    return fields


def _ap_items(handle: ARNetworkHandle) -> list[ARNvramIndexSource]:
    """List every nvram item of the profile's AP group."""

    index = _ap_index(handle.ap_prefix, handle.ap_idx)
    return [ARNvramIndexSource(kind, index) for kind in _AP_KEYS]


async def async_fetch(
    fetch_data_callback: ARCallbackType | None,
) -> dict[Any, Any]:
    """Fetch `sdn_rl`, then the AP groups it references."""

    sdn_rl = await async_get_value(fetch_data_callback, ARNvramType.SDN_RL)
    if sdn_rl is None:
        return {}

    items = [
        item
        for _, handle, _ in _parse_sdn_rl(sdn_rl)
        for item in _ap_items(handle)
    ]
    ap_data = (
        await async_fetch_values(fetch_data_callback, items) if items else {}
    )
    return {ARNvramType.SDN_RL: sdn_rl, **ap_data}


def _build_network(
    data: dict[Any, Any],
    handle: ARNetworkHandle,
    bands: list[ARWiFiBand],
    sdn_enabled: bool,
) -> dict[ARNetworkField, Any]:
    """Build the network profile dict for one AP group."""

    index = _ap_index(handle.ap_prefix, handle.ap_idx)

    def _get(kind: ARNvramIndexType) -> Any:
        return data.get(ARNvramIndexSource(kind, index))

    # A network is on only when both the SDN profile and its AP group are on
    enabled = sdn_enabled and (
        raw_to_bool(_get(ARNvramIndexType.AP_ENABLE)) or False
    )

    fields: dict[ARNetworkField, Any] = {
        ARNetworkField.ENABLED: enabled,
        ARNetworkField.HANDLE: handle,
        ARNetworkField.HIDDEN: (
            raw_to_bool(_get(ARNvramIndexType.AP_HIDE_SSID)) or False
        ),
        ARNetworkField.WIFI7: (
            raw_to_bool(_get(ARNvramIndexType.AP_11BE)) or False
        ),
        ARNetworkField.AP_ISOLATE: (
            raw_to_bool(_get(ARNvramIndexType.AP_AP_ISOLATE)) or False
        ),
        **read_table(
            data, _OPTIONAL, key=lambda kind: ARNvramIndexSource(kind, index)
        ),
    }

    fields.update(
        _schedule(
            _get(ARNvramIndexType.AP_TIMESCHED),
            _get(ARNvramIndexType.AP_SCHED),
            _get(ARNvramIndexType.AP_EXPIRETIME),
        )
    )
    fields.update(_bandwidth(_get(ARNvramIndexType.AP_BW_LIMIT)))

    mode = mac_filter_mode(_get(ARNvramIndexType.AP_MACMODE))
    if mode is not None:
        fields[ARNetworkField.MAC_FILTER_MODE] = mode
    mac_list = read_mac_list(_get(ARNvramIndexType.AP_MACLIST))
    if mac_list:
        fields[ARNetworkField.MAC_FILTER_LIST] = mac_list

    dut_bands = _dut_bands(_get(ARNvramIndexType.AP_DUT_LIST), bands)
    if dut_bands:
        fields[ARNetworkField.BANDS] = dut_bands

    # Security only for the bands the network is actually bound to
    password, security = _parse_security(
        _get(ARNvramIndexType.AP_SECURITY), dut_bands
    )
    if password is not None:
        fields[ARNetworkField.PASSWORD] = password
    if security:
        fields[ARNetworkField.SECURITY] = security

    return fields


def translate(
    data: dict[Any, Any], bands: list[ARWiFiBand]
) -> dict[ARNetworkType, dict[ARNetworkKey, dict[ARNetworkField, Any]]]:
    """Translate raw SDN data into networks grouped by type."""

    result: dict[
        ARNetworkType, dict[ARNetworkKey, dict[ARNetworkField, Any]]
    ] = {}
    for net_type, handle, sdn_enabled in _parse_sdn_rl(
        data.get(ARNvramType.SDN_RL)
    ):
        network = _build_network(data, handle, bands, sdn_enabled)
        result.setdefault(net_type, {})[handle.key] = network

    return result


def build_toggle_payload(
    raw_sdn_rl: Any, handle: ARNetworkHandle, state: bool
) -> tuple[list[ARServiceInput], dict[str, Any]] | None:
    """Build the `(services, arguments)` to enable/disable an SDN profile.

    None when the profile is no longer in `sdn_rl` (deleted since the read).
    """

    rows = split_table(raw_sdn_rl)
    for cols in rows:
        if len(cols) > _COL_ENABLE and raw_to_int(cols[_COL_IDX]) == (
            handle.sdn_idx
        ):
            cols[_COL_ENABLE] = "1" if state else "0"
            break
    else:
        return None

    services: list[ARServiceInput] = [
        ARService.WIRELESS_RESTART,
        service_with_arg(ARService.SDN_RESTART, handle.sdn_idx),
    ]
    arguments = nvram_arguments(
        {
            ARNvramType.SDN_RL: "".join("<" + ">".join(c) for c in rows),
            ARNvramIndexType.AP_ENABLE.key(
                _ap_index(handle.ap_prefix, handle.ap_idx)
            ): state,
        }
    )
    return services, arguments


def build_hidden_payload(
    handle: ARNetworkHandle, hidden: bool
) -> tuple[list[ARServiceInput], dict[str, Any]]:
    """Build the `(services, arguments)` to hide/show an SDN profile's SSID."""

    services: list[ARServiceInput] = [
        ARService.WIRELESS_RESTART,
        service_with_arg(ARService.SDN_RESTART, handle.sdn_idx),
    ]
    arguments = nvram_arguments(
        {
            ARNvramIndexType.AP_HIDE_SSID.key(
                _ap_index(handle.ap_prefix, handle.ap_idx)
            ): hidden
        }
    )
    return services, arguments


def hidden_items(handle: ARNetworkHandle) -> list[ARNvramIndexSource]:
    """List the nvram items a hide/show of the profile changes."""

    return [
        ARNvramIndexSource(
            ARNvramIndexType.AP_HIDE_SSID,
            _ap_index(handle.ap_prefix, handle.ap_idx),
        )
    ]


def toggled_items(handle: ARNetworkHandle) -> list[Any]:
    """List the nvram items a toggle of the profile can change."""

    return [ARNvramType.SDN_RL, *_ap_items(handle)]
