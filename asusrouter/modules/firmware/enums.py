"""Firmware enums for AsusRouter."""

from __future__ import annotations

from enum import IntEnum, StrEnum

from asusrouter.const import UNKNOWN_MEMBER, UNKNOWN_MEMBER_STR
from asusrouter.tools.enum import FromIntMixin, FromStrMixin


class ARFirmwareCapability(FromStrMixin, StrEnum):
    """Firmware capabilities advertised. Acts as a database."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    AUTO_UPGRADE = "auto_upgrade"
    BETA = "beta"  # beta FW upgrade
    LIVE_UPDATE = "live_update"  # online FW fetch
    MANUAL_UPLOAD = "manual_upload"
    REVERT = "revert"  # rollback to the previous FW
    SYNC = "sync"  # FW update of the whole AiMesh group


class ARFirmwareCommand(FromStrMixin, StrEnum):
    """What a firmware action does."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    CHECK = "check"
    INSTALL = "install"  # this device only
    INSTALL_ALL = "install_all"  # the whole AiMesh group


class ARFirmwareNoteState(FromIntMixin, IntEnum):
    """Release note download of an AiMesh node (`cfg_note`)."""

    UNKNOWN = UNKNOWN_MEMBER

    DOWNLOADING = 0
    READY = 1
    REQUEST_ERROR = 2
    DOWNLOAD_ERROR = 3


class ARFirmwareSyncState(FromIntMixin, IntEnum):
    """AiMesh group firmware state (`cfg_check`, `cfg_upgrade`)."""

    UNKNOWN = UNKNOWN_MEMBER

    NONE = 0
    STARTED = 1
    RETRIEVE_ERROR = 2
    DOWNLOAD_ERROR = 3
    FW_ERROR = 4
    CHECKING = 5
    DOWNLOADING = 6
    CHECKED = 7
    DOWNLOADED = 8
    UP_TO_DATE = 9
    UPGRADING = 10


class ARFirmwareType(FromStrMixin, StrEnum):
    """Firmware types."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    GNUTON = "gnuton"
    MERLIN = "merlin"
    STOCK = "stock"


class ARFirmwareUI(FromStrMixin, StrEnum):
    """Custom UI build of the firmware (`_rog` / `_tuf` extendno suffix)."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    ROG = "rog"
    TUF = "tuf"


class ARFirmwareWebError(FromIntMixin, IntEnum):
    """Firmware update error (`webs_state_error`)."""

    UNKNOWN = UNKNOWN_MEMBER

    DOWNLOAD_ERROR = 1
    FW_ERROR = 3
    NONE = 0
    SPACE_ERROR = 2


class ARFirmwareWebFetch(FromIntMixin, IntEnum):
    """Firmware update-info fetch state (`webs_state_update`)."""

    UNKNOWN = UNKNOWN_MEMBER

    ACTIVE = 0
    INACTIVE = 1


class ARFirmwareWebNotify(FromIntMixin, IntEnum):
    """Router firmware update signal (`webs_state_flag`)."""

    UNKNOWN = UNKNOWN_MEMBER

    AVAILABLE = 1  # New firmware available
    DONT = 0  # No update / don't upgrade
    FORCE = 2  # Force upgrade


class ARFirmwareWebUpgrade(FromIntMixin, IntEnum):
    """Firmware upgrade (install) state (`webs_state_upgrade`)."""

    UNKNOWN = UNKNOWN_MEMBER

    ACTIVE = 2
    DOWNLOADING = 0
    FINISHED = 1
    INACTIVE = -1


AR_FW_MERLIN_LIKE: frozenset[ARFirmwareType] = frozenset(
    {ARFirmwareType.MERLIN, ARFirmwareType.GNUTON}
)


__all__ = [
    "AR_FW_MERLIN_LIKE",
    "ARFirmwareCapability",
    "ARFirmwareCommand",
    "ARFirmwareSyncState",
    "ARFirmwareType",
    "ARFirmwareUI",
    "ARFirmwareWebError",
    "ARFirmwareWebFetch",
    "ARFirmwareWebNotify",
    "ARFirmwareWebUpgrade",
]
