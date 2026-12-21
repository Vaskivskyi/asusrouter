"""Tests for the wireless clients count source."""

from __future__ import annotations

import importlib
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from asusrouter.modules.aimesh import ARAiMeshNode, ARAiMeshTopology
from asusrouter.modules.clients import (
    ARClientsCount,
    ARClientsWirelessCountSource,
    ARClientsWirelessCountSourceUniversal,
)
from asusrouter.modules.clients.count import wireless as wireless_source
from asusrouter.modules.clients.count.wireless import fetch_state
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.source import ARDataSource
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.tools.identifiers import MacAddress
from tests.helpers import make_identity

_ROUTER = "AA:BB:CC:00:00:01"
_NODE = "AA:BB:CC:00:00:02"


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


class TestSource:
    """Tests for ARClientsWirelessCountSource."""

    def test_is_data_source(self) -> None:
        """Instances subclass ARDataSource."""

        assert issubclass(ARClientsWirelessCountSource, ARDataSource)

    def test_universal_instance(self) -> None:
        """The universal instance targets all nodes (no target)."""

        assert isinstance(
            ARClientsWirelessCountSourceUniversal, ARClientsWirelessCountSource
        )
        assert ARClientsWirelessCountSourceUniversal.target is None


class TestFetchState:
    """Tests for the diagnostics count."""

    async def test_request(self) -> None:
        """The node is queried via the active-client diagnostics."""

        callback = AsyncMock(return_value={"count": [1]})

        await fetch_state(
            callback, ARClientsWirelessCountSource(_NODE), identity=_identity()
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
        """The newest point is the count."""

        callback = AsyncMock(return_value={"count": counts})

        result = await fetch_state(
            callback, ARClientsWirelessCountSource(_NODE), identity=_identity()
        )

        assert result.nodes == {MacAddress(_NODE): expected}

    @pytest.mark.parametrize(
        "reply",
        [{"count": []}, {"count": "1"}, None],
        ids=["no-points", "not-a-list", "not-a-dict"],
    )
    async def test_no_count_skips_node(self, reply: Any) -> None:
        """A node without a count is left out."""

        result = await fetch_state(
            AsyncMock(return_value=reply),
            ARClientsWirelessCountSource(_NODE),
            identity=_identity(),
        )

        assert result == ARClientsCount()

    async def test_all_nodes_queried(self) -> None:
        """Every known node is queried."""

        callback = AsyncMock(return_value={"count": [7]})

        result = await fetch_state(
            callback,
            ARClientsWirelessCountSource(),
            identity=_identity(nodes=(_ROUTER, _NODE)),
        )

        assert result.nodes == {MacAddress(_ROUTER): 7, MacAddress(_NODE): 7}
        assert callback.await_count == 2

    async def test_no_macs_returns_empty(self) -> None:
        """With nothing to report the result is empty and no call is made."""

        callback = AsyncMock()

        result = await fetch_state(
            callback,
            ARClientsWirelessCountSource(),
            identity=ARDeviceIdentity(),
        )

        assert result == ARClientsCount()
        callback.assert_not_awaited()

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
        """The CGI is skipped only when `conndiag` is known missing."""

        callback = AsyncMock(return_value={"count": [3]})

        result = await fetch_state(
            callback,
            ARClientsWirelessCountSource(),
            identity=_identity(support=support),
        )

        assert callback.await_count == int(called)
        assert result.nodes == ({MacAddress(_ROUTER): 3} if called else {})


def test_registers_callable(monkeypatch: pytest.MonkeyPatch) -> None:
    """Importing the module registers the wireless clients count source."""

    mock_register = Mock()
    monkeypatch.setattr(
        "asusrouter.registry.ARCallableRegistry.register_source",
        mock_register,
    )

    module = importlib.reload(wireless_source)

    mock_register.assert_called_once_with(
        module.ARClientsWirelessCountSource,
        fetch_state=module.fetch_state,
    )
