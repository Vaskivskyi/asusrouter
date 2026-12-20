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
from asusrouter.modules.endpoint import AREndpoint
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
    """Tests for _target_macs resolution."""

    def test_explicit_target(self) -> None:
        """An explicit target is reported alone."""

        macs = count_source._target_macs(
            ARClientsCountSource(_NODE), _identity(nodes=(_ROUTER,))
        )

        assert macs == [MacAddress(_NODE)]

    def test_all_known_nodes(self) -> None:
        """Without a target every known AiMesh node is reported."""

        macs = count_source._target_macs(
            ARClientsCountSource(), _identity(nodes=(_ROUTER, _NODE))
        )

        assert set(macs) == {MacAddress(_ROUTER), MacAddress(_NODE)}

    def test_falls_back_to_router(self) -> None:
        """Without nodes the connected router is reported."""

        macs = count_source._target_macs(ARClientsCountSource(), _identity())

        assert macs == [MacAddress(_ROUTER)]

    def test_no_router_mac(self) -> None:
        """Without nodes or a router MAC there is nothing to report."""

        identity = ARDeviceIdentity()

        assert (
            count_source._target_macs(ARClientsCountSource(), identity) == []
        )


class TestModern:
    """Tests for the modern diagnostics path."""

    async def test_request(self) -> None:
        """The node is queried via the active-client diagnostics."""

        callback = AsyncMock(return_value={"count": [1]})

        await fetch_state(
            callback, ARClientsCountSource(_NODE), identity=_identity()
        )

        assert callback.await_args is not None
        kwargs = callback.await_args.kwargs
        assert kwargs["endpoint"] == (
            AREndpoint.FETCH_DIAGNOSTICS_ACTIVE_CLIENT
        )
        assert "node_mac=AA%3ABB%3ACC%3A00%3A00%3A02" in kwargs["request"]

    @pytest.mark.parametrize(
        ("counts", "expected"),
        [
            ([20, 21, 22], 22),
            ([0, 5], 5),
            ([20, 0], 0),
            ([0], 0),
        ],
        ids=["newest", "after-zero", "trailing-zero", "lone-zero"],
    )
    async def test_points(self, counts: list[int], expected: int) -> None:
        """The newest point wins; a zero stays without the client list."""

        callback = AsyncMock(return_value={"count": counts})

        result = await fetch_state(
            callback, ARClientsCountSource(_NODE), identity=_identity()
        )

        assert result.nodes == {MacAddress(_NODE): expected}

    async def test_all_nodes_queried(self) -> None:
        """Every known node is queried, the client list is not needed."""

        callback = AsyncMock(return_value={"count": [7]})
        fetch_data_callback = AsyncMock()

        result = await fetch_state(
            callback,
            ARClientsCountSource(),
            identity=_identity(nodes=(_ROUTER, _NODE)),
            fetch_data_callback=fetch_data_callback,
        )

        assert result.nodes == {MacAddress(_ROUTER): 7, MacAddress(_NODE): 7}
        assert callback.await_count == 2
        fetch_data_callback.assert_not_awaited()

    async def test_no_macs_returns_empty(self) -> None:
        """With nothing to report the result is empty and no call is made."""

        callback = AsyncMock()

        result = await fetch_state(
            callback, ARClientsCountSource(), identity=ARDeviceIdentity()
        )

        assert result == ARClientsCount()
        callback.assert_not_awaited()


class TestLegacyFallback:
    """Tests for the legacy counting fallback."""

    async def _count(
        self, clients: Any, *, nodes: tuple[str, ...] = ()
    ) -> dict[MacAddress, int]:
        """Count with empty diagnostics and the given clients source state."""

        # The data callback answers keyed by the source, as async_fetch_data
        fetch_data_callback = AsyncMock(
            return_value={ARClientsSourceUniversal: clients}
        )
        result = await fetch_state(
            AsyncMock(return_value={"count": []}),
            ARClientsCountSource(),
            identity=_identity(nodes=nodes),
            fetch_data_callback=fetch_data_callback,
        )
        fetch_data_callback.assert_awaited_once_with(ARClientsSourceUniversal)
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

    async def test_non_dict_state_is_empty(self) -> None:
        """A clients state that is not a dict reports no counts."""

        assert await self._count(None) == {}

    async def test_failed_fetch_is_empty(self) -> None:
        """A failed clients fetch reports no counts."""

        result = await fetch_state(
            AsyncMock(return_value={"count": []}),
            ARClientsCountSource(),
            identity=_identity(),
            fetch_data_callback=AsyncMock(return_value=None),
        )

        assert result.nodes == {}

    async def test_no_data_callback_is_empty(self) -> None:
        """Without a data callback there is nothing to count."""

        result = await fetch_state(
            AsyncMock(return_value={"count": []}),
            ARClientsCountSource(),
            identity=_identity(),
        )

        assert result == ARClientsCount()


class TestPerNodeFallback:
    """A node without a non-zero diagnostics count uses the client list."""

    @staticmethod
    def _diag(router: list[int], node: list[int]) -> AsyncMock:
        """Answer the diagnostics per queried node."""

        by_node = {
            "AA%3ABB%3ACC%3A00%3A00%3A01": router,
            "AA%3ABB%3ACC%3A00%3A00%3A02": node,
        }

        async def _answer(*, endpoint: AREndpoint, request: str) -> Any:
            return {
                "count": next(
                    counts
                    for mac, counts in by_node.items()
                    if f"node_mac={mac}" in request
                )
            }

        return AsyncMock(side_effect=_answer)

    @pytest.mark.parametrize(
        ("node_counts", "listed", "expected"),
        [
            pytest.param([0, 0], [_C1, _C2], 2, id="zero-uses-list"),
            pytest.param([7, 0], [_C1], 1, id="trailing-zero-uses-list"),
            pytest.param([], [_C1], 1, id="no-points-uses-list"),
            pytest.param([0], [], 0, id="really-empty"),
        ],
    )
    async def test_node_falls_back(
        self, node_counts: list[int], listed: list[str], expected: int
    ) -> None:
        """Only the node without a count falls back; the router keeps diag."""

        fetch_data_callback = AsyncMock(
            return_value={
                ARClientsSourceUniversal: {
                    mac: _client(mac, node=_NODE) for mac in listed
                }
            }
        )

        result = await fetch_state(
            self._diag([16], node_counts),
            ARClientsCountSource(),
            identity=_identity(nodes=(_ROUTER, _NODE)),
            fetch_data_callback=fetch_data_callback,
        )

        assert result.nodes == {
            MacAddress(_ROUTER): 16,
            MacAddress(_NODE): expected,
        }
        assert result.total == 16 + expected
        fetch_data_callback.assert_awaited_once_with(ARClientsSourceUniversal)

    async def test_zero_kept_without_list(self) -> None:
        """A diagnostics zero stays when the client list is unavailable."""

        result = await fetch_state(
            self._diag([16], [0]),
            ARClientsCountSource(),
            identity=_identity(nodes=(_ROUTER, _NODE)),
            fetch_data_callback=AsyncMock(return_value=None),
        )

        assert result.nodes == {MacAddress(_ROUTER): 16, MacAddress(_NODE): 0}


class TestDiagnosticsGate:
    """The diagnostics CGI is skipped only when `conndiag` is known missing."""

    @pytest.mark.parametrize(
        ("support", "called"),
        [
            pytest.param(
                {ARSupportType.DIAGNOSTICS: False}, False, id="false"
            ),
            pytest.param({ARSupportType.DIAGNOSTICS: True}, True, id="true"),
            pytest.param({}, True, id="unknown"),
        ],
    )
    async def test_gate(
        self, support: dict[ARSupportType, Any], called: bool
    ) -> None:
        """A known missing flag goes straight to the client list."""

        callback = AsyncMock(return_value={"count": [3]})
        fetch_data_callback = AsyncMock(
            return_value={
                ARClientsSourceUniversal: {_C1: _client(_C1, node=_ROUTER)}
            }
        )

        result = await fetch_state(
            callback,
            ARClientsCountSource(),
            identity=_identity(support=support),
            fetch_data_callback=fetch_data_callback,
        )

        assert callback.await_count == int(called)
        assert result.nodes == {MacAddress(_ROUTER): 3 if called else 1}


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
