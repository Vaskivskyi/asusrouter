"""Shared regex fragments for log event translation."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from asusrouter.modules.log.enums import AREventKey
from asusrouter.tools.identifiers import MacAddress, WiFiInterface

# A MAC address as the firmware prints it (colon-separated)
MAC_PATTERN = r"[0-9A-Fa-f:]+"

# A `wl<unit>[.<subunit>]` interface token, read as the `wl_id` field
WL_PATTERN = r"(?P<wl_id>wl[\d.]+)"

# A radio named either way
RADIO_PATTERN = rf"(?:{WL_PATTERN}|(?P<interface>eth\d+))"

# Converters for the fields the fragments above read
CLIENT_CONVERT: dict[AREventKey, Callable[[str], Any]] = {
    AREventKey.CLIENT_MAC: MacAddress.from_value_safe,
}
RADIO_CONVERT: dict[AREventKey, Callable[[str], Any]] = {
    AREventKey.WL_ID: WiFiInterface.from_value_safe,
}
