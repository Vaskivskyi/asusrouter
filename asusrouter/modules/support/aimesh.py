"""Supported AiMesh."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.aimesh.enums import ARAiMeshCapability
from asusrouter.modules.support.flag import ARSupportValue
from asusrouter.modules.support.helpers import (
    make_bool_translator,
    read_flags,
    read_ints,
)

translate_aimesh = make_bool_translator(ARSupportValue.AIMESH.value)

_CAPABILITY_FLAGS = {
    ARSupportValue.AIMESH_NEW_ONBOARDING.value: (
        ARAiMeshCapability.NEW_ONBOARDING
    ),
    ARSupportValue.AIMESH_NODE.value: ARAiMeshCapability.NODE,
    ARSupportValue.AIMESH_ROUTER.value: ARAiMeshCapability.ROUTER,
}


_CAPABILITY_INTS: dict[str, ARAiMeshCapability] = {
    ARSupportValue.AIMESH.value: ARAiMeshCapability.GENERATION,
}


def translate_aimesh_capabilities(
    data: dict[str, Any],
) -> dict[ARAiMeshCapability, bool | int]:
    """Map advertised AiMesh capabilities; GENERATION carries the version."""

    capabilities: dict[ARAiMeshCapability, bool | int] = read_flags(
        _CAPABILITY_FLAGS, data
    ) | read_ints(_CAPABILITY_INTS, data)
    return capabilities
