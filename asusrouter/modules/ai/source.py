"""AI board data source for AsusRouter."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from asusrouter.modules.ai.enums import ARAIBoardAppType
from asusrouter.modules.ai.models import ARAIBoardApp, ARAIBoardState
from asusrouter.modules.ai.support import ai_board_supported
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.nvram import ARNvramType, async_fetch_values
from asusrouter.modules.source import ARDataSource
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_int, raw_to_str
from asusrouter.tools.identifiers import IpAddress, MacAddress
from asusrouter.tools.types import ARCallbackType
from asusrouter.tools.units import UnitOfData, read_data

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity


class ARAIBoardSource(ARDataSource):
    """AsusRouter AI board data source."""


# Universal instance - preferred
ARAIBoardSourceUniversal: ARAIBoardSource = ARAIBoardSource()

# Parts of the version, only all of them together are valid
_FIRMWARE = (
    ARNvramType.AI_BOARD_FIRMWARE,
    ARNvramType.AI_BOARD_FIRMWARE_BUILD,
    ARNvramType.AI_BOARD_FIRMWARE_NUMBER,
    ARNvramType.AI_BOARD_FIRMWARE_HASH,
    ARNvramType.AI_BOARD_SDK_NUMBER,
    ARNvramType.AI_BOARD_SDK_HASH,
)

AI_BOARD_REQUEST: tuple[ARNvramType, ...] = (
    *_FIRMWARE,
    ARNvramType.AI_APP_STATUS,
    ARNvramType.AI_BOARD_FIRMWARE_AVAILABLE,
    ARNvramType.AI_BOARD_FIRMWARE_FLAG,
    ARNvramType.AI_BOARD_HARDWARE,
    ARNvramType.AI_BOARD_IP,
    ARNvramType.AI_BOARD_MAC,
    ARNvramType.AI_BOARD_MEMORY_FREE,
    ARNvramType.AI_BOARD_MEMORY_TOTAL,
    ARNvramType.AI_BOARD_STATUS,
    ARNvramType.AI_ERROR_CODE,
    ARNvramType.AI_PROGRESS,
    ARNvramType.AI_STATUS,
    ARNvramType.AI_STEP,
    ARNvramType.AI_STEPS,
)

_STATUS_ONLINE = "success"

# Progress values the web panel takes as ended
_INSTALL_FAILED = "failed"
# The board writes the firmware in steps, each one counts up to 100 %
_INSTALL_WRITING = "PROGRESS"
_INSTALL_ENDED = ("DOCKER_DONE", "DONE", _INSTALL_FAILED)
# A refused signature keeps its progress value and only sets the code
_INSTALL_ERROR = 400

# Flag values the web panel shows an update for
_FIRMWARE_FLAGS = (1, 2)
# The version comes as `3_0_0_2_102_171-...` instead of `3.0.0.2.102_171-...`
_FIRMWARE_DOTS = 4

_KEY_NAME = "name"
_KEY_IMAGE = "repo"
_KEY_STATUS = "status"
_KEY_TAG = "tag"
# Docker reports `Up 5 weeks` only for a running container
_STATUS_RUNNING = "up"

_kib_to_bytes = read_data(UnitOfData.KIBIBYTE)


async def fetch_state(
    callback: ARCallbackType,
    source: ARAIBoardSource,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    identity: ARDeviceIdentity | None = None,
    **kwargs: Any,
) -> dict[Any, Any]:
    """Fetch the last known state and the apps of the board."""

    if not ai_board_supported(identity):
        return {}

    values, apps = await asyncio.gather(
        async_fetch_values(fetch_data_callback, AI_BOARD_REQUEST),
        callback(endpoint=AREndpoint.FETCH_AI_BOARD_APPS),
    )
    return {**values, AREndpoint.FETCH_AI_BOARD_APPS: apps}


def _read_firmware(data: dict[Any, Any]) -> str | None:
    """Read the installed version, in the format of the web panel."""

    # `ai_board_cur_version` keeps the old version after an update
    parts = [raw_to_str(data.get(key)) for key in _FIRMWARE]
    if not all(parts):
        return None
    version, build, number, commit, sdk_number, sdk_commit = parts
    return f"{version}.{build}_{number}-g{commit}_{sdk_number}-g{sdk_commit}"


def _read_progress(data: dict[Any, Any]) -> int | None:
    """Read the progress of all steps of a firmware installation."""

    steps = raw_to_int(data.get(ARNvramType.AI_STEPS))
    step = raw_to_int(data.get(ARNvramType.AI_STEP))
    if (
        raw_to_str(data.get(ARNvramType.AI_STATUS)) != _INSTALL_WRITING
        or not steps
        or not step
    ):
        return None

    percent = raw_to_int(data.get(ARNvramType.AI_PROGRESS)) or 0
    return min(((step - 1) * 100 + percent) // steps, 100)


def _read_firmware_available(data: dict[Any, Any]) -> str | None:
    """Read the version of a newer firmware."""

    flag = raw_to_int(data.get(ARNvramType.AI_BOARD_FIRMWARE_FLAG))
    version = raw_to_str(data.get(ARNvramType.AI_BOARD_FIRMWARE_AVAILABLE))
    if flag not in _FIRMWARE_FLAGS or not version:
        return None
    return version.replace("_", ".", _FIRMWARE_DOTS)


def _is_running(status: str | None) -> bool:
    """Check whether the progress value is of a running installation."""

    return status is not None and status not in _INSTALL_ENDED


def _is_failed(data: dict[Any, Any]) -> bool:
    """Check whether the last installation of a firmware failed."""

    status = raw_to_str(data.get(ARNvramType.AI_STATUS))
    code = raw_to_int(data.get(ARNvramType.AI_ERROR_CODE)) or 0
    return status == _INSTALL_FAILED or (
        _is_running(status) and code >= _INSTALL_ERROR
    )


def _read_apps(data: Any) -> tuple[ARAIBoardApp, ...]:
    """Read the containers of the board."""

    if not isinstance(data, list):
        return ()

    return tuple(
        ARAIBoardApp(
            name=name,
            type=ARAIBoardAppType.from_value(name),
            image=raw_to_str(item.get(_KEY_IMAGE)),
            tag=raw_to_str(item.get(_KEY_TAG)),
            running=str(item.get(_KEY_STATUS))
            .lower()
            .startswith(_STATUS_RUNNING),
        )
        for item in data
        if isinstance(item, dict) and (name := raw_to_str(item.get(_KEY_NAME)))
    )


def translate_state(data: Any, **kwargs: Any) -> ARAIBoardState:
    """Translate raw AI board data into the state."""

    if not isinstance(data, dict):
        return ARAIBoardState()

    status = raw_to_str(data.get(ARNvramType.AI_BOARD_STATUS))
    failed = _is_failed(data)
    return ARAIBoardState(
        online=status == _STATUS_ONLINE if status else None,
        ip=IpAddress.from_value_safe(data.get(ARNvramType.AI_BOARD_IP)),
        mac=MacAddress.from_value_safe(data.get(ARNvramType.AI_BOARD_MAC)),
        hardware=raw_to_str(data.get(ARNvramType.AI_BOARD_HARDWARE)),
        firmware=_read_firmware(data),
        firmware_available=_read_firmware_available(data),
        installing=_is_running(raw_to_str(data.get(ARNvramType.AI_APP_STATUS)))
        or (
            _is_running(raw_to_str(data.get(ARNvramType.AI_STATUS)))
            and not failed
        ),
        install_progress=_read_progress(data),
        install_failed=failed,
        memory_free=_kib_to_bytes(data.get(ARNvramType.AI_BOARD_MEMORY_FREE)),
        memory_total=_kib_to_bytes(
            data.get(ARNvramType.AI_BOARD_MEMORY_TOTAL)
        ),
        apps=_read_apps(data.get(AREndpoint.FETCH_AI_BOARD_APPS)),
    )


ARCallReg.register_source(
    ARAIBoardSource,
    fetch_state=fetch_state,
    translate_state=translate_state,
)


__all__ = [
    "AI_BOARD_REQUEST",
    "ARAIBoardSource",
    "ARAIBoardSourceUniversal",
    "fetch_state",
    "translate_state",
]
