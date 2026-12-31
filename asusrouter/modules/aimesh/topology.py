"""AiMesh Topology module for AsusRouter."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from asusrouter.modules.aimesh.capability import (
    is_fully_decoded,
    translate_features,
)
from asusrouter.modules.aimesh.enums import (
    ARAiMeshConnectionPriority,
    ARAiMeshFeature,
    ARAiMeshMedium,
    ARAiMeshRole,
)
from asusrouter.modules.common.region import ARRegion, translate_region
from asusrouter.modules.firmware import ARFirmware, is_newer
from asusrouter.modules.ports.enums import ARPortSpeed
from asusrouter.modules.ports.legacy import read_ethernet_port_speed
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.converters.raw import raw_to_bool, raw_to_int
from asusrouter.tools.identifiers import IpAddress, MacAddress, Ssid
from asusrouter.tools.readers import read_table

# === Raw device keys ===

# Fields of a `get_cfg_clientlist` node entry
_KEY_ALIAS = "alias"
_KEY_APDWB = "apdwb"
_KEY_BAND_INFO = "band_info"
_KEY_BAND_NUM = "band_num"
_KEY_CAPABILITY = "capability"
_KEY_CONFIG = "config"
_KEY_DWB_BAND = "dwb_band"
_KEY_FWVER = "fwver"
_KEY_ICON_MODEL_NAME = "icon_model_name"
_KEY_IP = "ip"
_KEY_LEVEL = "level"
_KEY_MAC = "mac"
_KEY_MLO_STATUS = "mlo_status"
_KEY_MOCA_STATUS = "moca_status"
_KEY_MODEL_NAME = "model_name"
_KEY_NEWFWVER = "newfwver"
_KEY_ONLINE = "online"
_KEY_PAPMLO = "papmlo"
_KEY_PLC_STATUS = "plc_status"
_KEY_PRODUCT_ID = "product_id"
_KEY_RE_PATH = "re_path"
_KEY_TCODE = "tcode"
_KEY_UI_MODEL_NAME = "ui_model_name"
_KEY_WIRED_MAC = "wired_mac"
_KEY_WIRED_PORT = "wired_port"

# Templated node fields, formatted with a band suffix or a wl unit
_KEY_AP = "ap{}"
_KEY_AP_FH = "ap{}_fh"
_KEY_AP_IOT_FH = "ap{}_iot_fh"
_KEY_AP_SSID = "ap{}_ssid"
_KEY_AP_SSID_FH = "ap{}_ssid_fh"
_KEY_PAP = "pap{}"
_KEY_PAP_SSID = "pap{}_ssid"
_KEY_RSSI = "rssi{}"
_KEY_STA = "sta{}"
_KEY_WL_RADIO = "wl{}_radio"

# Sections of a node `config`, and the fields read out of them
_KEY_AMAS_ETHERNET = "amas_ethernet"
_KEY_BACKHAUL_CTRL = "backhalctrl"  # FW spelling
_KEY_CTRL_LED = "ctrl_led"
_KEY_LACP_ENABLED = "lacp_enabled"
_KEY_LED_VAL = "led_val"
_KEY_LINK_AGGREGATION = "link_aggregation"
_KEY_PREFER_AP = "prefer_ap"
_KEY_TARGET_BSSID = "amas_wlc_target_bssid"
_KEY_WIRELESS = "wireless"

# Sections of a node `capability`, by index
_CAP_VIF = "26"
_CAP_LAN_PORT = "27"
_CAP_WAN_PORT = "28"

# Fields nested inside the sections above
_KEY_INDEX = "index"
_KEY_LABEL_NAME = "label_name"
_KEY_LAN_PORT = "lan_port"
_KEY_LINK_RATE = "link_rate"
_KEY_MAX_RATE = "max_rate"
_KEY_MSTA = "msta"
_KEY_TYPE = "type"
_KEY_UNIT = "unit"
_KEY_VIF = "vif"
_KEY_WAN_PORT = "wan_port"
_KEY_WIFI_BAND = "wifi_band"

# Fields of the `get_onboardingstatus` reply
_KEY_CFG_OBMODEL = "cfg_obmodel"
_KEY_CFG_UI_OBMODEL = "cfg_ui_obmodel"

# === Radio ===

# AP field suffix -> wifi band
_AP_BANDS: dict[str, ARWiFiBand] = {
    "2g": ARWiFiBand.BAND_2G1,
    "5g": ARWiFiBand.BAND_5G1,
    "5g1": ARWiFiBand.BAND_5G2,
    "6g": ARWiFiBand.BAND_6G1,
    "6g1": ARWiFiBand.BAND_6G2,
}

# wifi band -> sta field suffix (one station per frequency)
_BAND_STA: dict[ARWiFiBand, str] = {
    ARWiFiBand.BAND_2G1: "2g",
    ARWiFiBand.BAND_2G2: "2g",
    ARWiFiBand.BAND_5G1: "5g",
    ARWiFiBand.BAND_5G2: "5g",
    ARWiFiBand.BAND_6G1: "6g",
    ARWiFiBand.BAND_6G2: "6g",
}

# wifi band -> feature of a node which can switch its radio
_BAND_FEATURE: dict[ARWiFiBand, ARAiMeshFeature] = {
    ARWiFiBand.BAND_2G1: ARAiMeshFeature.WIFI_RADIO_0,
    ARWiFiBand.BAND_5G1: ARAiMeshFeature.WIFI_RADIO_1,
    ARWiFiBand.BAND_5G2: ARAiMeshFeature.WIFI_RADIO_2,
    ARWiFiBand.BAND_6G1: ARAiMeshFeature.WIFI_RADIO_3,
    ARWiFiBand.BAND_6G2: ARAiMeshFeature.WIFI_RADIO_4,
}

# band_info index -> ap field suffix
_BAND_INFO_SUFFIX: dict[str, str] = {
    "0": "2g",
    "1": "5g",
    "2": "5g",
    "3": "5g1",
    "4": "6g",
    "5": "6g",
    "6": "6g1",
}


@dataclass
class ARAiMeshRadio:
    """A fronthaul radio of an AiMesh node."""

    band: ARWiFiBand
    mac_ap: MacAddress | None = None
    mac_fh: MacAddress | None = None
    mac_iot: MacAddress | None = None
    mac_sta: MacAddress | None = None
    ssid: Ssid | None = None
    ssid_fh: Ssid | None = None
    unit: int | None = None
    state: bool | None = None
    dwb: bool = False


def _translate_band_units(raw: dict[str, Any]) -> dict[str, int]:
    """Map AP field suffix -> wl unit from `band_info`."""

    band_info = raw.get(_KEY_BAND_INFO)
    if not isinstance(band_info, dict):
        return {}

    units: dict[str, int] = {}
    for index, info in band_info.items():
        suffix = _BAND_INFO_SUFFIX.get(str(index))
        unit = (
            raw_to_int(info.get(_KEY_UNIT)) if isinstance(info, dict) else None
        )
        if suffix is not None and unit is not None:
            units[suffix] = unit
    return units


def _translate_radios(
    raw: dict[str, Any], units: dict[str, int], config: dict[str, Any]
) -> dict[ARWiFiBand, ARAiMeshRadio]:
    """Build the per-band fronthaul radios of a node."""

    wireless = config.get(_KEY_WIRELESS)
    wireless = wireless if isinstance(wireless, dict) else {}
    dwb_mac = MacAddress.from_value_safe(raw.get(_KEY_APDWB))

    radios: dict[ARWiFiBand, ARAiMeshRadio] = {}
    for suffix, band in _AP_BANDS.items():
        mac_ap = MacAddress.from_value_safe(raw.get(_KEY_AP.format(suffix)))
        mac_fh = MacAddress.from_value_safe(raw.get(_KEY_AP_FH.format(suffix)))
        mac_iot = MacAddress.from_value_safe(
            raw.get(_KEY_AP_IOT_FH.format(suffix))
        )
        unit = units.get(suffix)
        # A radio is present if `band_info` lists it (even with radios off
        # and empty MACs) or any MAC is populated
        if unit is None and mac_ap is None and mac_fh is None:
            continue
        state = None
        if unit is not None and _KEY_WL_RADIO.format(unit) in wireless:
            state = raw_to_bool(wireless[_KEY_WL_RADIO.format(unit)])
        radios[band] = ARAiMeshRadio(
            band=band,
            mac_ap=mac_ap,
            mac_fh=mac_fh,
            mac_iot=mac_iot,
            mac_sta=MacAddress.from_value_safe(
                raw.get(_KEY_STA.format(_BAND_STA[band]))
            ),
            ssid=Ssid.from_value_safe(raw.get(_KEY_AP_SSID.format(suffix))),
            ssid_fh=Ssid.from_value_safe(
                raw.get(_KEY_AP_SSID_FH.format(suffix))
            ),
            unit=unit,
            state=state,
            dwb=dwb_mac is not None and dwb_mac == mac_ap,
        )

    return radios


# === Virtual interface (VIF) ===


@dataclass
class ARAiMeshVif:
    """A virtual interface (VIF) slot on an AiMesh radio."""

    index: int
    # TODO: decode the type bitmask into purposes; only `free` (type == 1)
    # is currently confirmed
    type: int
    free: bool = False


def _parse_vif_prefix(prefix: str) -> tuple[int | None, int | None]:
    """Parse a vif prefix `wl{unit}.{index}` into (unit, index)."""

    unit_str, _, index_str = prefix.removeprefix("wl").partition(".")
    return raw_to_int(unit_str), raw_to_int(index_str)


def _translate_vifs(
    raw: dict[str, Any], units: dict[str, int]
) -> dict[ARWiFiBand, dict[int, ARAiMeshVif]]:
    """Build the per-band virtual interfaces by index from capability 26."""

    capability = raw.get(_KEY_CAPABILITY)
    cap = capability.get(_CAP_VIF) if isinstance(capability, dict) else None
    wifi_band = cap.get(_KEY_WIFI_BAND) if isinstance(cap, dict) else None
    if not isinstance(wifi_band, dict):
        return {}

    unit_to_band = {unit: _AP_BANDS[suffix] for suffix, unit in units.items()}

    result: dict[ARWiFiBand, dict[int, ARAiMeshVif]] = {}
    for band_entry in wifi_band.values():
        vifs = (
            band_entry.get(_KEY_VIF) if isinstance(band_entry, dict) else None
        )
        if not isinstance(vifs, dict):
            continue
        for prefix, vif in vifs.items():
            if not isinstance(vif, dict):
                continue
            unit, index = _parse_vif_prefix(prefix)
            kind = raw_to_int(vif.get(_KEY_TYPE))
            if index is None or kind is None:
                continue
            band = (
                unit_to_band.get(unit, ARWiFiBand.UNKNOWN)
                if unit is not None
                else ARWiFiBand.UNKNOWN
            )
            # Units without a band share UNKNOWN, the first index wins there
            result.setdefault(band, {}).setdefault(
                index, ARAiMeshVif(index=index, type=kind, free=kind == 1)
            )

    return result


# === Port ===


@dataclass
class ARAiMeshPort:
    """A wired port of an AiMesh node."""

    max_rate: ARPortSpeed
    label: str | None = None
    is_wan: bool = False
    index: int | None = None


def _translate_ports(raw: dict[str, Any]) -> list[ARAiMeshPort]:
    """Build the wired ports of a node from capability 27/28."""

    capability = raw.get(_KEY_CAPABILITY)
    if not isinstance(capability, dict):
        return []

    ports: list[ARAiMeshPort] = []
    for cap_key, sub_key, is_wan in (
        (_CAP_LAN_PORT, _KEY_LAN_PORT, False),
        (_CAP_WAN_PORT, _KEY_WAN_PORT, True),
    ):
        section = capability.get(cap_key)
        group = section.get(sub_key) if isinstance(section, dict) else None
        if not isinstance(group, dict):
            continue
        for info in group.values():
            if not isinstance(info, dict):
                continue
            ports.append(
                ARAiMeshPort(
                    label=info.get(_KEY_LABEL_NAME) or None,
                    is_wan=is_wan,
                    max_rate=ARPortSpeed.from_value(info.get(_KEY_MAX_RATE)),
                    index=raw_to_int(info.get(_KEY_INDEX)),
                )
            )
    return ports


# === Capability passthrough ===

# Capability keys already decoded into typed fields, stripped from the
# raw `capability` passthrough so data is not duplicated
_CONSUMED_CAPABILITY: frozenset[str] = frozenset(
    {_CAP_VIF, _CAP_LAN_PORT, _CAP_WAN_PORT}
)


def _remaining_capability(raw: dict[str, Any]) -> dict[str, Any] | None:
    """Return the raw capability without the keys we already decoded."""

    capability = raw.get(_KEY_CAPABILITY)
    if not isinstance(capability, dict):
        return None
    remaining = {
        key: value
        for key, value in capability.items()
        if key not in _CONSUMED_CAPABILITY and not is_fully_decoded(key, value)
    }
    return remaining or None


# === Config passthrough ===

# Decoded config sections, dropped from the raw config
_CONSUMED_CONFIG: frozenset[str] = frozenset({_KEY_PREFER_AP})


def _remaining_config(config: dict[str, Any]) -> dict[str, Any] | None:
    """Return the raw config without the sections we already decoded."""

    remaining = {
        key: value
        for key, value in config.items()
        if key not in _CONSUMED_CONFIG
    }
    return remaining or None


# === Backhaul ===

# pap field suffix -> (band, ap fields to match a parent on, sta field)
_BACKHAUL_BANDS: dict[str, tuple[ARWiFiBand, tuple[str, ...], str]] = {
    "2g": (ARWiFiBand.BAND_2G1, ("ap2g",), "sta2g"),
    "5g": (ARWiFiBand.BAND_5G1, ("ap5g", "ap5g1"), "sta5g"),
    "6g": (ARWiFiBand.BAND_6G1, ("ap6g", "ap6g1"), "sta6g"),
}

# Wired re_path -> backhaul port sequence index
_ETH_RE_PATH_PORT: dict[int, int] = {1: 1, 16: 2, 32: 3, 64: 4}
_WIRED_RE_PATHS = frozenset(_ETH_RE_PATH_PORT)

# re_path -> wireless backhaul band suffix
_WIRELESS_RE_PATHS: dict[int, str] = {
    2: "2g",
    4: "5g",
    6: "5g",
    8: "5g",
    10: "5g",
    128: "6g",
}
_MLO_RE_PATH = 512
# On tri-band routers re_path 8 is the secondary 5 GHz (5G-2)
_RE_PATH_5G_SECONDARY = 8
_TRI_BAND = "3"


@dataclass
class ARAiMeshBackhaul:
    """An uplink of an AiMesh node to its parent."""

    medium: ARAiMeshMedium
    mac_parent: MacAddress | None = None
    ssid_parent: Ssid | None = None
    band: ARWiFiBand | None = None
    mac_sta: MacAddress | None = None
    rssi: int | None = None
    port: int | None = None
    link_rate: ARPortSpeed = ARPortSpeed.UNKNOWN


def _uses_band(backhaul: ARAiMeshBackhaul, band: ARWiFiBand) -> bool:
    """Whether the backhaul can run over the frequency of the band."""

    # The links of an MLO backhaul are not reported
    if backhaul.medium is ARAiMeshMedium.MLO:
        return True
    if backhaul.medium is not ARAiMeshMedium.WIRELESS:
        return False
    # Which of two radios of a frequency is used is not always known
    return backhaul.band is None or _BAND_STA.get(
        backhaul.band
    ) == _BAND_STA.get(band)


def _parent_wired(
    raw: dict[str, Any], nodes: list[dict[str, Any]]
) -> MacAddress | None:
    """Find the parent whose `wired_mac` lists this node."""

    mac = raw.get(_KEY_MAC)
    for other in nodes:
        if other is raw:
            continue
        wired = other.get(_KEY_WIRED_MAC)
        if isinstance(wired, list) and mac in wired:
            return MacAddress.from_value_safe(other.get(_KEY_MAC))
    return None


def _parent_wireless(
    raw: dict[str, Any],
    suffix: str,
    ap_fields: tuple[str, ...],
    nodes: list[dict[str, Any]],
) -> MacAddress | None:
    """Find the parent whose AP BSSID matches this node's `pap`."""

    pap = raw.get(_KEY_PAP.format(suffix))
    if not pap:
        return None
    # A node can repeat the fronthaul BSSIDs of its parent, match those last
    for fields in (ap_fields, tuple(f"{ap}_fh" for ap in ap_fields)):
        for other in nodes:
            if other is not raw and any(other.get(ap) == pap for ap in fields):
                return MacAddress.from_value_safe(other.get(_KEY_MAC))
    return None


def _wired_link_rate(raw: dict[str, Any]) -> ARPortSpeed:
    """Read the wired uplink link rate from `wired_port`."""

    wired_port = raw.get(_KEY_WIRED_PORT)
    ports = (
        wired_port.get(_KEY_WAN_PORT) if isinstance(wired_port, dict) else None
    )
    if not isinstance(ports, dict):
        return ARPortSpeed.UNKNOWN
    for info in ports.values():
        code = info.get(_KEY_LINK_RATE) if isinstance(info, dict) else None
        if code:
            return read_ethernet_port_speed(code)
    return ARPortSpeed.UNKNOWN


def _translate_backhaul(
    raw: dict[str, Any], re_path: int, nodes: list[dict[str, Any]]
) -> ARAiMeshBackhaul | None:
    """Resolve the single backhaul uplink of a node."""

    if re_path in _WIRED_RE_PATHS:
        medium = ARAiMeshMedium.WIRED
        if raw.get(_KEY_PLC_STATUS):
            medium = ARAiMeshMedium.PLC
        elif raw.get(_KEY_MOCA_STATUS):
            medium = ARAiMeshMedium.MOCA
        return ARAiMeshBackhaul(
            medium=medium,
            mac_parent=_parent_wired(raw, nodes),
            mac_sta=MacAddress.from_value_safe(raw.get(_KEY_MAC)),
            port=_ETH_RE_PATH_PORT.get(re_path),
            link_rate=_wired_link_rate(raw),
        )

    if re_path == _MLO_RE_PATH:
        mlo = raw.get(_KEY_MLO_STATUS) or {}
        return ARAiMeshBackhaul(
            medium=ARAiMeshMedium.MLO,
            mac_parent=MacAddress.from_value_safe(raw.get(_KEY_PAPMLO)),
            mac_sta=MacAddress.from_value_safe(
                mlo.get(_KEY_MSTA) if isinstance(mlo, dict) else None
            ),
        )

    suffix = _WIRELESS_RE_PATHS.get(re_path)
    if suffix is None:
        return None

    band, ap_fields, sta_field = _BACKHAUL_BANDS[suffix]
    # Tri-band 5 GHz second radio is the 5G-2 backhaul band
    if (
        suffix == "5g"
        and re_path == _RE_PATH_5G_SECONDARY
        and str(raw.get(_KEY_BAND_NUM)) == _TRI_BAND
    ):
        band = ARWiFiBand.BAND_5G2
    return ARAiMeshBackhaul(
        medium=ARAiMeshMedium.WIRELESS,
        mac_parent=_parent_wireless(raw, suffix, ap_fields, nodes),
        ssid_parent=Ssid.from_value_safe(
            raw.get(_KEY_PAP_SSID.format(suffix))
        ),
        band=band,
        mac_sta=MacAddress.from_value_safe(raw.get(sta_field)),
        rssi=raw_to_int(raw.get(_KEY_RSSI.format(suffix))),
    )


# === Node ===


@dataclass
class ARAiMeshNode:
    """An AiMesh device description."""

    mac: MacAddress
    alias: str | MacAddress | None = None
    model: str | None = None
    model_original: str | None = None
    model_display: str | None = None
    icon: str | None = None
    ip: IpAddress | None = None
    region: ARRegion = ARRegion.UNKNOWN
    region_area: int | None = None
    firmware: ARFirmware = field(default_factory=ARFirmware)
    firmware_available: ARFirmware = field(default_factory=ARFirmware)
    firmware_update: bool = False
    online: bool = False
    level: int = 0
    role: ARAiMeshRole = ARAiMeshRole.UNKNOWN
    backhaul: ARAiMeshBackhaul | None = None
    preferred_parent: MacAddress | None = None
    radios: dict[ARWiFiBand, ARAiMeshRadio] = field(default_factory=dict)
    virtual_if: dict[ARWiFiBand, dict[int, ARAiMeshVif]] = field(
        default_factory=dict
    )
    features: frozenset[ARAiMeshFeature] = frozenset()
    dwb: ARWiFiBand | None = None
    ports: list[ARAiMeshPort] = field(default_factory=list)
    lacp: bool | None = None
    led: bool | None = None
    connection_priority: ARAiMeshConnectionPriority | None = None
    # Kept raw for now (option b) - decoded incrementally later
    plc_status: dict[str, Any] | None = None
    moca_status: dict[str, Any] | None = None
    mlo_status: dict[str, Any] | None = None
    capability: dict[str, Any] | None = None
    config: dict[str, Any] | None = None

    @property
    def latest(self) -> ARFirmware:
        """Latest firmware, the installed one when up to date."""

        return (
            self.firmware_available if self.firmware_update else self.firmware
        )

    def can_switch_radio(self, band: ARWiFiBand) -> bool:
        """Whether the router can switch the radio, even of an offline node."""

        return (
            self.role is ARAiMeshRole.NODE
            and _BAND_FEATURE.get(band) in self.features
        )

    def get_switchable_radio(self, band: ARWiFiBand) -> ARAiMeshRadio | None:
        """Get the radio the router can switch, None while not reported."""

        radio = self.radios.get(band)
        if (
            radio is None
            or radio.unit is None
            or radio.state is None
            or not self.can_switch_radio(band)
        ):
            return None
        return radio


def _config_flag(
    config: dict[str, Any], section: str, key: str
) -> bool | None:
    """Read a boolean flag from a config section."""

    sub = config.get(section)
    if not isinstance(sub, dict) or key not in sub:
        return None
    return raw_to_bool(sub[key])


def _connection_priority(
    config: dict[str, Any],
) -> ARAiMeshConnectionPriority | None:
    """Read the node backhaul connection priority setting."""

    sub = config.get(_KEY_BACKHAUL_CTRL)
    if not isinstance(sub, dict) or _KEY_AMAS_ETHERNET not in sub:
        return None
    return ARAiMeshConnectionPriority.from_value(
        raw_to_int(sub[_KEY_AMAS_ETHERNET])
    )


def _preferred_parent(config: dict[str, Any]) -> MacAddress | None:
    """Read the configured preferred parent BSSID (`<` prefix stripped)."""

    prefer = config.get(_KEY_PREFER_AP)
    bssid = prefer.get(_KEY_TARGET_BSSID) if isinstance(prefer, dict) else None
    if not isinstance(bssid, str):
        return None
    return MacAddress.from_value_safe(bssid.lstrip("<"))


def _dwb_band(
    raw: dict[str, Any], radios: dict[ARWiFiBand, ARAiMeshRadio]
) -> ARWiFiBand | None:
    """Resolve the dedicated wireless backhaul band from `dwb_band`."""

    unit = raw_to_int(raw.get(_KEY_DWB_BAND))
    if unit is None or unit < 0:
        return None
    return next((b for b, radio in radios.items() if radio.unit == unit), None)


def _raw_dict(value: Any) -> dict[str, Any] | None:
    """Return the value as-is if it is a dict, else None."""

    return value if isinstance(value, dict) else None


def _translate_node(
    raw: dict[str, Any], nodes: list[dict[str, Any]], *, root: bool
) -> ARAiMeshNode | None:
    """Build a single node description."""

    mac = MacAddress.from_value_safe(raw.get(_KEY_MAC))
    if mac is None:
        return None

    # An offline node also reports `re_path` 0, so only the list position
    # tells the router apart
    role = ARAiMeshRole.ROUTER if root else ARAiMeshRole.NODE
    re_path = raw_to_int(raw.get(_KEY_RE_PATH)) or 0
    backhaul = (
        None
        if root or re_path == 0
        else _translate_backhaul(raw, re_path, nodes)
    )

    # An alias that is a MAC is wrapped so it can be masked when logged
    alias: str | MacAddress | None = raw.get(_KEY_ALIAS) or None
    if alias is not None:
        alias = MacAddress.from_value_safe(alias) or alias

    online = raw_to_bool(raw.get(_KEY_ONLINE)) or False
    # The router can report the radios of another node for an offline one
    units = _translate_band_units(raw) if root or online else {}
    raw_config = raw.get(_KEY_CONFIG)
    config: dict[str, Any] = raw_config if isinstance(raw_config, dict) else {}
    radios = _translate_radios(raw, units, config)
    region, region_area = translate_region(raw.get(_KEY_TCODE))
    firmware = ARFirmware.from_string(raw.get(_KEY_FWVER))
    firmware_available = ARFirmware.from_string(raw.get(_KEY_NEWFWVER))

    return ARAiMeshNode(
        mac=mac,
        alias=alias,
        model=raw.get(_KEY_PRODUCT_ID) or None,
        model_original=raw.get(_KEY_MODEL_NAME) or None,
        model_display=raw.get(_KEY_UI_MODEL_NAME) or None,
        icon=raw.get(_KEY_ICON_MODEL_NAME) or None,
        ip=IpAddress.from_value_safe(raw.get(_KEY_IP)),
        region=region,
        region_area=region_area,
        firmware=firmware,
        firmware_available=firmware_available,
        firmware_update=is_newer(firmware, firmware_available),
        online=online,
        level=raw_to_int(raw.get(_KEY_LEVEL)) or 0,
        role=role,
        backhaul=backhaul,
        preferred_parent=_preferred_parent(config),
        radios=radios,
        virtual_if=_translate_vifs(raw, units),
        features=translate_features(raw.get(_KEY_CAPABILITY)),
        dwb=_dwb_band(raw, radios),
        ports=_translate_ports(raw),
        lacp=_config_flag(config, _KEY_LINK_AGGREGATION, _KEY_LACP_ENABLED),
        led=_config_flag(config, _KEY_CTRL_LED, _KEY_LED_VAL),
        connection_priority=_connection_priority(config),
        plc_status=_raw_dict(raw.get(_KEY_PLC_STATUS)),
        moca_status=_raw_dict(raw.get(_KEY_MOCA_STATUS)),
        mlo_status=_raw_dict(raw.get(_KEY_MLO_STATUS)),
        capability=_remaining_capability(raw),
        config=_remaining_config(config),
    )


# === Onboarding status ===


@dataclass
class ARAiMeshOnboardingStatus:
    """AiMesh onboarding process state (`get_onboardingstatus`)."""

    ready: bool = False
    status: int | None = None
    stage: int | None = None
    result: int | None = None
    fail_result: int | None = None
    count: int | None = None
    re_count: int | None = None
    re_maxnum: int | None = None
    wifi_quality: int | None = None
    rssi: int | None = None
    model: str | None = None


_ONBOARDING_STATUS: tuple[tuple[str, str, Callable[[Any], Any]], ...] = (
    ("cfg_obcount", "count", raw_to_int),
    ("cfg_obfailresult", "fail_result", raw_to_int),
    ("cfg_obresult", "result", raw_to_int),
    ("cfg_obrssi", "rssi", raw_to_int),
    ("cfg_obstage", "stage", raw_to_int),
    ("cfg_obstatus", "status", raw_to_int),
    ("cfg_re_maxnum", "re_maxnum", raw_to_int),
    ("cfg_ready", "ready", raw_to_bool),
    ("cfg_recount", "re_count", raw_to_int),
    ("cfg_wifi_quality", "wifi_quality", raw_to_int),
)


def translate_onboarding_status(raw: Any) -> ARAiMeshOnboardingStatus:
    """Build the onboarding status from `get_onboardingstatus`."""

    if not isinstance(raw, dict):
        return ARAiMeshOnboardingStatus()

    return ARAiMeshOnboardingStatus(
        **read_table(raw, _ONBOARDING_STATUS),
        model=raw.get(_KEY_CFG_UI_OBMODEL)
        or raw.get(_KEY_CFG_OBMODEL)
        or None,
    )


# === Topology ===


@dataclass
class ARAiMeshTopology:
    """A graph of AiMesh nodes with reconstruction helpers."""

    nodes: dict[MacAddress, ARAiMeshNode] = field(default_factory=dict)
    status: ARAiMeshOnboardingStatus = field(
        default_factory=ARAiMeshOnboardingStatus
    )

    def get(self, mac: Any) -> ARAiMeshNode | None:
        """Get a node by MAC."""

        key = MacAddress.from_value_safe(mac)
        return self.nodes.get(key) if key is not None else None

    @property
    def online(self) -> int:
        """Number of online nodes, the router included."""

        return sum(node.online for node in self.nodes.values())

    def is_only_update(self, mac: Any) -> bool:
        """Whether an update of the group would update only this node."""

        node = self.get(mac)
        return (
            node is not None
            and node.role is not ARAiMeshRole.ROUTER
            and node.online
            and node.firmware_update
            # The device decides what to install, so any other offer counts
            and all(
                other.firmware_available in (ARFirmware(), other.firmware)
                for other in self.nodes.values()
                if other is not node
                and (other.online or other.role is ARAiMeshRole.ROUTER)
            )
        )

    def is_radio_in_use(self, mac: Any, band: ARWiFiBand) -> bool:
        """Whether the radio of a node can carry an AiMesh connection."""

        node = self.get(mac)
        if node is None:
            return False

        # An online node with an unknown backhaul can depend on any radio
        if node.online and (
            node.backhaul is None or _uses_band(node.backhaul, band)
        ):
            return True
        return any(
            other.backhaul is not None
            and _uses_band(other.backhaul, band)
            and self._can_be_parent(node, other)
            for other in self.nodes.values()
            if other is not node and other.online
        )

    def _can_be_parent(self, node: ARAiMeshNode, other: ARAiMeshNode) -> bool:
        """Whether the other node can be connected to the node."""

        parent = self.parent(other.mac)
        if parent is not None:
            return parent is node
        # An unresolved parent is always closer to the router
        return other.level > node.level

    def macs(self) -> list[MacAddress]:
        """All node MACs (for `all nodes` discovery)."""

        return list(self.nodes)

    def root(self) -> ARAiMeshNode | None:
        """Return the router / CAP node, if present."""

        return next(
            (n for n in self.nodes.values() if n.role is ARAiMeshRole.ROUTER),
            None,
        )

    def parent(self, mac: Any) -> ARAiMeshNode | None:
        """Return the direct parent of a node."""

        node = self.get(mac)
        if node is None or node.backhaul is None:
            return None
        parent = node.backhaul.mac_parent
        return self.nodes.get(parent) if parent is not None else None

    def children(self, mac: Any) -> list[ARAiMeshNode]:
        """Return the direct children of a node."""

        target = MacAddress.from_value_safe(mac)
        if target is None:
            return []
        return [
            n
            for n in self.nodes.values()
            if n.backhaul is not None and n.backhaul.mac_parent == target
        ]

    def descendants(self, mac: Any) -> list[ARAiMeshNode]:
        """All nodes below a node (every generation)."""

        result: list[ARAiMeshNode] = []
        # Guards against a parent cycle in a mid-roam snapshot
        seen = {MacAddress.from_value_safe(mac)}
        queue = deque(self.children(mac))
        while queue:
            node = queue.popleft()
            if node.mac in seen:
                continue
            seen.add(node.mac)
            result.append(node)
            queue.extend(self.children(node.mac))
        return result

    def path_to_root(self, mac: Any) -> list[ARAiMeshNode]:
        """Nodes from the given node up to the root (inclusive)."""

        path: list[ARAiMeshNode] = []
        node = self.get(mac)
        seen: set[MacAddress] = set()
        while node is not None and node.mac not in seen:
            seen.add(node.mac)
            path.append(node)
            node = self.parent(node.mac)
        return path


def translate_topology(
    nodes: Any,
    status: ARAiMeshOnboardingStatus | None = None,
) -> ARAiMeshTopology:
    """Build a topology from the `get_cfg_clientlist` node list."""

    raw_nodes = (
        [n for n in nodes if isinstance(n, dict)]
        if isinstance(nodes, list)
        else []
    )
    result: dict[MacAddress, ARAiMeshNode] = {}
    # The router is always listed first (`aimesh_topology.html` cap_obj)
    for index, raw in enumerate(raw_nodes):
        node = _translate_node(raw, raw_nodes, root=index == 0)
        if node is not None:
            result[node.mac] = node

    return ARAiMeshTopology(
        nodes=result,
        status=status or ARAiMeshOnboardingStatus(),
    )
