"""CSI targets for AsusRouter."""

from __future__ import annotations

from collections.abc import Iterable

from asusrouter.modules.aimesh.enums import ARAiMeshMedium, ARAiMeshRole
from asusrouter.modules.aimesh.topology import ARAiMeshTopology
from asusrouter.modules.clients import ARClient
from asusrouter.modules.csi.models import ARCsiTarget
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import MacAddress

# wifi band -> radio number of the monitor, which refuses 6 GHz
CSI_RADIOS: dict[ARWiFiBand, int] = {
    ARWiFiBand.BAND_2G1: 23,
    ARWiFiBand.BAND_2G2: 23,
    ARWiFiBand.BAND_5G1: 22,
    ARWiFiBand.BAND_5G2: 22,
}


def _get_client_target(
    client: ARClient, router: MacAddress
) -> ARCsiTarget | None:
    """Get the target of a client on a single link to the router."""

    connection = client.connection
    if (
        not client.online
        or connection is None
        or connection.node != router
        or len(connection.links) != 1
    ):
        return None
    band = connection.links[0].band
    if band not in CSI_RADIOS:
        return None
    return ARCsiTarget(mac=client.mac, band=band)


def get_targets(
    clients: Iterable[ARClient], topology: ARAiMeshTopology
) -> dict[MacAddress, ARCsiTarget]:
    """Get the nodes and clients the monitor can use, by their MAC."""

    router = next(
        (
            node.mac
            for node in topology.nodes.values()
            if node.role is ARAiMeshRole.ROUTER
        ),
        None,
    )
    if router is None:
        return {}

    targets = {
        node.mac: ARCsiTarget(mac=backhaul.mac_sta, band=backhaul.band)
        for node in topology.nodes.values()
        if node.online
        and (backhaul := node.backhaul) is not None
        and backhaul.medium is ARAiMeshMedium.WIRELESS
        and backhaul.mac_parent == router
        and backhaul.mac_sta is not None
        and backhaul.band in CSI_RADIOS
    }
    for client in clients:
        target = _get_client_target(client, router)
        if target is not None:
            targets.setdefault(client.mac, target)
    return targets


__all__ = [
    "CSI_RADIOS",
    "get_targets",
]
