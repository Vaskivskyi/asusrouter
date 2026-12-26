"""Tests for the firmware action."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.const import AR_CALL_RUN_ACTION
from asusrouter.error import (
    AsusRouterAccessError,
    AsusRouterConnectionError,
    AsusRouterTimeoutError,
)
from asusrouter.modules.aimesh.enums import ARAiMeshCapability
from asusrouter.modules.aimesh.source import ARAiMeshSourceUniversal
from asusrouter.modules.aimesh.topology import ARAiMeshNode, ARAiMeshTopology
from asusrouter.modules.common.command import (
    ACTION_MODE_KEY,
    RC_SERVICE_KEY,
    ARActionMode,
)
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.firmware import (
    ARFirmware,
    ARFirmwareCapability,
    ARFirmwareCommand,
    ARFirmwareSourceUniversal,
    ARFirmwareState,
    ARFirmwareSync,
    ARFirmwareSyncState,
    ARFirmwareWeb,
    ARFirmwareWebError,
    ARFirmwareWebFetch,
    ARFirmwareWebUpgrade,
    action as action_module,
)
from asusrouter.modules.firmware.action import (
    ARFirmwareAction,
    _check_result,
    _is_installing,
    run_action,
)
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.identifiers import MacAddress
from tests.helpers import make_identity, pushed_payload

_MERLIN = "3004.388.8_2"
_STOCK = "3004_388_24000-g1a2b3c4"

_CHECK = ARFirmwareAction(command=ARFirmwareCommand.CHECK)
_INSTALL = ARFirmwareAction(command=ARFirmwareCommand.INSTALL)
_INSTALL_ALL = ARFirmwareAction(command=ARFirmwareCommand.INSTALL_ALL)

_NODE = MacAddress.from_value("00:00:5e:00:53:02")

_S = ARFirmwareSyncState


@pytest.fixture(autouse=True)
def _no_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    """Poll without waiting."""

    monkeypatch.setattr(action_module, "_POLL_ATTEMPTS", 3)
    monkeypatch.setattr(action_module, "_POLL_DELAY", 0)
    monkeypatch.setattr(action_module, "_POLL_INTERVAL", 0)
    monkeypatch.setattr(action_module, "_START_ATTEMPTS", 3)
    monkeypatch.setattr(action_module, "_START_INTERVAL", 0)


def _identity(
    *, sync: bool = False, firmware: str = _STOCK, live: bool = True
) -> ARDeviceIdentity:
    """Build the identity of a device."""

    return make_identity(
        firmware=ARFirmware.from_string(firmware),
        support={
            ARSupportType.AIMESH_CAPABILITIES: {
                ARAiMeshCapability.ROUTER: True
            },
            ARSupportType.FIRMWARE_CAPABILITIES: {
                ARFirmwareCapability.LIVE_UPDATE: live,
                ARFirmwareCapability.SYNC: sync,
            },
        },
    )


def _sync(
    check: ARFirmwareSyncState = _S.UNKNOWN,
    upgrade: ARFirmwareSyncState = _S.UNKNOWN,
    *,
    offered: bool = True,
) -> ARFirmwareState:
    """Build the state of an AiMesh group."""

    return ARFirmwareState(
        web=ARFirmwareWeb(state=offered),
        sync=ARFirmwareSync(check=check, upgrade=upgrade),
    )


def _web(
    fetch: ARFirmwareWebFetch = ARFirmwareWebFetch.UNKNOWN,
    *,
    error: ARFirmwareWebError = ARFirmwareWebError.NONE,
    upgrade: ARFirmwareWebUpgrade = ARFirmwareWebUpgrade.UNKNOWN,
    offered: bool = True,
) -> ARFirmwareState:
    """Build the state of a single device."""

    return ARFirmwareState(
        web=ARFirmwareWeb(
            fetch=fetch, error=error, upgrade=upgrade, state=offered
        )
    )


_INSTALLING = _web(upgrade=ARFirmwareWebUpgrade.DOWNLOADING)


def _topology(*, online: bool = True, update: bool = True) -> ARAiMeshTopology:
    """Build a mesh with one node."""

    node = ARAiMeshNode(mac=_NODE, online=online, firmware_update=update)
    return ARAiMeshTopology(nodes={_NODE: node})


async def _run(
    action: ARFirmwareAction,
    *states: Any,
    identity: ARDeviceIdentity | None = None,
    response: Any = "<html></html>",
    topology: Any = None,
) -> tuple[bool, AsyncMock, AsyncMock, AsyncMock]:
    """Run the action, return the result, poster, data and expire mocks."""

    poster = AsyncMock(side_effect=[response])
    queue = iter(states)

    async def fetch(source: Any) -> dict[Any, Any]:
        if source is ARAiMeshSourceUniversal:
            return {source: topology}
        state = next(queue)
        if isinstance(state, Exception):
            raise state
        return {source: state}

    data = AsyncMock(side_effect=fetch)
    expire = AsyncMock()
    result = await run_action(
        AsyncMock(),
        action,
        fetch_data_callback=data,
        fetch_raw_callback=poster,
        expire_callback=expire,
        identity=identity or _identity(),
    )
    return result.success, poster, data, expire


def test_action_equality() -> None:
    """Actions compare by the command."""

    assert ARFirmwareAction(command=ARFirmwareCommand.CHECK) == _CHECK
    assert _CHECK != _INSTALL


@pytest.mark.parametrize(
    ("state", "sync", "expected"),
    [
        (None, True, None),
        (_sync(_S.UNKNOWN), True, None),
        (_sync(_S.NONE), True, None),
        (_sync(_S.STARTED), True, None),
        (_sync(_S.CHECKING), True, None),
        (_sync(_S.CHECKED), True, True),
        (_sync(_S.UP_TO_DATE), True, True),
        (_sync(_S.RETRIEVE_ERROR), True, False),
        (_sync(_S.DOWNLOAD_ERROR), True, False),
        (_sync(_S.FW_ERROR), True, False),
        (_web(ARFirmwareWebFetch.ACTIVE), False, None),
        (_web(ARFirmwareWebFetch.INACTIVE), False, True),
        (
            _web(
                ARFirmwareWebFetch.INACTIVE,
                error=ARFirmwareWebError.DOWNLOAD_ERROR,
            ),
            False,
            False,
        ),
        (
            _web(
                ARFirmwareWebFetch.INACTIVE, error=ARFirmwareWebError.FW_ERROR
            ),
            False,
            False,
        ),
    ],
)
def test_check_result(state: Any, sync: bool, expected: bool | None) -> None:
    """The outcome follows the states the web UI waits for."""

    assert _check_result(state, sync=sync) is expected


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (_sync(_S.CHECKED, _S.NONE), False),
        (_sync(_S.CHECKED, _S.STARTED), True),
        (_sync(_S.CHECKED, _S.DOWNLOADING), True),
        (_sync(_S.CHECKED, _S.DOWNLOADED), True),
        (_sync(_S.CHECKED, _S.UPGRADING), False),
        (_sync(_S.NONE, _S.UPGRADING), True),
        (_sync(_S.NONE, _S.DOWNLOAD_ERROR), False),
        (_web(), False),
        (_web(upgrade=ARFirmwareWebUpgrade.FINISHED), False),
        (_web(upgrade=ARFirmwareWebUpgrade.DOWNLOADING), True),
        (_web(upgrade=ARFirmwareWebUpgrade.ACTIVE), True),
    ],
)
def test_is_installing(state: ARFirmwareState, expected: bool) -> None:
    """A running installation is detected the way the web UI does."""

    assert _is_installing(state) is expected


class TestCheck:
    """Tests for the CHECK command."""

    @pytest.mark.asyncio
    async def test_single(self) -> None:
        """A single device runs the update service and is polled."""

        success, poster, data, expire = await _run(
            _CHECK,
            _web(ARFirmwareWebFetch.ACTIVE),
            _web(ARFirmwareWebFetch.INACTIVE),
        )

        assert success is True
        payload = pushed_payload(poster)
        assert payload[RC_SERVICE_KEY] == "start_webs_update"
        assert data.await_count == 2
        expire.assert_awaited_once_with(ARFirmwareSourceUniversal)

    @pytest.mark.asyncio
    async def test_group(self) -> None:
        """An AiMesh router runs the group check, on Merlin too."""

        success, poster, _, _ = await _run(
            _CHECK,
            _sync(_S.CHECKED),
            identity=_identity(sync=True, firmware=_MERLIN),
            response="",
        )

        assert success is True
        payload = pushed_payload(poster)
        assert payload[ACTION_MODE_KEY] == ARActionMode.FIRMWARE_CHECK
        assert RC_SERVICE_KEY not in payload

    @pytest.mark.asyncio
    async def test_device_error(self) -> None:
        """A failed check stops the polling."""

        success, _, data, expire = await _run(
            _CHECK,
            _sync(_S.RETRIEVE_ERROR),
            identity=_identity(sync=True),
        )

        assert success is False
        data.assert_awaited_once()
        expire.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_timeout(self) -> None:
        """A check which never ends fails."""

        running = _web(ARFirmwareWebFetch.ACTIVE)
        success, _, data, _ = await _run(_CHECK, running, running, running)

        assert success is False
        assert data.await_count == 3

    @pytest.mark.asyncio
    async def test_not_sent(self) -> None:
        """A failed post is not polled."""

        success, _, data, _ = await _run(_CHECK, response=None)

        assert success is False
        data.assert_not_awaited()


class TestInstall:
    """Tests for the INSTALL command."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("sync", [False, True])
    async def test_this_device_only(self, sync: bool) -> None:
        """An AiMesh router installs only its own update too."""

        success, poster, _, expire = await _run(
            _INSTALL,
            _sync(_S.CHECKED),
            _INSTALLING,
            identity=_identity(sync=sync),
            topology=_topology(),
        )

        assert success is True
        payload = pushed_payload(poster)
        assert payload[ACTION_MODE_KEY] == ARActionMode.APPLY
        assert payload[RC_SERVICE_KEY] == "stop_upgrade;start_webs_upgrade"
        expire.assert_awaited_once_with(ARFirmwareSourceUniversal)

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "state",
        [
            pytest.param(None, id="unread"),
            pytest.param(_web(offered=False), id="not_offered"),
            pytest.param(
                _web(upgrade=ARFirmwareWebUpgrade.DOWNLOADING), id="installing"
            ),
        ],
    )
    async def test_rejected(self, state: Any) -> None:
        """An update of a node never installs anything on the router."""

        success, poster, _, expire = await _run(
            _INSTALL, state, topology=_topology()
        )

        assert success is False
        poster.assert_not_awaited()
        expire.assert_not_awaited()

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "error", [AsusRouterConnectionError("x"), AsusRouterTimeoutError("x")]
    )
    async def test_reply_lost(self, error: Exception) -> None:
        """A lost reply is a success once the device installs, sent once."""

        success, poster, _, expire = await _run(
            _INSTALL,
            _web(),
            AsusRouterTimeoutError("busy"),
            _INSTALLING,
            response=error,
        )

        assert success is True
        poster.assert_awaited_once()
        expire.assert_awaited_once_with(ARFirmwareSourceUniversal)

    @pytest.mark.asyncio
    async def test_reply_lost_not_started(self) -> None:
        """A lost reply without an installation keeps its error."""

        with pytest.raises(AsusRouterTimeoutError):
            await _run(
                _INSTALL,
                _web(),
                _web(),
                _web(),
                _web(),
                response=AsusRouterTimeoutError("x"),
            )

    @pytest.mark.asyncio
    async def test_refused(self) -> None:
        """A refused command is not polled."""

        with pytest.raises(AsusRouterAccessError):
            await _run(
                _INSTALL, _web(), response=AsusRouterAccessError("refused")
            )

    @pytest.mark.asyncio
    async def test_skipped(self) -> None:
        """A command the device accepted but skipped is a failure."""

        success, poster, _, expire = await _run(
            _INSTALL, _web(), _web(), _web(), _web()
        )

        assert success is False
        poster.assert_awaited_once()
        expire.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_not_sent(self) -> None:
        """A failed post is not polled."""

        success, _, data, _ = await _run(_INSTALL, _web(), response=None)

        assert success is False
        data.assert_awaited_once()


class TestInstallAll:
    """Tests for the INSTALL_ALL command."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("offered", "topology"),
        [
            pytest.param(True, None, id="router"),
            pytest.param(False, _topology(), id="node_only"),
        ],
    )
    async def test_group(self, offered: bool, topology: Any) -> None:
        """The group upgrade runs for an update of any device."""

        success, poster, _, _ = await _run(
            _INSTALL_ALL,
            _sync(_S.CHECKED, offered=offered),
            _sync(_S.CHECKED, _S.DOWNLOADING, offered=offered),
            identity=_identity(sync=True),
            response="",
            topology=topology,
        )

        assert success is True
        payload = pushed_payload(poster)
        assert payload[ACTION_MODE_KEY] == ARActionMode.FIRMWARE_UPGRADE
        assert RC_SERVICE_KEY not in payload

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "topology",
        [
            pytest.param(None, id="unread"),
            pytest.param(_topology(update=False), id="up_to_date"),
            pytest.param(_topology(online=False), id="offline"),
        ],
    )
    async def test_not_offered(self, topology: Any) -> None:
        """Nothing is sent without an update for the group."""

        success, poster, _, _ = await _run(
            _INSTALL_ALL,
            _sync(_S.UP_TO_DATE, offered=False),
            identity=_identity(sync=True),
            topology=topology,
        )

        assert success is False
        poster.assert_not_awaited()


class TestRunAction:
    """Tests for run_action."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("action", "identity"),
        [
            pytest.param(_CHECK, _identity(live=False), id="check"),
            pytest.param(_INSTALL, _identity(live=False), id="install"),
            pytest.param(_INSTALL, _identity(firmware=_MERLIN), id="merlin"),
            pytest.param(
                _INSTALL_ALL,
                _identity(firmware=_MERLIN, sync=True),
                id="merlin_group",
            ),
            pytest.param(_INSTALL_ALL, _identity(), id="no_group"),
        ],
    )
    async def test_unsupported(
        self, action: ARFirmwareAction, identity: ARDeviceIdentity
    ) -> None:
        """An unsupported command never reaches the device."""

        success, poster, data, _ = await _run(action, identity=identity)

        assert success is False
        poster.assert_not_awaited()
        data.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_unknown_command(self) -> None:
        """An unknown command is refused."""

        success, poster, _, _ = await _run(
            ARFirmwareAction(command=ARFirmwareCommand.UNKNOWN)
        )

        assert success is False
        poster.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_no_raw_callback(self) -> None:
        """The group command falls back to the plain callback."""

        callback = AsyncMock(return_value={})
        data = AsyncMock(
            return_value={ARFirmwareSourceUniversal: _sync(_S.CHECKED)}
        )
        await run_action(
            callback,
            _INSTALL_ALL,
            fetch_data_callback=data,
            identity=_identity(sync=True),
        )

        callback.assert_awaited_once()

    def test_registered(self) -> None:
        """The action resolves to the module callable."""

        assert ARCallReg.get_callable(_CHECK, AR_CALL_RUN_ACTION) is run_action
