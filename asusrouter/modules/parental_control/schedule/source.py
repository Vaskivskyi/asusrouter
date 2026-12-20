"""Parental control data source for AsusRouter."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.nvram import (
    ARNvramType,
    async_fetch_values,
    nvram_arguments,
)
from asusrouter.modules.parental_control.enums import (
    ARParentalControlField,
    ARParentalControlScheduleMode,
    ARParentalControlType,
)
from asusrouter.modules.parental_control.schedule.timemap import (
    DEFAULT_TIMEMAP,
    apply_mode,
    parse_timemap,
    serialize_timemap,
    timemap_mode,
)
from asusrouter.modules.source import ARDataSource
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_bool, raw_to_str
from asusrouter.tools.identifiers import MacAddress
from asusrouter.tools.readers.nvram_list import split_parallel
from asusrouter.tools.types import ARCallbackType

# Rules-engine master toggle
KEY_STATE = ARNvramType.PARENTAL_CONTROL_STATE
# Parallel per-rule lists, aligned by position and `>`-joined
KEY_MAC = ARNvramType.PARENTAL_CONTROL_MAC
KEY_NAME = ARNvramType.PARENTAL_CONTROL_NAME
KEY_TYPE = ARNvramType.PARENTAL_CONTROL_TYPE
KEY_TIMEMAP = ARNvramType.PARENTAL_CONTROL_TIMEMAP

# A rule, as read and as written, for a clean round-trip
ARParentalControlRule = dict[ARParentalControlField, Any]

# Full NVRAM request for the parental control state, built once
PC_REQUEST: tuple[ARNvramType, ...] = (
    KEY_STATE,
    KEY_MAC,
    KEY_NAME,
    KEY_TYPE,
    KEY_TIMEMAP,
)


class ARParentalControlSource(ARDataSource):
    """AsusRouter parental control data source."""


# Universal instance - preferred
ARParentalControlSourceUniversal: ARParentalControlSource = (
    ARParentalControlSource()
)


async def fetch_state(
    callback: ARCallbackType,
    source: ARParentalControlSource,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> dict[Any, Any]:
    """Fetch the parental control configuration through the NVRAM module."""

    return await async_fetch_values(fetch_data_callback, PC_REQUEST)


def rule_schedule_mode(
    rule: ARParentalControlRule,
) -> ARParentalControlScheduleMode:
    """Resolve a rule's schedule mode: explicit MODE field else timemap."""

    mode = rule.get(ARParentalControlField.MODE)
    if mode is not None:
        return ARParentalControlScheduleMode.from_value(mode)
    return timemap_mode(str(rule.get(ARParentalControlField.TIMEMAP) or ""))


def rule_entry_count(rule: ARParentalControlRule) -> int:
    """Count the schedule windows a rule serializes to.

    Mirrors `_rule_timemap`: a parsed `SCHEDULE` wins, else the raw
    `TIMEMAP`, else the seeded default.
    """

    schedule = rule.get(ARParentalControlField.SCHEDULE)
    if schedule is not None:
        return len(schedule)
    raw = rule.get(ARParentalControlField.TIMEMAP)
    return len(parse_timemap(raw if raw else DEFAULT_TIMEMAP))


def _parse_rule(
    mac: MacAddress, name: str, type_: str, timemap: str
) -> ARParentalControlRule:
    """Build a single rule dict from its aligned list fields."""

    timemap_str = raw_to_str(timemap) or ""

    return {
        ARParentalControlField.MAC: mac,
        ARParentalControlField.NAME: raw_to_str(name) or "",
        ARParentalControlField.TYPE: ARParentalControlType.from_value(type_),
        ARParentalControlField.MODE: timemap_mode(timemap_str),
        ARParentalControlField.SCHEDULE: parse_timemap(timemap_str),
        ARParentalControlField.TIMEMAP: timemap_str,
    }


def _parse_rules(
    data: dict[Any, Any],
) -> dict[MacAddress, ARParentalControlRule]:
    """Parse the parallel per-rule lists into rule dicts by their MAC."""

    rows = split_parallel(
        data.get(KEY_MAC),
        data.get(KEY_NAME),
        data.get(KEY_TYPE),
        data.get(KEY_TIMEMAP),
    )

    # The device keeps one rule per MAC, the first of saved duplicates wins;
    # a row without a valid MAC cannot be keyed and is dropped
    rules: dict[MacAddress, ARParentalControlRule] = {}
    for raw_mac, name, type_, timemap in rows:
        mac = MacAddress.from_value_safe(raw_mac)
        if mac is not None and mac not in rules:
            rules[mac] = _parse_rule(mac, name, type_, timemap)
    return rules


def _rule_timemap(rule: ARParentalControlRule) -> str:
    """Serialize a rule's timemap from its schedule entries, else the raw one.

    A parsed `SCHEDULE` is authoritative when present; otherwise the raw
    `TIMEMAP` string passes through. Either way the rule's mode is applied.
    """

    mode = rule_schedule_mode(rule)

    schedule = rule.get(ARParentalControlField.SCHEDULE)
    if schedule is not None:
        return serialize_timemap(schedule, mode)

    raw = str(rule.get(ARParentalControlField.TIMEMAP) or DEFAULT_TIMEMAP)
    return apply_mode(raw, mode)


def _rule_field(rule: ARParentalControlRule) -> tuple[str, ...]:
    """Serialize a rule dict into its (mac, name, type, timemap) fields."""

    mac = rule.get(ARParentalControlField.MAC)
    mac_str = mac.as_asus() if isinstance(mac, MacAddress) else str(mac or "")

    type_ = ARParentalControlType.from_value(
        rule.get(ARParentalControlField.TYPE)
    )

    return (
        mac_str,
        str(rule.get(ARParentalControlField.NAME) or ""),
        str(type_.value),
        _rule_timemap(rule),
    )


def serialize_rules(
    rules: list[ARParentalControlRule],
) -> dict[str, str]:
    """Serialize rule dicts into the parallel `>`-joined nvram lists."""

    columns = [_rule_field(rule) for rule in rules]
    return nvram_arguments(
        {
            KEY_MAC: ">".join(column[0] for column in columns),
            KEY_NAME: ">".join(column[1] for column in columns),
            KEY_TYPE: ">".join(column[2] for column in columns),
            KEY_TIMEMAP: ">".join(column[3] for column in columns),
        }
    )


def translate_state(
    data: Any, **kwargs: Any
) -> dict[ARParentalControlField, Any]:
    """Translate raw parental control nvram into a structured dict."""

    if not isinstance(data, dict) or not data:
        return {}

    return {
        ARParentalControlField.STATE: raw_to_bool(data.get(KEY_STATE))
        or False,
        ARParentalControlField.RULES: _parse_rules(data),
    }


ARCallReg.register_source(
    ARParentalControlSource,
    fetch_state=fetch_state,
    translate_state=translate_state,
)


__all__ = [
    "ARParentalControlRule",
    "ARParentalControlSource",
    "ARParentalControlSourceUniversal",
    "fetch_state",
    "rule_entry_count",
    "rule_schedule_mode",
    "serialize_rules",
    "translate_state",
]
