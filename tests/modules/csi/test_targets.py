"""Tests for the CSI targets."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from asusrouter.modules.aimesh.enums import ARAiMeshMedium, ARAiMeshRole
from asusrouter.modules.aimesh.topology import (
    ARAiMeshBackhaul,
    ARAiMeshNode,
    ARAiMeshTopology,
)
from asusrouter.modules.clients import (
    ARClient,
    ARClientConnection,
    ARClientLink,
)
from asusrouter.modules.csi.models import ARCsiTarget
from asusrouter.modules.csi.targets import get_targets
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import MacAddress

from .helpers import MAC, MAC_ROUTER

MAC_NODE = MacAddress.from_value("AA:BB:CC:DD:EE:20")
MAC_STA = MacAddress.from_value("AA:BB:CC:DD:EE:21")

ROUTER = ARAiMeshNode(mac=MAC_ROUTER, online=True, role=ARAiMeshRole.ROUTER)
BACKHAUL = ARAiMeshBackhaul(
    medium=ARAiMeshMedium.WIRELESS,
    mac_parent=MAC_ROUTER,
    band=ARWiFiBand.BAND_5G1,
    mac_sta=MAC_STA,
)


def _client(
    *bands: ARWiFiBand | None,
    node: MacAddress = MAC_ROUTER,
    online: bool = True,
) -> ARClient:
    """Build a client with a link per band."""

    return ARClient(
        mac=MAC,
        online=online,
        connection=ARClientConnection(
            node=node, links=[ARClientLink(band=band) for band in bands]
        ),
    )


def _topology(*nodes: ARAiMeshNode) -> ARAiMeshTopology:
    """Build a topology of the nodes."""

    return ARAiMeshTopology(nodes={node.mac: node for node in nodes})


class TestGetTargets:
    """Tests for get_targets."""

    @pytest.mark.parametrize(
        "band", [ARWiFiBand.BAND_2G1, ARWiFiBand.BAND_5G2]
    )
    def test_client(self, band: ARWiFiBand) -> None:
        """A client on a single link to the router is a target."""

        targets = get_targets([_client(band)], _topology(ROUTER))

        assert targets == {MAC: ARCsiTarget(mac=MAC, band=band)}

    @pytest.mark.parametrize(
        "client",
        [
            ARClient(mac=MAC, online=True),
            _client(),
            _client(None),
            _client(ARWiFiBand.BAND_6G1),
            _client(ARWiFiBand.BAND_2G1, ARWiFiBand.BAND_5G1),
            _client(ARWiFiBand.BAND_5G1, node=MAC_NODE),
            _client(ARWiFiBand.BAND_5G1, online=False),
        ],
        ids=["unknown", "wired", "no_band", "6ghz", "mlo", "node", "offline"],
    )
    def test_client_refused(self, client: ARClient) -> None:
        """Other clients cannot be monitored."""

        assert get_targets([client], _topology(ROUTER)) == {}

    def test_node(self) -> None:
        """A node is monitored by the MAC of its backhaul."""

        node = ARAiMeshNode(mac=MAC_NODE, online=True, backhaul=BACKHAUL)

        assert get_targets([], _topology(ROUTER, node)) == {
            MAC_NODE: ARCsiTarget(mac=MAC_STA, band=ARWiFiBand.BAND_5G1)
        }

    @pytest.mark.parametrize(
        ("online", "changes"),
        [
            (False, {}),
            (True, {"medium": ARAiMeshMedium.MLO}),
            (True, {"mac_parent": MAC_NODE}),
            (True, {"mac_sta": None}),
            (True, {"band": ARWiFiBand.BAND_6G1}),
        ],
        ids=["offline", "medium", "parent", "no_mac", "6ghz"],
    )
    def test_node_refused(self, online: bool, changes: dict[str, Any]) -> None:
        """Other nodes cannot be monitored."""

        node = ARAiMeshNode(
            mac=MAC_NODE, online=online, backhaul=replace(BACKHAUL, **changes)
        )

        assert get_targets([], _topology(ROUTER, node)) == {}

    def test_without_router(self) -> None:
        """Nothing is monitored when the router is not known."""

        client = _client(ARWiFiBand.BAND_5G1)

        assert get_targets([client], _topology()) == {}
