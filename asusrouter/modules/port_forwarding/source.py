"""Port forwarding data source for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from asusrouter.modules.nvram import ARNvramType, async_fetch_values
from asusrouter.modules.port_forwarding.enums import (
    ARPortForwardingField,
    ARPortForwardingProtocol,
)
from asusrouter.modules.source import ARDataSource
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_bool, raw_to_int, raw_to_str
from asusrouter.tools.identifiers.ip import IpAddress, IpInterface
from asusrouter.tools.readers.nvram_list import get_field, split_table
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity

KEY_STATE = ARNvramType.PORT_FORWARDING_STATE
# Per-WAN rule lists; secondary is only populated on dual-WAN load-balance
RULE_KEYS: dict[int, ARNvramType] = {
    0: ARNvramType.PORT_FORWARDING_LIST,
    1: ARNvramType.PORT_FORWARDING_LIST_SECONDARY,
}

# WAN unit of a rule that does not name one
DEFAULT_WAN_UNIT = 0

# Full NVRAM request for the port forwarding state, built once
PF_REQUEST: tuple[ARNvramType, ...] = (KEY_STATE, *RULE_KEYS.values())

# nvram rule columns: name > external_port > internal_ip > internal_port >
# protocol > source_ip
_COL_NAME = 0
_COL_EXTERNAL_PORT = 1
_COL_INTERNAL_IP = 2
_COL_INTERNAL_PORT = 3
_COL_PROTOCOL = 4
_COL_SOURCE_IP = 5


class ARPortForwardingSource(ARDataSource):
    """AsusRouter port forwarding data source."""


# Universal instance - preferred
ARPortForwardingSourceUniversal: ARPortForwardingSource = (
    ARPortForwardingSource()
)


async def fetch_state(
    callback: ARCallbackType,
    source: ARPortForwardingSource,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    identity: ARDeviceIdentity | None = None,
    **kwargs: Any,
) -> dict[Any, Any]:
    """Fetch the port forwarding configuration through the NVRAM module."""

    return await async_fetch_values(fetch_data_callback, PF_REQUEST)


def _parse_rule(
    parts: list[str], wan_unit: int
) -> dict[ARPortForwardingField, Any]:
    """Build a single rule dict from its nvram columns."""

    def col(index: int) -> str | None:
        return get_field(parts, index)

    protocol = ARPortForwardingProtocol.from_value(col(_COL_PROTOCOL))

    rule: dict[ARPortForwardingField, Any] = {
        ARPortForwardingField.PROTOCOL: protocol,
        ARPortForwardingField.WAN_UNIT: wan_unit,
    }

    name = raw_to_str(col(_COL_NAME))
    if name is not None:
        rule[ARPortForwardingField.NAME] = name

    external = raw_to_str(col(_COL_EXTERNAL_PORT))
    if protocol is ARPortForwardingProtocol.OTHER:
        # For OTHER the external-port slot carries a raw IP protocol number
        number = raw_to_int(external)
        if number is not None:
            rule[ARPortForwardingField.PROTOCOL_NUMBER] = number
    elif external is not None:
        rule[ARPortForwardingField.EXTERNAL_PORT] = external

    internal_ip = IpAddress.from_value_safe(col(_COL_INTERNAL_IP))
    if internal_ip is not None:
        rule[ARPortForwardingField.INTERNAL_IP] = internal_ip

    internal_port = raw_to_str(col(_COL_INTERNAL_PORT))
    if internal_port is not None:
        rule[ARPortForwardingField.INTERNAL_PORT] = internal_port

    source_ip = IpInterface.from_value_safe(col(_COL_SOURCE_IP))
    if source_ip is not None:
        rule[ARPortForwardingField.SOURCE_IP] = source_ip

    return rule


def _parse_rules(
    raw: Any, wan_unit: int
) -> list[dict[ARPortForwardingField, Any]]:
    """Parse one WAN's rule list into rule dicts."""

    return [_parse_rule(parts, wan_unit) for parts in split_table(raw)]


def read_external(
    rule: dict[ARPortForwardingField, Any],
) -> tuple[ARPortForwardingProtocol, Any]:
    """Read a rule's protocol and external value (number for OTHER)."""

    protocol = ARPortForwardingProtocol.from_value(
        rule.get(ARPortForwardingField.PROTOCOL)
    )
    external = rule.get(
        ARPortForwardingField.PROTOCOL_NUMBER
        if protocol is ARPortForwardingProtocol.OTHER
        else ARPortForwardingField.EXTERNAL_PORT
    )
    return protocol, external


@dataclass(frozen=True, slots=True, kw_only=True)
class ARPortForwardingRuleKey:
    """Stable id of a port forwarding rule."""

    wan_unit: int
    protocol: ARPortForwardingProtocol
    # External port (range), or the protocol number for OTHER
    external: str
    source: str | None = None

    def __str__(self) -> str:
        """Render the id as text, e.g. `0_TCP_8080_10.0.0.0/24`."""

        parts = [str(self.wan_unit), str(self.protocol), self.external]
        if self.source is not None:
            parts.append(self.source)
        return "_".join(parts)


def rule_key(
    rule: dict[ARPortForwardingField, Any],
) -> ARPortForwardingRuleKey:
    """Build the stable id of a rule from the fields the device keeps unique.

    Mirrors the web UI's duplicate check - name, internal IP and internal port
    are not part of it, since one external port maps to a single forward.
    """

    protocol, external = read_external(rule)
    source: str | None = None
    source_ip = rule.get(ARPortForwardingField.SOURCE_IP)
    if source_ip is not None and source_ip != "":
        iface = IpInterface.from_value_safe(source_ip)
        source = str(iface) if iface is not None else str(source_ip)
    return ARPortForwardingRuleKey(
        wan_unit=rule.get(ARPortForwardingField.WAN_UNIT, DEFAULT_WAN_UNIT),
        protocol=protocol,
        external="" if external is None else str(external),
        source=source,
    )


def _rule_columns(rule: dict[ARPortForwardingField, Any]) -> list[str]:
    """Serialize a rule dict back into its ordered nvram columns."""

    protocol, external = read_external(rule)

    # In nvram column order: name, external, internal_ip, internal_port,
    # protocol, source_ip
    values = (
        rule.get(ARPortForwardingField.NAME),
        external,
        rule.get(ARPortForwardingField.INTERNAL_IP),
        rule.get(ARPortForwardingField.INTERNAL_PORT),
        protocol,
        rule.get(ARPortForwardingField.SOURCE_IP),
    )
    return ["" if value is None else str(value) for value in values]


def serialize_rules(rules: list[dict[ARPortForwardingField, Any]]) -> str:
    """Serialize a list of rule dicts into the raw nvram list string."""

    return "".join(f"<{'>'.join(_rule_columns(rule))}" for rule in rules)


def translate_state(
    data: Any,
    *,
    identity: ARDeviceIdentity | None = None,
    **kwargs: Any,
) -> dict[ARPortForwardingField, Any]:
    """Translate raw port forwarding nvram into a structured dict."""

    if not isinstance(data, dict) or not data:
        return {}

    # Keyed by rule id, the first of saved duplicates wins
    rules: dict[ARPortForwardingRuleKey, dict[ARPortForwardingField, Any]] = {}
    for wan_unit, key in RULE_KEYS.items():
        for rule in _parse_rules(data.get(key), wan_unit):
            rules.setdefault(rule_key(rule), rule)

    return {
        ARPortForwardingField.STATE: raw_to_bool(data.get(KEY_STATE)) or False,
        ARPortForwardingField.RULES: rules,
    }


ARCallReg.register_source(
    ARPortForwardingSource,
    fetch_state=fetch_state,
    translate_state=translate_state,
)


__all__ = [
    "DEFAULT_WAN_UNIT",
    "PF_REQUEST",
    "RULE_KEYS",
    "ARPortForwardingRuleKey",
    "ARPortForwardingSource",
    "ARPortForwardingSourceUniversal",
    "fetch_state",
    "read_external",
    "rule_key",
    "serialize_rules",
    "translate_state",
]
