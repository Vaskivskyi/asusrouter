"""Tests for the AiMesh action."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.modules.aimesh.action import ARAiMeshAction, run_action
from asusrouter.modules.aimesh.enums import (
    ARAiMeshCapability,
    ARAiMeshCommand,
    ARAiMeshFeature,
    ARAiMeshRole,
)
from asusrouter.modules.aimesh.source import ARAiMeshSourceUniversal
from asusrouter.modules.aimesh.topology import ARAiMeshNode, ARAiMeshTopology
from asusrouter.modules.common.command import (
    ACTION_MODE_KEY,
    DEVICE_LIST_KEY,
    ARActionMode,
)
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.tools.identifiers import MacAddress
from tests.helpers import make_identity, pushed_payload

_ROUTER = MacAddress.from_value("00:00:5e:00:53:01")
_NODE_1 = MacAddress.from_value("00:00:5e:00:53:02")
_NODE_2 = MacAddress.from_value("00:00:5e:00:53:03")
_OFFLINE = MacAddress.from_value("00:00:5e:00:53:04")
_OLD = MacAddress.from_value("00:00:5e:00:53:05")
_UNKNOWN = MacAddress.from_value("00:00:5e:00:53:06")

_FEATURES = frozenset(
    {ARAiMeshFeature.MANUAL_REBOOT, ARAiMeshFeature.MANUAL_RECONN}
)


def _node(
    mac: MacAddress,
    *,
    role: ARAiMeshRole = ARAiMeshRole.NODE,
    online: bool = True,
    features: frozenset[ARAiMeshFeature] = _FEATURES,
) -> ARAiMeshNode:
    """Build a node."""

    return ARAiMeshNode(mac=mac, role=role, online=online, features=features)


def _topology() -> ARAiMeshTopology:
    """Build a mesh: router, 2 nodes, an offline and an old node."""

    nodes = (
        _node(_ROUTER, role=ARAiMeshRole.ROUTER),
        _node(_NODE_1),
        _node(_NODE_2),
        _node(_OFFLINE, online=False),
        _node(_OLD, features=frozenset()),
    )
    return ARAiMeshTopology(nodes={node.mac: node for node in nodes})


def _data(topology: Any = None) -> AsyncMock:
    """Build a data callback reading the topology."""

    if topology is None:
        topology = _topology()
    return AsyncMock(return_value={ARAiMeshSourceUniversal: topology})


def _identity(*, aimesh: bool = True, router: bool = True) -> ARDeviceIdentity:
    """Build the identity of an AiMesh router."""

    return make_identity(
        support={
            ARSupportType.AIMESH: aimesh,
            ARSupportType.AIMESH_CAPABILITIES: {
                ARAiMeshCapability.ROUTER: router
            },
        }
    )


async def _run(
    action: ARAiMeshAction,
    *,
    data: AsyncMock | None = None,
    identity: ARDeviceIdentity | None = None,
    poster: AsyncMock | None = None,
    expire: AsyncMock | None = None,
) -> tuple[bool, AsyncMock]:
    """Run the action, return the result and the poster."""

    poster = poster or AsyncMock(return_value="<html></html>")
    result = await run_action(
        AsyncMock(),
        action,
        fetch_data_callback=data or _data(),
        fetch_raw_callback=poster,
        expire_callback=expire,
        identity=identity or _identity(),
    )
    return result.success, poster


class TestAction:
    """Tests for the action object."""

    def test_equal(self) -> None:
        """Same command and nodes are equal."""

        one = ARAiMeshAction(command=ARAiMeshCommand.REBOOT, nodes=(_NODE_1,))
        two = ARAiMeshAction(command=ARAiMeshCommand.REBOOT, nodes=(_NODE_1,))
        other = ARAiMeshAction(command=ARAiMeshCommand.RECONNECT)

        assert one == two
        assert one != other


class TestRunAction:
    """Tests for run_action."""

    @pytest.mark.parametrize(
        ("command", "mode"),
        [
            (ARAiMeshCommand.REBOOT, ARActionMode.AIMESH_REBOOT),
            (ARAiMeshCommand.RECONNECT, ARActionMode.AIMESH_REBUILD),
        ],
    )
    async def test_nodes(
        self, command: ARAiMeshCommand, mode: ARActionMode
    ) -> None:
        """The given nodes are sent with the command mode."""

        success, poster = await _run(
            ARAiMeshAction(command=command, nodes=(_NODE_2, _NODE_1))
        )

        assert success is True
        payload = pushed_payload(poster)
        assert payload[ACTION_MODE_KEY] == mode.value
        assert payload[DEVICE_LIST_KEY] == (
            f"{_NODE_2.as_asus()},{_NODE_1.as_asus()}"
        )

    async def test_all_nodes(self) -> None:
        """No nodes sends every eligible node, never the router."""

        success, poster = await _run(
            ARAiMeshAction(command=ARAiMeshCommand.REBOOT)
        )

        assert success is True
        assert pushed_payload(poster)[DEVICE_LIST_KEY] == (
            f"{_NODE_1.as_asus()},{_NODE_2.as_asus()}"
        )

    async def test_repeated_node(self) -> None:
        """A repeated node is sent once."""

        _, poster = await _run(
            ARAiMeshAction(
                command=ARAiMeshCommand.RECONNECT, nodes=(_NODE_1, _NODE_1)
            )
        )

        assert pushed_payload(poster)[DEVICE_LIST_KEY] == _NODE_1.as_asus()

    @pytest.mark.parametrize(
        "mac", [_ROUTER, _OFFLINE, _OLD, _UNKNOWN], ids=str
    )
    async def test_refuses_node(self, mac: MacAddress) -> None:
        """The router or a node not able to run it refuses the action."""

        success, poster = await _run(
            ARAiMeshAction(
                command=ARAiMeshCommand.REBOOT, nodes=(_NODE_1, mac)
            )
        )

        assert success is False
        poster.assert_not_awaited()

    async def test_refuses_empty(self) -> None:
        """An empty node list is never sent."""

        success, poster = await _run(
            ARAiMeshAction(command=ARAiMeshCommand.REBOOT, nodes=())
        )

        assert success is False
        poster.assert_not_awaited()

    async def test_refuses_no_eligible(self) -> None:
        """All nodes with none able to run it sends nothing."""

        topology = ARAiMeshTopology(
            nodes={_ROUTER: _node(_ROUTER, role=ARAiMeshRole.ROUTER)}
        )

        success, poster = await _run(
            ARAiMeshAction(command=ARAiMeshCommand.RECONNECT),
            data=_data(topology),
        )

        assert success is False
        poster.assert_not_awaited()

    @pytest.mark.parametrize(
        "identity",
        [
            _identity(aimesh=False),
            _identity(router=False),
            make_identity(),
        ],
        ids=["no_aimesh", "node", "no_support"],
    )
    async def test_refuses_not_router(
        self, identity: ARDeviceIdentity
    ) -> None:
        """Only the AiMesh router runs the action."""

        success, poster = await _run(
            ARAiMeshAction(command=ARAiMeshCommand.REBOOT), identity=identity
        )

        assert success is False
        poster.assert_not_awaited()

    async def test_refuses_no_identity(self) -> None:
        """No identity refuses the action."""

        poster = AsyncMock()
        result = await run_action(
            AsyncMock(),
            ARAiMeshAction(command=ARAiMeshCommand.REBOOT),
            fetch_data_callback=_data(),
            fetch_raw_callback=poster,
        )

        assert result.success is False
        poster.assert_not_awaited()

    async def test_refuses_no_data_callback(self) -> None:
        """Without the topology nothing is sent."""

        poster = AsyncMock()
        result = await run_action(
            AsyncMock(),
            ARAiMeshAction(command=ARAiMeshCommand.REBOOT),
            fetch_raw_callback=poster,
            identity=_identity(),
        )

        assert result.success is False
        poster.assert_not_awaited()

    @pytest.mark.parametrize(
        "read", [None, {}, {ARAiMeshSourceUniversal: None}], ids=str
    )
    async def test_refuses_no_topology(self, read: Any) -> None:
        """A failed topology read sends nothing."""

        success, poster = await _run(
            ARAiMeshAction(command=ARAiMeshCommand.REBOOT),
            data=AsyncMock(return_value=read),
        )

        assert success is False
        poster.assert_not_awaited()

    async def test_refuses_unknown_command(self) -> None:
        """An unknown command is refused."""

        success, poster = await _run(
            ARAiMeshAction(command=ARAiMeshCommand.UNKNOWN)
        )

        assert success is False
        poster.assert_not_awaited()

    async def test_expires_on_success(self) -> None:
        """A sent command expires the topology."""

        expire = AsyncMock()

        await _run(
            ARAiMeshAction(command=ARAiMeshCommand.REBOOT), expire=expire
        )

        expire.assert_awaited_once()
        assert ARAiMeshSourceUniversal in expire.await_args.args

    async def test_empty_reply(self) -> None:
        """An empty reply is an accepted command."""

        expire = AsyncMock()

        success, _ = await _run(
            ARAiMeshAction(command=ARAiMeshCommand.REBOOT),
            poster=AsyncMock(return_value=""),
            expire=expire,
        )

        assert success is True
        expire.assert_awaited_once()

    async def test_failed_post(self) -> None:
        """A failed post fails and keeps the topology."""

        expire = AsyncMock()

        success, _ = await _run(
            ARAiMeshAction(command=ARAiMeshCommand.REBOOT),
            poster=AsyncMock(return_value=None),
            expire=expire,
        )

        assert success is False
        expire.assert_not_awaited()

    async def test_falls_back_to_callback(self) -> None:
        """Without a raw callback the action posts with the callback."""

        callback = AsyncMock(return_value="<html></html>")
        result = await run_action(
            callback,
            ARAiMeshAction(command=ARAiMeshCommand.REBOOT),
            fetch_data_callback=_data(),
            identity=_identity(),
        )

        assert result.success is True
        callback.assert_awaited_once()
