"""Parental control support."""

from __future__ import annotations

from typing import TYPE_CHECKING

from asusrouter.modules.parental_control.enums import (
    ARParentalControlCapability,
)
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.support.helpers import support_capability
from asusrouter.tools.converters.raw import raw_to_int

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity

# Minimum `PC_SCHED_V3` support for the block-all switch (web UI rule)
BLOCK_ALL_MIN_VERSION = 2


def pc_capability(
    identity: ARDeviceIdentity | None, capability: ARParentalControlCapability
) -> int | None:
    """Read a parental control capability as int, None when unknown."""

    if identity is None:
        return None
    return raw_to_int(
        support_capability(
            identity.support,
            ARSupportType.PARENTAL_CONTROL_CAPABILITIES,
            capability,
        )
    )


def block_all_supported(identity: ARDeviceIdentity | None) -> bool:
    """Whether the device applies the block-all switch."""

    # Firmware without `PC_SCHED_V3` has no consumer for the switch
    version = pc_capability(
        identity, ARParentalControlCapability.SCHED_VERSION
    )
    return version is not None and version >= BLOCK_ALL_MIN_VERSION


__all__ = [
    "BLOCK_ALL_MIN_VERSION",
    "block_all_supported",
    "pc_capability",
]
