"""Firmware module for AsusRouter."""

from __future__ import annotations

from asusrouter.modules.firmware.enums import (
    AR_FW_MERLIN_LIKE,
    ARFirmwareCapability,
    ARFirmwareCommand,
    ARFirmwareNoteState,
    ARFirmwareSyncState,
    ARFirmwareType,
    ARFirmwareUI,
    ARFirmwareWebError,
    ARFirmwareWebFetch,
    ARFirmwareWebNotify,
    ARFirmwareWebUpgrade,
)
from asusrouter.modules.firmware.note import (
    ARFirmwareNoteLine,
    ARFirmwareNoteType,
)
from asusrouter.modules.firmware.source import (
    ARFirmwareSignature,
    ARFirmwareSource,
    ARFirmwareSourceUniversal,
    ARFirmwareState,
    ARFirmwareSync,
    ARFirmwareWeb,
    fetch_state,
    translate_state,
)
from asusrouter.modules.firmware.version import AR_FW_388, ARFirmware, is_newer

__all__ = [
    "AR_FW_388",
    "AR_FW_MERLIN_LIKE",
    "ARFirmware",
    "ARFirmwareCapability",
    "ARFirmwareCommand",
    "ARFirmwareNoteLine",
    "ARFirmwareNoteState",
    "ARFirmwareNoteType",
    "ARFirmwareSignature",
    "ARFirmwareSource",
    "ARFirmwareSourceUniversal",
    "ARFirmwareState",
    "ARFirmwareSync",
    "ARFirmwareSyncState",
    "ARFirmwareType",
    "ARFirmwareUI",
    "ARFirmwareWeb",
    "ARFirmwareWebError",
    "ARFirmwareWebFetch",
    "ARFirmwareWebNotify",
    "ARFirmwareWebUpgrade",
    "fetch_state",
    "is_newer",
    "translate_state",
]
