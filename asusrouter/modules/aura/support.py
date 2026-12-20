"""Aura device-support helpers for AsusRouter."""

from __future__ import annotations

from typing import TYPE_CHECKING

from asusrouter.modules.aura.enums import ARAuraBackend, ARAuraCapability
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.support.helpers import (
    support_available,
    support_available_in,
    support_capability,
)

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity


def aura_backend(identity: ARDeviceIdentity | None) -> ARAuraBackend | None:
    """Get the Aura data format of the device, None without Aura."""

    if identity is None:
        return None
    # A device reporting both uses the newer format
    if support_available(identity.support, ARSupportType.AURA):
        return ARAuraBackend.LEDG
    if support_available_in(
        identity.support,
        ARSupportType.AURA_CAPABILITIES,
        ARAuraCapability.LEGACY,
    ):
        return ARAuraBackend.LEGACY
    return None


def aura_supported(identity: ARDeviceIdentity | None) -> bool:
    """Check whether the device exposes Aura."""

    return aura_backend(identity) is not None


def night_mode_supported(identity: ARDeviceIdentity | None) -> bool:
    """Check whether the device exposes Aura night mode."""

    return identity is not None and support_available_in(
        identity.support,
        ARSupportType.AURA_CAPABILITIES,
        ARAuraCapability.NIGHT_MODE,
    )


def zone_count(identity: ARDeviceIdentity | None) -> int | None:
    """Return the advertised Aura zone count, or None."""

    if identity is None:
        return None
    value = support_capability(
        identity.support,
        ARSupportType.AURA_CAPABILITIES,
        ARAuraCapability.ZONE,
    )
    return value if type(value) is int and value > 0 else None


__all__ = [
    "aura_backend",
    "aura_supported",
    "night_mode_supported",
    "zone_count",
]
