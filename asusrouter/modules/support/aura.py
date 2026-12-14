"""Supported Aura features."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.aura.enums import ARAuraCapability
from asusrouter.modules.support.flag import ARSupportValue
from asusrouter.modules.support.helpers import (
    make_bool_translator,
    read_flags,
    read_ints,
)

translate_aura = make_bool_translator(ARSupportValue.AURA.value)


_CAPABILITY_FLAGS: dict[str, ARAuraCapability] = {
    ARSupportValue.AURA_LEGACY.value: ARAuraCapability.LEGACY,
    ARSupportValue.AURA_NIGHT_MODE.value: ARAuraCapability.NIGHT_MODE,
}
_CAPABILITY_INTS: dict[str, ARAuraCapability] = {
    ARSupportValue.AURA_ZONE.value: ARAuraCapability.ZONE,
}


def translate_aura_capabilities(
    data: dict[str, Any],
) -> dict[ARAuraCapability, bool | int]:
    """Map advertised Aura capabilities; ZONE carries the zone count."""

    capabilities: dict[ARAuraCapability, bool | int] = read_flags(
        _CAPABILITY_FLAGS, data
    ) | read_ints(_CAPABILITY_INTS, data)
    return capabilities
