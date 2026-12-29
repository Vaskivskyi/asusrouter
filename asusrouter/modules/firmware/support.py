"""Firmware device-support helpers for AsusRouter."""

from __future__ import annotations

from typing import TYPE_CHECKING

from asusrouter.modules.aimesh.enums import ARAiMeshCapability
from asusrouter.modules.firmware.enums import (
    ARFirmwareCapability,
    ARFirmwareType,
)
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.support.helpers import support_capability

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity


def _has_capability(
    identity: ARDeviceIdentity | None, capability: ARFirmwareCapability
) -> bool:
    """Check whether the device advertises the firmware capability."""

    return identity is not None and bool(
        support_capability(
            identity.support, ARSupportType.FIRMWARE_CAPABILITIES, capability
        )
    )


def _is_mesh_router(identity: ARDeviceIdentity) -> bool:
    """Check whether the device is the router of an AiMesh."""

    return bool(
        support_capability(
            identity.support,
            ARSupportType.AIMESH_CAPABILITIES,
            ARAiMeshCapability.ROUTER,
        )
    )


def firmware_check_supported(identity: ARDeviceIdentity | None) -> bool:
    """Check whether the device can look for a firmware update."""

    return _has_capability(identity, ARFirmwareCapability.LIVE_UPDATE)


def firmware_install_all_supported(identity: ARDeviceIdentity | None) -> bool:
    """Check whether the device can update its whole AiMesh group."""

    return (
        identity is not None
        and firmware_install_supported(identity)
        and firmware_sync_supported(identity)
        and _is_mesh_router(identity)
    )


def firmware_install_supported(identity: ARDeviceIdentity | None) -> bool:
    """Check whether the device can update its own firmware."""

    # Merlin-like firmware can only be updated by a manual upload
    return (
        identity is not None
        and identity.firmware.firmware_type is ARFirmwareType.STOCK
        and firmware_check_supported(identity)
    )


def firmware_node_note_supported(identity: ARDeviceIdentity | None) -> bool:
    """Check whether the device can get the release notes of its nodes."""

    return identity is not None and _is_mesh_router(identity)


def firmware_sync_supported(identity: ARDeviceIdentity | None) -> bool:
    """Check whether the device updates its firmware as an AiMesh group."""

    return _has_capability(identity, ARFirmwareCapability.SYNC)


__all__ = [
    "firmware_check_supported",
    "firmware_install_all_supported",
    "firmware_install_supported",
    "firmware_node_note_supported",
    "firmware_sync_supported",
]
