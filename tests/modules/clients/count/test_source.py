"""Tests for the clients count source."""

from __future__ import annotations

import importlib
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from asusrouter.modules.aimesh import ARAiMeshNode, ARAiMeshTopology
from asusrouter.modules.clients import (
    ARClient,
    ARClientConnection,
    ARClientsCount,
    ARClientsCountSource,
    ARClientsCountSourceUniversal,
)
from asusrouter.modules.clients.count import source as count_source
from asusrouter.modules.clients.count.source import fetch_state
from asusrouter.modules.clients.source import ARClientsSourceUniversal
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.source import ARDataSource
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.tools.identifiers import MacAddress
from tests.helpers import make_identity

_ROUTER = "AA:BB:CC:00:00:01"
_NODE = "AA:BB:CC:00:00:02"
_C1 = "AA:BB:CC:00:00:11"
_C2 = "AA:BB:CC:00:00:22"
_AIBOARD = "AA:BB:CC:00:00:33"


def _identity(
    *,
    nodes: tuple[str, ...] = (),
    support: dict[ARSupportType, Any] | None = None,
) -> ARDeviceIdentity:
    identity = make_identity(mac=_ROUTER, support=support)
    if nodes:
        identity.update_aimesh(
            ARAiMeshTopology(
                nodes={
                    MacAddress(mac): ARAiMeshNode(mac=MacAddress(mac))
                    for mac in nodes
                }
            )
        )
    return identity


def _client(mac: str, *, node: str | None) -> ARClient:
    """Build an online client connected to `node`."""

    return ARClient(
        mac=MacAddress(mac),
        online=True,
        connection=ARClientConnection(
            node=MacAddress(node) if node is not None else None
        ),
    )


class TestSource:
    """Tests for ARClientsCountSource."""

    def test_is_data_source(self) -> None:
        """Instances subclass ARDataSource."""

        assert issubclass(ARClientsCountSource, ARDataSource)

    def test_repr(self) -> None:
        """Repr identifies the source and its target."""

        assert repr(ARClientsCountSource()) == "<ARClientsCountSource (None,)>"

    def test_universal_instance(self) -> None:
        """The universal instance targets all nodes (no target)."""

        assert isinstance(ARClientsCountSourceUniversal, ARClientsCountSource)
        assert ARClientsCountSourceUniversal.target is None


class TestTargetMacs:
    """Tests for target_node_macs resolution."""

    def test_explicit_target(self) -> None:
        """An explicit target is reported alone."""

        macs = count_source.target_node_macs(
            ARClientsCountSource(_NODE), _identity(nodes=(_ROUTER,))
        )

        assert macs == [MacAddress(_NODE)]

    def test_all_known_nodes(self) -> None:
        """Without a target every known AiMesh node is reported."""

        macs = count_source.target_node_macs(
            ARClientsCountSource(), _identity(nodes=(_ROUTER, _NODE))
        )

        assert set(macs) == {MacAddress(_ROUTER), MacAddress(_NODE)}

    def test_falls_back_to_router(self) -> None:
        """Without nodes the connected router is reported."""

        macs = count_source.target_node_macs(
            ARClientsCountSource(), _identity()
        )

        assert macs == [MacAddress(_ROUTER)]

    def test_no_router_mac(self) -> None:
        """Without nodes or a router MAC there is nothing to report."""

        identity = ARDeviceIdentity()

        assert (
            count_source.target_node_macs(ARClientsCountSource(), identity)
            == []
        )


class TestFetchState:
    """Tests for counting from the clients source."""

    async def _count(
        self, clients: Any, *, nodes: tuple[str, ...] = ()
    ) -> dict[MacAddress, int]:
        """Count with the given clients source state."""

        # The data callback answers keyed by the source, as async_fetch_data
        fetch_data_callback = AsyncMock(
            return_value={ARClientsSourceUniversal: clients}
        )
        callback = AsyncMock()
        result = await fetch_state(
            callback,
            ARClientsCountSource(),
            identity=_identity(nodes=nodes),
            fetch_data_callback=fetch_data_callback,
        )
        fetch_data_callback.assert_awaited_once_with(ARClientsSourceUniversal)
        callback.assert_not_awaited()
        return result.nodes

    async def test_counts_per_node(self) -> None:
        """Online clients are counted per node, absent nodes as zero."""

        clients = {
            mac: _client(mac, node=node)
            for mac, node in ((_C1, _ROUTER), (_C2, _ROUTER))
        }

        assert await self._count(clients, nodes=(_ROUTER, _NODE)) == {
            MacAddress(_ROUTER): 2,
            MacAddress(_NODE): 0,
        }

    async def test_offline_and_nodeless_ignored(self) -> None:
        """Offline clients and clients without a node are not counted."""

        clients = {
            _C1: _client(_C1, node=_ROUTER),
            _C2: ARClient(mac=MacAddress(_C2)),
            _AIBOARD: _client(_AIBOARD, node=None),
        }

        assert await self._count(clients) == {MacAddress(_ROUTER): 1}

    async def test_no_macs_returns_empty(self) -> None:
        """With nothing to report the clients source is not fetched."""

        fetch_data_callback = AsyncMock()

        result = await fetch_state(
            AsyncMock(),
            ARClientsCountSource(),
            identity=ARDeviceIdentity(),
            fetch_data_callback=fetch_data_callback,
        )

        assert result == ARClientsCount()
        fetch_data_callback.assert_not_awaited()

    async def test_non_dict_state_is_empty(self) -> None:
        """A clients state that is not a dict reports no counts."""

        assert await self._count(None) == {}

    async def test_failed_fetch_is_empty(self) -> None:
        """A failed clients fetch reports no counts."""

        result = await fetch_state(
            AsyncMock(),
            ARClientsCountSource(),
            identity=_identity(),
            fetch_data_callback=AsyncMock(return_value=None),
        )

        assert result.nodes == {}

    async def test_no_data_callback_is_empty(self) -> None:
        """Without a data callback there is nothing to count."""

        result = await fetch_state(
            AsyncMock(),
            ARClientsCountSource(),
            identity=_identity(),
        )

        assert result == ARClientsCount()


def test_registers_callable(monkeypatch: pytest.MonkeyPatch) -> None:
    """Importing the module registers the clients count source."""

    mock_register = Mock()
    monkeypatch.setattr(
        "asusrouter.registry.ARCallableRegistry.register_source",
        mock_register,
    )

    module = importlib.reload(count_source)

    mock_register.assert_called_once_with(
        module.ARClientsCountSource,
        fetch_state=module.fetch_state,
    )
