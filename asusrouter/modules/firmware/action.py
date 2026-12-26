"""Firmware action for AsusRouter."""

# Kept out of the package __init__ to avoid a circular import

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
import logging
from typing import TYPE_CHECKING, Any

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
from asusrouter.modules.firmware.enums import (
    ARFirmwareCommand,
    ARFirmwareSyncState,
    ARFirmwareWebError,
    ARFirmwareWebFetch,
    ARFirmwareWebUpgrade,
)
from asusrouter.modules.firmware.source import (
    ARFirmwareSourceUniversal,
    ARFirmwareState,
)
from asusrouter.modules.firmware.support import (
    firmware_check_supported,
    firmware_install_all_supported,
    firmware_install_supported,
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
from asusrouter.tools.poll import async_poll_until
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity

_LOGGER = logging.getLogger(__name__)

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
) -> bool:
    """Check whether any online AiMesh node has an update."""

    topology = await async_fetch_source(
        fetch_data_callback, ARAiMeshSourceUniversal
    )
    return isinstance(topology, ARAiMeshTopology) and any(
        node.online and node.firmware_update
        for node in topology.nodes.values()
    )


async def _async_send_group(
    callback: ARCallbackType,
    action_mode: ARActionMode,
    fetch_raw_callback: ARCallbackType | None,
) -> ARServiceResult:
    """Send a command for the whole AiMesh group."""

    # Post raw when possible, so a failed post reads as a failure
    poster = fetch_raw_callback or callback
    response = await poster(
        endpoint=AREndpoint.PUSH_DATA,
        request=build_push_request(action_mode, {}),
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
) -> ARServiceResult:
    """Start the installation of the offered update."""

    state = await async_fetch_source(
        fetch_data_callback, ARFirmwareSourceUniversal
    )
    if not isinstance(state, ARFirmwareState) or _is_installing(state):
        _LOGGER.debug("Install rejected: state unknown or already installing")
        return ARServiceResult(success=False)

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


ARCallReg.register_action(ARFirmwareAction, run_action=run_action)


__all__ = [
    "ARFirmwareAction",
    "run_action",
]
