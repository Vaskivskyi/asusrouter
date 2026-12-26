"""Firmware data source for AsusRouter."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Any

from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.firmware.enums import (
    ARFirmwareSyncState,
    ARFirmwareWebError,
    ARFirmwareWebFetch,
    ARFirmwareWebNotify,
    ARFirmwareWebUpgrade,
)
from asusrouter.modules.firmware.note import (
    ARFirmwareNoteLine,
    parse_firmware_note,
    read_firmware_note,
)
from asusrouter.modules.firmware.version import ARFirmware, is_newer
from asusrouter.modules.source import ARDataSource
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_int, raw_to_str
from asusrouter.tools.readers import read_table
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity

__all__ = [
    "ARFirmwareSignature",
    "ARFirmwareSource",
    "ARFirmwareSourceUniversal",
    "ARFirmwareState",
    "ARFirmwareSync",
    "ARFirmwareWeb",
    "fetch_state",
    "translate_state",
]


@dataclass
class ARFirmwareSignature:
    """DPI (bwdpi) signature update state (`sig_*`)."""

    version: str | None = None
    update: int | None = None
    upgrade: int | None = None
    error: int | None = None
    flag: int | None = None


@dataclass
class ARFirmwareSync:
    """AiMesh config-sync firmware state (`cfg_*`)."""

    check: ARFirmwareSyncState = ARFirmwareSyncState.UNKNOWN
    upgrade: ARFirmwareSyncState = ARFirmwareSyncState.UNKNOWN


@dataclass
class ARFirmwareWeb:
    """Firmware web-update state (`webs_state_*`)."""

    fetch: ARFirmwareWebFetch = ARFirmwareWebFetch.UNKNOWN
    upgrade: ARFirmwareWebUpgrade = ARFirmwareWebUpgrade.UNKNOWN
    error: ARFirmwareWebError = ARFirmwareWebError.UNKNOWN
    notify: ARFirmwareWebNotify = ARFirmwareWebNotify.UNKNOWN
    level: int | None = None
    available: ARFirmware | None = None
    available_beta: ARFirmware | None = None
    required: ARFirmware | None = None
    state: bool = False
    state_beta: bool = False
    release_note: str | None = None

    @property
    def release_note_lines(self) -> tuple[ARFirmwareNoteLine, ...]:
        """Release note with its headings and points told apart."""

        return parse_firmware_note(self.release_note)


@dataclass
class ARFirmwareState:
    """The firmware state of the router."""

    current: ARFirmware | None = None
    web: ARFirmwareWeb = field(default_factory=ARFirmwareWeb)
    signature: ARFirmwareSignature = field(default_factory=ARFirmwareSignature)
    sync: ARFirmwareSync = field(default_factory=ARFirmwareSync)

    @property
    def latest(self) -> ARFirmware | None:
        """Latest stable firmware, the installed one when up to date."""

        return self.web.available or self.current

    @property
    def latest_beta(self) -> ARFirmware | None:
        """Latest beta firmware, the installed one when up to date."""

        return self.web.available_beta or self.current


class ARFirmwareSource(ARDataSource):
    """Firmware data source for the connected router."""


# Universal instance - preferred
ARFirmwareSourceUniversal: ARFirmwareSource = ARFirmwareSource()


# Available firmware keys (stable, beta, required)
_INFO = "webs_state_info"
_INFO_BETA = "webs_state_info_beta"
_INFO_REQUIRED = "webs_state_REQinfo"

# Update signal of the device and the values that offer an update
_NOTIFY = "webs_state_flag"
_NOTIFY_OFFERED = frozenset(
    {ARFirmwareWebNotify.AVAILABLE, ARFirmwareWebNotify.FORCE}
)


# Module organisation, not a data structure. No mixin
class _FetchKey(Enum):
    """Keys `fetch_state` hands to `translate_state`."""

    AVAILABLE = "available"
    NOTE = "note"
    UPDATE = "update"


# Raw key -> ARFirmwareWeb field
_WEB: tuple[tuple[str, str, Callable[[Any], Any]], ...] = (
    ("webs_state_error", "error", ARFirmwareWebError.from_value),
    (_NOTIFY, "notify", ARFirmwareWebNotify.from_value),
    ("webs_state_level", "level", raw_to_int),
    ("webs_state_update", "fetch", ARFirmwareWebFetch.from_value),
    ("webs_state_upgrade", "upgrade", ARFirmwareWebUpgrade.from_value),
)

# Raw key -> ARFirmwareSignature field
_SIGNATURE: tuple[tuple[str, str, Callable[[Any], Any]], ...] = (
    ("sig_state_error", "error", raw_to_int),
    ("sig_state_flag", "flag", raw_to_int),
    ("sig_state_update", "update", raw_to_int),
    ("sig_state_upgrade", "upgrade", raw_to_int),
    ("sig_ver", "version", raw_to_str),
)

# Raw key -> ARFirmwareSync field
_SYNC: tuple[tuple[str, str, Callable[[Any], Any]], ...] = (
    ("cfg_check", "check", ARFirmwareSyncState.from_value),
    ("cfg_upgrade", "upgrade", ARFirmwareSyncState.from_value),
)

# Release-note endpoints, tried in order until one returns a note
_NOTE_ENDPOINTS: tuple[AREndpoint, ...] = (
    AREndpoint.FETCH_FIRMWARE_UPDATE_NOTE,
    AREndpoint.FETCH_FIRMWARE_UPDATE_NOTE_AIMESH,
)


def _available(raw: Any) -> ARFirmware | None:
    """Parse an available-firmware string, or None when unparsable."""

    firmware = ARFirmware.from_string(raw)
    return firmware if firmware.major is not None else None


def _offered(
    update: dict[str, Any],
    current: ARFirmware | None,
    available: ARFirmware | None,
) -> bool:
    """Whether the device offers the available firmware as an update."""

    # The web panel shows an update only on the device's own signal
    notify = ARFirmwareWebNotify.from_value(update.get(_NOTIFY))
    return notify in _NOTIFY_OFFERED and is_newer(current, available)


async def _fetch_note(fetch_raw_callback: ARCallbackType) -> str | None:
    """Fetch the release note from the first endpoint that returns one."""

    for endpoint in _NOTE_ENDPOINTS:
        content = raw_to_str(await fetch_raw_callback(endpoint))
        if not content:
            continue
        note = read_firmware_note(content)
        if note:
            return note
    return None


async def fetch_state(
    callback: ARCallbackType,
    source: ARFirmwareSource,
    *,
    identity: ARDeviceIdentity,
    fetch_raw_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> dict[_FetchKey, Any]:
    """Fetch the firmware state and release note when available."""

    update = await callback(endpoint=AREndpoint.FETCH_FIRMWARE_UPDATE)
    if not isinstance(update, dict):
        update = {}

    note: str | None = None
    current = identity.firmware
    available = _available(update.get(_INFO))
    if fetch_raw_callback is not None and _offered(update, current, available):
        note = await _fetch_note(fetch_raw_callback)

    return {
        _FetchKey.UPDATE: update,
        _FetchKey.NOTE: note,
        _FetchKey.AVAILABLE: available,
    }


def translate_state(
    data: Any,
    *,
    identity: ARDeviceIdentity,
    **kwargs: Any,
) -> ARFirmwareState:
    """Translate the fetched firmware state into an `ARFirmwareState`."""

    if not isinstance(data, dict):
        return ARFirmwareState()

    update: dict[str, Any] = data.get(_FetchKey.UPDATE) or {}
    current = identity.firmware

    # Reuse the available firmware parsed by `fetch_state` when present
    available = data.get(_FetchKey.AVAILABLE)
    if available is None:
        available = _available(update.get(_INFO))
    available_beta = _available(update.get(_INFO_BETA))
    state = _offered(update, current, available)
    # A reported beta can be older than the installed firmware
    state_beta = is_newer(current, available_beta)

    web = ARFirmwareWeb(
        **read_table(update, _WEB),
        available=available if state else None,
        available_beta=available_beta if state_beta else None,
        required=_available(update.get(_INFO_REQUIRED)),
        state=state,
        state_beta=state_beta,
        release_note=data.get(_FetchKey.NOTE),
    )
    signature = ARFirmwareSignature(**read_table(update, _SIGNATURE))
    sync = ARFirmwareSync(**read_table(update, _SYNC))

    return ARFirmwareState(
        current=current, web=web, signature=signature, sync=sync
    )


ARCallReg.register_source(
    ARFirmwareSource, fetch_state=fetch_state, translate_state=translate_state
)
