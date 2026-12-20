"""Parser for the get_port_status.cgi endpoint."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from asusrouter.modules.ports.base import (
    KEY_PORT_INFO,
    ARPortCableState,
    ARPortsData,
    read_port_capabilities,
    read_port_flags,
    read_port_kind,
    read_port_speed,
    read_port_type,
    warn_unknown_port,
)
from asusrouter.modules.ports.enums import (
    ARPortCablePair,
    ARPortCableStatus,
    ARPortCapability,
    ARPortProperty,
    ARPortsInfo,
    ARPortSpeed,
    ARPortType,
)
from asusrouter.modules.usb import ARUSBDevice, ARUSBSpeed
from asusrouter.tools.converters.raw import raw_to_bool, raw_to_int, raw_to_str
from asusrouter.tools.identifiers import MacAddress
from asusrouter.tools.readers import read_table

# Native-name prefixes used by the modern endpoint
_NATIVE_PREFIXES = ("L", "W", "U")

# Fields of the modern payload that need bespoke handling. The uniform
# ones live in `_PORT_FIELDS` and the node-level ones in `_NODE_INFO`
_KEY_CAP = "cap"
_KEY_DEVICES = "devices"
_KEY_IS_ON = "is_on"
_KEY_LINK_RATE = "link_rate"
_KEY_MAX_RATE = "max_rate"
_KEY_NODE_INFO = "node_info"

# Cable pair length, formatted with the pair's own raw field name
_KEY_PAIR_LENGTH = "{}_len"


# Node-level info: raw key -> member, converter
_NODE_INFO: tuple[tuple[str, ARPortsInfo, Callable[[Any], Any]], ...] = (
    ("cd_good_to_go", ARPortsInfo.CD_GOOD_TO_GO, raw_to_bool),
    ("per_port_power_limit", ARPortsInfo.PER_PORT_POWER_LIMIT, raw_to_int),
    ("power_limit", ARPortsInfo.POWER_LIMIT, raw_to_int),
    ("power_remain", ARPortsInfo.POWER_REMAIN, raw_to_int),
)

# Simple per-port fields: raw key -> property, converter
_PORT_FIELDS: tuple[tuple[str, ARPortProperty, Callable[[Any], Any]], ...] = (
    ("ifname", ARPortProperty.IFNAME, raw_to_str),
    ("ui_display", ARPortProperty.UI_DISPLAY, raw_to_str),
    ("seq_no", ARPortProperty.SEQ_NO, raw_to_int),
    ("flag", ARPortProperty.FLAG, read_port_flags),
    ("phy_port_id", ARPortProperty.PHY_PORT_ID, raw_to_int),
    ("ext_port_id", ARPortProperty.EXT_PORT_ID, raw_to_int),
    ("timeout", ARPortProperty.TIMEOUT, raw_to_int),
    ("linkrecover", ARPortProperty.LINK_RECOVER, raw_to_bool),
)


def validate_native_name(label: str) -> str | None:
    """Normalize a modern port label, or None if it is unknown.

    Modern labels are already in the target form (`L1`, `W0`, `U1`,
    `AI`); this only validates them and warns once on anything else.
    """

    if label == "AI":
        return "AI"
    if label[:1] in _NATIVE_PREFIXES and label[1:].isdigit():
        return label

    warn_unknown_port(label)
    return None


def read_role(
    name: str,
    base_role: ARPortType,
    capabilities: dict[ARPortCapability, bool],
    max_rate: ARPortSpeed | ARUSBSpeed,
) -> ARPortType:
    """Resolve the port role from its label and capabilities.

    `base_role` is the capability-derived type, reused here to avoid
    recomputing it.
    """

    # The AI board is a dedicated internal port identified by its label
    if name == "AI":
        return ARPortType.AI

    # A 10G-capable port advertising SFP+ is an SFP+ port
    if (
        max_rate == ARPortSpeed.MBPS_10000
        and capabilities.get(ARPortCapability.SFPP) is True
    ):
        return ARPortType.SFPP

    return base_role


def read_cable(
    values: dict[str, Any],
) -> dict[ARPortCablePair, ARPortCableState]:
    """Collapse the per-pair cable diagnostics into a single mapping."""

    cable: dict[ARPortCablePair, ARPortCableState] = {}
    for pair in ARPortCablePair:
        if pair.value not in values:
            continue
        cable[pair] = ARPortCableState(
            status=ARPortCableStatus.from_value(
                raw_to_int(values.get(pair.value))
            ),
            length=raw_to_int(values.get(_KEY_PAIR_LENGTH.format(pair.value)))
            or 0,
        )

    return cable


def read_devices(values: dict[str, Any]) -> list[ARUSBDevice]:
    """Parse the USB devices connected to a port, if any."""

    raw_devices = values.get(_KEY_DEVICES)
    if not isinstance(raw_devices, dict):
        return []

    return [
        ARUSBDevice.from_raw(position, raw)
        for position, raw in raw_devices.items()
        if isinstance(raw, dict)
    ]


def read_node_info(raw: dict[str, Any]) -> dict[ARPortsInfo, Any]:
    """Parse the node-level info reported alongside the ports."""

    return read_table(raw, _NODE_INFO)


def read_port(name: str, values: dict[str, Any]) -> dict[ARPortProperty, Any]:
    """Parse a single modern port entry into a property mapping."""

    capabilities = read_port_capabilities(values.get(_KEY_CAP))
    base_role = read_port_type(capabilities)

    link_rate = read_port_speed(
        base_role, raw_to_int(values.get(_KEY_LINK_RATE)) or 0
    )
    max_rate = read_port_speed(
        base_role, raw_to_int(values.get(_KEY_MAX_RATE)) or 0
    )

    port: dict[ARPortProperty, Any] = {
        ARPortProperty.NATIVE_NAME: name,
        ARPortProperty.KIND: read_port_kind(name),
        ARPortProperty.STATE: raw_to_bool(values.get(_KEY_IS_ON)),
        ARPortProperty.LINK_RATE: link_rate,
        ARPortProperty.MAX_RATE: max_rate,
        ARPortProperty.ROLE: read_role(
            name, base_role, capabilities, max_rate
        ),
        ARPortProperty.CAPABILITIES: [
            cap for cap, present in capabilities.items() if present
        ],
        ARPortProperty.EXTENDED: True,
    }

    for raw_key, prop, converter in _PORT_FIELDS:
        if raw_key in values:
            port[prop] = converter(values[raw_key])

    cable = read_cable(values)
    if cable:
        port[ARPortProperty.CABLE] = cable

    # Only USB ports list USB devices; MoCA ports list MoCA nodes there
    if port[ARPortProperty.KIND] is ARPortType.USB:
        devices = read_devices(values)
        if devices:
            port[ARPortProperty.DEVICES] = devices

    return port


def translate_port_status(
    data: dict[str, Any],
) -> dict[MacAddress, ARPortsData]:
    """Translate a get_port_status.cgi payload to the unified format."""

    node_info = data.get(_KEY_NODE_INFO) or {}
    port_info = data.get(KEY_PORT_INFO) or {}

    # Preserve order: ports first, then any node-info-only MACs
    macs = list(port_info) + [m for m in node_info if m not in port_info]

    result: dict[MacAddress, ARPortsData] = {}
    for mac_raw in macs:
        mac = MacAddress.from_value_safe(mac_raw)
        if mac is None:
            continue

        ports: list[dict[ARPortProperty, Any]] = []
        for label, values in (port_info.get(mac_raw) or {}).items():
            name = validate_native_name(label)
            if name is None:
                continue
            ports.append(read_port(name, values))

        result[mac] = ARPortsData(
            info=read_node_info(node_info.get(mac_raw) or {}),
            ports=ports,
        )

    return result
