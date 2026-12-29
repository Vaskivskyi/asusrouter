"""Firmware action for AsusRouter."""

# Kept out of the package __init__ to avoid a circular import

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
import logging
from typing import TYPE_CHECKING, Any
from weakref import WeakKeyDictionary

from asusrouter.error import (
    AsusRouterConnectionError,
    AsusRouterError,
    AsusRouterTimeoutError,
)
from asusrouter.modules.action import ARAction
from asusrouter.modules.aimesh.source import ARAiMeshSourceUniversal
from asusrouter.modules.aimesh.topology import ARAiMeshTopology
from asusrouter.modules.common.command import ARActionMode, ARService
from asusrouter.modules.endpoint import AREndpoint, build_push_request
from asusrouter.modules.endpoint.hooks import ARHook
from asusrouter.modules.firmware.enums import (
    ARFirmwareCommand,
    ARFirmwareNoteState,
    ARFirmwareSyncState,
    ARFirmwareWebError,
    ARFirmwareWebFetch,
    ARFirmwareWebUpgrade,
)
from asusrouter.modules.firmware.note import (
    ARFirmwareNoteLine,
    parse_firmware_note,
    read_firmware_note,
)
from asusrouter.modules.firmware.source import (
    ARFirmwareSourceUniversal,
    ARFirmwareState,
)
from asusrouter.modules.firmware.support import (
    firmware_check_supported,
    firmware_install_all_supported,
    firmware_install_supported,
    firmware_node_note_supported,
    firmware_sync_supported,
)
from asusrouter.modules.nvram import async_expire_state
from asusrouter.modules.service.action import (
    ARServiceResult,
    async_run_service,
    read_service_result,
)
from asusrouter.modules.source import async_fetch_source
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_str
from asusrouter.tools.identifiers import MacAddress
from asusrouter.tools.poll import async_poll_until
from asusrouter.tools.readers import read_js_section
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity

_LOGGER = logging.getLogger(__name__)

# Raw keys of the node and the state of its release note
_KEY_MAC = "mac"
_KEY_MODEL = "frs_model_name"
_KEY_NOTE = "cfg_note"
_KEY_VERSION = "newfwver"

# Note polling, mirroring the web UI cadence. The delay lets the device
# drop the state of the previous note
_NOTE_DELAY = 2.0
_NOTE_INTERVAL = 1.0
_NOTE_ATTEMPTS = 60

# Check polling, mirroring the web UI cadence. The delay lets the device
# drop the result of the previous check
_POLL_DELAY = 5.0
_POLL_INTERVAL = 1.0
_POLL_ATTEMPTS = 60

# Start polling. The device can block for minutes while it stops its
# services, so a single read can take the whole request timeout
_START_INTERVAL = 2.0
_START_ATTEMPTS = 20

_SYNC_CHECKED = frozenset(
    {ARFirmwareSyncState.CHECKED, ARFirmwareSyncState.UP_TO_DATE}
)
_SYNC_DOWNLOADING = frozenset(
    {
        ARFirmwareSyncState.DOWNLOADED,
        ARFirmwareSyncState.DOWNLOADING,
        ARFirmwareSyncState.STARTED,
    }
)
_SYNC_FAILED = frozenset(
    {
        ARFirmwareSyncState.DOWNLOAD_ERROR,
        ARFirmwareSyncState.FW_ERROR,
        ARFirmwareSyncState.RETRIEVE_ERROR,
    }
)
_WEB_FAILED = frozenset(
    {ARFirmwareWebError.DOWNLOAD_ERROR, ARFirmwareWebError.FW_ERROR}
)
_WEB_INSTALLING = frozenset(
    {ARFirmwareWebUpgrade.ACTIVE, ARFirmwareWebUpgrade.DOWNLOADING}
)


@dataclass(eq=False, repr=False, kw_only=True)
class ARFirmwareAction(ARAction):
    """Check for a firmware update or install the offered one."""

    # Both installs reboot the devices they update
    command: ARFirmwareCommand

    def _key(self) -> tuple[Any, ...]:
        """Key by the command."""

        return (self.command,)


@dataclass(eq=False, repr=False, kw_only=True)
class ARFirmwareNodeInstallAction(ARAction):
    """Install the update of an AiMesh node, the only one in the group."""

    node: MacAddress

    def _key(self) -> tuple[Any, ...]:
        """Key by the node."""

        return (self.node,)


@dataclass(eq=False, repr=False, kw_only=True)
class ARFirmwareNoteAction(ARAction):
    """Get the release note of the update offered to an AiMesh node."""

    node: MacAddress

    def _key(self) -> tuple[Any, ...]:
        """Key by the node."""

        return (self.node,)


@dataclass
class ARFirmwareNoteResult(ARServiceResult):
    """The outcome of a release note request."""

    lines: tuple[ARFirmwareNoteLine, ...] = ()


# The device keeps a single note, so its requests run one at a time
_NOTE_LOCKS: WeakKeyDictionary[ARDeviceIdentity, asyncio.Lock] = (
    WeakKeyDictionary()
)


def _check_result(state: Any, *, sync: bool) -> bool | None:
    """Read the outcome of a check, None while it is running."""

    if not isinstance(state, ARFirmwareState):
        return None
    if sync:
        if state.sync.check in _SYNC_CHECKED:
            return True
        return False if state.sync.check in _SYNC_FAILED else None
    if state.web.fetch is not ARFirmwareWebFetch.INACTIVE:
        return None
    return state.web.error not in _WEB_FAILED


def _is_installing(state: ARFirmwareState) -> bool:
    """Check whether the device or its group already installs a firmware."""

    if state.web.upgrade in _WEB_INSTALLING:
        return True
    if state.sync.check is ARFirmwareSyncState.CHECKED:
        return state.sync.upgrade in _SYNC_DOWNLOADING
    return (
        state.sync.check is ARFirmwareSyncState.NONE
        and state.sync.upgrade is ARFirmwareSyncState.UPGRADING
    )


async def _async_node_offered(
    fetch_data_callback: ARCallbackType | None,
    node: MacAddress | None = None,
) -> bool:
    """Check whether any online node, or only the given one, has an update."""

    topology = await async_fetch_source(
        fetch_data_callback, ARAiMeshSourceUniversal
    )
    if not isinstance(topology, ARAiMeshTopology):
        return False
    if node is not None:
        return topology.is_only_update(node)
    return any(
        device.online and device.firmware_update
        for device in topology.nodes.values()
    )


async def _async_send_group(
    callback: ARCallbackType,
    action_mode: ARActionMode,
    fetch_raw_callback: ARCallbackType | None,
    payload: dict[str, Any] | None = None,
) -> ARServiceResult:
    """Send a command for the AiMesh group or one of its nodes."""

    # Post raw when possible, so a failed post reads as a failure
    poster = fetch_raw_callback or callback
    response = await poster(
        endpoint=AREndpoint.PUSH_DATA,
        request=build_push_request(action_mode, payload),
    )
    # The device accepts a group command with an empty reply
    if response == "":
        return ARServiceResult(success=True)
    return read_service_result(response)


async def _async_check(
    callback: ARCallbackType,
    fetch_data_callback: ARCallbackType | None,
    fetch_raw_callback: ARCallbackType | None,
    *,
    sync: bool,
) -> ARServiceResult:
    """Look for an update and wait for the outcome."""

    if sync:
        result = await _async_send_group(
            callback, ARActionMode.FIRMWARE_CHECK, fetch_raw_callback
        )
    else:
        result = await async_run_service(
            callback,
            ARService.FIRMWARE_WEB_UPDATE_CHECK,
            fetch_raw_callback=fetch_raw_callback,
        )
    if not result.success:
        return result

    async def probe(**kwargs: Any) -> bool | None:
        state = await async_fetch_source(
            fetch_data_callback, ARFirmwareSourceUniversal
        )
        return _check_result(state, sync=sync)

    await asyncio.sleep(_POLL_DELAY)
    outcome = await async_poll_until(
        probe,
        lambda checked: checked is not None,
        interval=_POLL_INTERVAL,
        attempts=_POLL_ATTEMPTS,
    )
    if not outcome:
        _LOGGER.debug(
            "CHECK failed: %s",
            "no result in time" if outcome is None else "device error",
        )
    return ARServiceResult(success=bool(outcome))


async def _async_confirm_start(
    fetch_data_callback: ARCallbackType | None,
) -> bool:
    """Wait until the device reports a running installation."""

    async def probe(**kwargs: Any) -> bool:
        try:
            state = await async_fetch_source(
                fetch_data_callback, ARFirmwareSourceUniversal
            )
        except AsusRouterError:
            return False
        return isinstance(state, ARFirmwareState) and _is_installing(state)

    return bool(
        await async_poll_until(
            probe,
            bool,
            interval=_START_INTERVAL,
            attempts=_START_ATTEMPTS,
        )
    )


async def _async_send_install(
    callback: ARCallbackType,
    fetch_raw_callback: ARCallbackType | None,
    *,
    group: bool,
) -> ARServiceResult:
    """Send the install command."""

    if group:
        return await _async_send_group(
            callback, ARActionMode.FIRMWARE_UPGRADE, fetch_raw_callback
        )
    # These services never touch the other AiMesh devices
    return await async_run_service(
        callback,
        (
            ARService.FIRMWARE_UPGRADE_STOP,
            ARService.FIRMWARE_WEB_UPGRADE_START,
        ),
        fetch_raw_callback=fetch_raw_callback,
    )


async def _async_install(
    callback: ARCallbackType,
    fetch_data_callback: ARCallbackType | None,
    fetch_raw_callback: ARCallbackType | None,
    *,
    group: bool,
    node: MacAddress | None = None,
) -> ARServiceResult:
    """Start the installation of the offered update."""

    state = await async_fetch_source(
        fetch_data_callback, ARFirmwareSourceUniversal
    )
    if not isinstance(state, ARFirmwareState) or _is_installing(state):
        _LOGGER.debug("Install rejected: state unknown or already installing")
        return ARServiceResult(success=False)

    if node is not None:
        # The group command takes no target
        offered = not state.web.state and await _async_node_offered(
            fetch_data_callback, node
        )
    else:
        # The group can have an update for the nodes only
        offered = state.web.state or (
            group and await _async_node_offered(fetch_data_callback)
        )
    if not offered:
        _LOGGER.debug("Install rejected: no update offered")
        return ARServiceResult(success=False)

    # The reply comes only after the services ran, so it can be lost while the
    # installation runs. It also reports success for a skipped command
    try:
        result = await _async_send_install(
            callback, fetch_raw_callback, group=group
        )
    except (AsusRouterConnectionError, AsusRouterTimeoutError) as ex:
        _LOGGER.debug("No reply to the install command: %s", ex)
        if not await _async_confirm_start(fetch_data_callback):
            raise
        return ARServiceResult(success=True)

    if result.success and not await _async_confirm_start(fetch_data_callback):
        _LOGGER.debug("Install failed: the device did not start it")
        return ARServiceResult(success=False)
    return result


# Command -> check of the device support
_SUPPORT: dict[
    ARFirmwareCommand, Callable[[ARDeviceIdentity | None], bool]
] = {
    ARFirmwareCommand.CHECK: firmware_check_supported,
    ARFirmwareCommand.INSTALL: firmware_install_supported,
    ARFirmwareCommand.INSTALL_ALL: firmware_install_all_supported,
}


async def run_action(
    callback: ARCallbackType,
    action: ARFirmwareAction,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    fetch_raw_callback: ARCallbackType | None = None,
    expire_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Run the firmware command."""

    identity: ARDeviceIdentity | None = kwargs.get("identity")

    supported = _SUPPORT.get(action.command)
    if supported is None or not supported(identity):
        _LOGGER.debug("%s is not supported by the device", action.command)
        return ARServiceResult(success=False)

    if action.command is ARFirmwareCommand.CHECK:
        result = await _async_check(
            callback,
            fetch_data_callback,
            fetch_raw_callback,
            sync=firmware_sync_supported(identity),
        )
    else:
        result = await _async_install(
            callback,
            fetch_data_callback,
            fetch_raw_callback,
            group=action.command is ARFirmwareCommand.INSTALL_ALL,
        )
    if result.success:
        await async_expire_state(expire_callback, ARFirmwareSourceUniversal)
    return result


async def run_node_install_action(
    callback: ARCallbackType,
    action: ARFirmwareNodeInstallAction,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    fetch_raw_callback: ARCallbackType | None = None,
    expire_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Install the update of the node."""

    if not firmware_install_all_supported(kwargs.get("identity")):
        _LOGGER.debug("The update of a node needs the AiMesh router")
        return ARServiceResult(success=False)

    result = await _async_install(
        callback,
        fetch_data_callback,
        fetch_raw_callback,
        group=True,
        node=action.node,
    )
    if result.success:
        await async_expire_state(expire_callback, ARFirmwareSourceUniversal)
    return result


def _read_note_request(data: Any, mac: MacAddress) -> dict[str, str] | None:
    """Read what the device needs to find the release note of the node."""

    nodes = read_js_section(data, ARHook.CFG_CLIENTLIST)
    for node in nodes if isinstance(nodes, list) else ():
        if MacAddress.from_value_safe(node.get(_KEY_MAC)) != mac:
            continue
        model = raw_to_str(node.get(_KEY_MODEL))
        version = raw_to_str(node.get(_KEY_VERSION))
        if model and version:
            return {"model": model, "version": version}
    return None


async def _async_get_note(
    callback: ARCallbackType,
    fetch_raw_callback: ARCallbackType,
    node: MacAddress,
) -> ARFirmwareNoteResult:
    """Let the device download the release note of the node and read it."""

    request = _read_note_request(
        await callback(endpoint=AREndpoint.FETCH_ONBOARDING), node
    )
    if request is None:
        _LOGGER.debug("No release note: no update offered to the node")
        return ARFirmwareNoteResult(success=False)

    sent = await _async_send_group(
        callback,
        ARActionMode.FIRMWARE_RELEASE_NOTE,
        fetch_raw_callback,
        request,
    )
    if not sent.success:
        return ARFirmwareNoteResult(success=False)

    async def probe(**kwargs: Any) -> ARFirmwareNoteState:
        data = await callback(endpoint=AREndpoint.FETCH_ONBOARDING)
        return ARFirmwareNoteState.from_value(
            data.get(_KEY_NOTE) if isinstance(data, dict) else None
        )

    await asyncio.sleep(_NOTE_DELAY)
    state = await async_poll_until(
        probe,
        lambda state: (
            state
            not in (
                ARFirmwareNoteState.DOWNLOADING,
                ARFirmwareNoteState.UNKNOWN,
            )
        ),
        interval=_NOTE_INTERVAL,
        attempts=_NOTE_ATTEMPTS,
    )
    if state is not ARFirmwareNoteState.READY:
        _LOGGER.debug("No release note: %s", state)
        return ARFirmwareNoteResult(success=False)

    content = raw_to_str(
        await fetch_raw_callback(AREndpoint.FETCH_FIRMWARE_UPDATE_NOTE_AIMESH)
    )
    lines = parse_firmware_note(read_firmware_note(content or ""))
    return ARFirmwareNoteResult(success=bool(lines), lines=lines)


async def run_note_action(
    callback: ARCallbackType,
    action: ARFirmwareNoteAction,
    *,
    fetch_raw_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARFirmwareNoteResult:
    """Get the release note of the node."""

    identity: ARDeviceIdentity | None = kwargs.get("identity")

    if (
        identity is None
        or fetch_raw_callback is None
        or not firmware_node_note_supported(identity)
    ):
        _LOGGER.debug("The release note of a node needs the AiMesh router")
        return ARFirmwareNoteResult(success=False)

    async with _NOTE_LOCKS.setdefault(identity, asyncio.Lock()):
        return await _async_get_note(callback, fetch_raw_callback, action.node)


ARCallReg.register_action(ARFirmwareAction, run_action=run_action)
ARCallReg.register_action(
    ARFirmwareNodeInstallAction, run_action=run_node_install_action
)
ARCallReg.register_action(ARFirmwareNoteAction, run_action=run_note_action)


__all__ = [
    "ARFirmwareAction",
    "ARFirmwareNodeInstallAction",
    "ARFirmwareNoteAction",
    "ARFirmwareNoteResult",
    "run_action",
    "run_node_install_action",
    "run_note_action",
]
