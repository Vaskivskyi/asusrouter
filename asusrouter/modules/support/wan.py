"""Supported WAN."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.support.flag import ARSupportValue
from asusrouter.modules.support.helpers import (
    make_bool_translator,
    read_flags,
    read_ints,
)
from asusrouter.modules.wan import ARWANCapability

translate_wan = make_bool_translator(
    ARSupportValue.WAN_NOWAN.value, negate=True
)

_CAPABILITY_FLAGS = {
    ARSupportValue.WAN_AGGREGATION.value: ARWANCapability.AGGREGATION,
    ARSupportValue.WAN_DUALWAN.value: ARWANCapability.DUALWAN,
    ARSupportValue.WAN_REAL_IP.value: ARWANCapability.REAL_IP,
}


_CAPABILITY_INTS: dict[str, ARWANCapability] = {
    ARSupportValue.WAN_LIMIT.value: ARWANCapability.LIMIT,
}


def translate_wan_capabilities(
    data: dict[str, Any],
) -> dict[ARWANCapability, bool | int]:
    """Map advertised WAN capabilities; LIMIT carries the port count."""

    capabilities: dict[ARWANCapability, bool | int] = read_flags(
        _CAPABILITY_FLAGS, data
    ) | read_ints(_CAPABILITY_INTS, data)
    return capabilities
