"""Aura schemes of a device."""

from __future__ import annotations

from typing import TYPE_CHECKING

from asusrouter.modules.aura import ledg, legacy
from asusrouter.modules.aura.enums import (
    AURA_COLOR_SCHEMES,
    ARAuraBackend,
    ARAuraScheme,
)
from asusrouter.modules.aura.support import aura_backend

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity


def aura_schemes(
    identity: ARDeviceIdentity | None,
) -> tuple[ARAuraScheme, ...]:
    """Get the schemes the device can be set to, none without Aura."""

    backend = aura_backend(identity)
    if backend is ARAuraBackend.LEGACY:
        return legacy.schemes(identity)
    if backend is ARAuraBackend.LEDG:
        return ledg.SCHEMES
    return ()


def aura_color_schemes(
    identity: ARDeviceIdentity | None,
) -> tuple[ARAuraScheme, ...]:
    """Get the schemes of the device that show a color."""

    colored = (
        legacy.COLOR_SCHEMES
        if aura_backend(identity) is ARAuraBackend.LEGACY
        else AURA_COLOR_SCHEMES
    )
    return tuple(
        scheme for scheme in aura_schemes(identity) if scheme in colored
    )


__all__ = [
    "aura_color_schemes",
    "aura_schemes",
]
