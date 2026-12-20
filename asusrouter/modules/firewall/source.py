"""Firewall data source for AsusRouter."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.firewall.enums import ARFirewallField
from asusrouter.modules.nvram import ARNvramType, async_fetch_values
from asusrouter.modules.source import ARDataSource
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_bool
from asusrouter.tools.types import ARCallbackType

# `fw_enable_x` turns the whole firewall on or off
KEY_FIREWALL = ARNvramType.FIREWALL_STATE


class ARFirewallSource(ARDataSource):
    """AsusRouter firewall data source."""


# Universal instance - preferred
ARFirewallSourceUniversal: ARFirewallSource = ARFirewallSource()


async def fetch_state(
    callback: ARCallbackType,
    source: ARFirewallSource,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> dict[Any, Any]:
    """Fetch the firewall switch through the NVRAM module."""

    return await async_fetch_values(fetch_data_callback, KEY_FIREWALL)


def translate_state(data: Any, **kwargs: Any) -> dict[ARFirewallField, bool]:
    """Translate the raw firewall nvram into a structured dict."""

    if not isinstance(data, dict) or not data:
        return {}
    return {
        ARFirewallField.STATE: raw_to_bool(data.get(KEY_FIREWALL)) or False
    }


ARCallReg.register_source(
    ARFirewallSource,
    fetch_state=fetch_state,
    translate_state=translate_state,
)


__all__ = [
    "KEY_FIREWALL",
    "ARFirewallSource",
    "ARFirewallSourceUniversal",
    "fetch_state",
    "translate_state",
]
