"""Tests for the traffic source."""

from __future__ import annotations

import importlib
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from asusrouter.modules.aimesh import (
    ARAiMeshBackhaul,
    ARAiMeshMedium,
    ARAiMeshNode,
    ARAiMeshTopology,
)
from asusrouter.modules.common.metrics import ARMetricType as M
from asusrouter.modules.traffic import fetch_state, source as traffic_source
from asusrouter.modules.traffic.aimesh import ARTrafficAiMeshSource
from asusrouter.modules.traffic.base import ARTrafficSource, ARTrafficType as T
from asusrouter.modules.traffic.enums import ARTrafficPath
from asusrouter.modules.traffic.interface import ARTrafficInterfaceSource
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import MacAddress
from tests.helpers import make_identity

_ROUTER = "AA:BB:CC:00:00:01"
_REMOTE = "AA:BB:CC:00:00:02"


def _callback(
    aimesh: dict[Any, Any] | None = None,
    interface: dict[Any, Any] | None = None,
) -> tuple[Any, list[Any]]:
    """Build a fake fetch_data_callback returning per-source-type content."""

    requested: list[Any] = []

    async def callback(sources: Any) -> dict[Any, Any]:
        requested.extend(sources)
        results: dict[Any, Any] = {}
        for source in sources:
            if isinstance(source, ARTrafficInterfaceSource):
                results[source] = interface if interface is not None else {}
            elif isinstance(source, ARTrafficAiMeshSource):
                results[source] = aimesh if aimesh is not None else {}
        return results

    return callback, requested


class TestGetState:
    """Tests for the dispatcher fetch_state."""

    async def test_without_callback(self) -> None:
        """Without a data callback the dispatcher yields nothing."""

        result = await fetch_state(
            AsyncMock(), ARTrafficSource(target=_ROUTER)
        )

        assert result == {}

    async def test_self_merges_both(self) -> None:
        """For the router, AiMesh overlays interface, winning shared keys."""

        callback, requested = _callback(
            aimesh={
                T.WIRED: {M.RX_SPEED: 100.0},
                ARWiFiBand.BAND_2G1: {M.RX_SPEED: 50.0},
            },
            interface={
                T.WIRED: {M.RX: 10, M.RX_SPEED: 999.0},
                T.WAN: {M.RX: 5, M.RX_SPEED: 7.0},
            },
        )

        result = await fetch_state(
            AsyncMock(),
            ARTrafficSource(),
            identity=make_identity(mac=_ROUTER),
            fetch_data_callback=callback,
        )

        assert result == {
            # AiMesh speed wins, interface counter kept, directions follow
            T.WIRED: {
                M.RX: 10,
                M.RX_SPEED: 100.0,
                M.UPLOAD: 10,
                M.UPLOAD_SPEED: 100.0,
            },
            # interface-only link
            T.WAN: {
                M.RX: 5,
                M.RX_SPEED: 7.0,
                M.DOWNLOAD: 5,
                M.DOWNLOAD_SPEED: 7.0,
            },
            # AiMesh-only link
            ARWiFiBand.BAND_2G1: {M.RX_SPEED: 50.0, M.UPLOAD_SPEED: 50.0},
        }
        types = {type(s) for s in requested}
        assert types == {ARTrafficAiMeshSource, ARTrafficInterfaceSource}

    async def test_reconnected_port(self) -> None:
        """After a port reconnected, interface wins over AiMesh speeds."""

        callback, _ = _callback(
            aimesh={
                T.WIRED: {
                    M.PHY_RX_SPEED: 1.0,
                    M.RX_SPEED: 4000.0,
                    M.RX_SPEED_AVG: 400.0,
                },
            },
            interface={
                T.WIRED: {M.RX: 10, M.RX_SPEED: 2.0, M.RX_SPEED_AVG: None},
            },
        )

        result = await fetch_state(
            AsyncMock(),
            ARTrafficSource(link=T.WIRED),
            identity=make_identity(mac=_ROUTER),
            fetch_data_callback=callback,
        )

        assert result == {
            T.WIRED: {
                M.PHY_RX_SPEED: 1.0,
                M.PHY_UPLOAD_SPEED: 1.0,
                M.RX: 10,
                M.RX_SPEED: 2.0,
                M.RX_SPEED_AVG: None,
                M.UPLOAD: 10,
                M.UPLOAD_SPEED: 2.0,
                M.UPLOAD_SPEED_AVG: None,
            }
        }

    async def test_self_by_mac(self) -> None:
        """A target equal to the router MAC is treated as self."""

        callback, requested = _callback(interface={T.WAN: {M.RX: 1}})

        result = await fetch_state(
            AsyncMock(),
            ARTrafficSource(link=T.WAN, target=_ROUTER),
            identity=make_identity(mac=_ROUTER),
            fetch_data_callback=callback,
        )

        assert result == {T.WAN: {M.RX: 1, M.DOWNLOAD: 1}}
        assert any(isinstance(s, ARTrafficInterfaceSource) for s in requested)

    async def test_remote_aimesh_only(self) -> None:
        """A remote node fetches AiMesh only, never interface."""

        callback, requested = _callback(
            aimesh={ARWiFiBand.BAND_5G1: {M.RX_SPEED: 12.0}},
            interface={T.WAN: {M.RX: 1}},
        )

        result = await fetch_state(
            AsyncMock(),
            ARTrafficSource(target=_REMOTE),
            identity=make_identity(mac=_ROUTER),
            fetch_data_callback=callback,
        )

        assert result == {
            ARWiFiBand.BAND_5G1: {M.RX_SPEED: 12.0, M.UPLOAD_SPEED: 12.0}
        }
        assert not any(
            isinstance(s, ARTrafficInterfaceSource) for s in requested
        )

    async def test_interface_only_link_skips_aimesh(self) -> None:
        """An interface-only link is served without an AiMesh fetch."""

        callback, requested = _callback(
            interface={
                T.WAN: {M.RX: 5},
                T.WIRED: {M.RX: 9},
            }
        )

        result = await fetch_state(
            AsyncMock(),
            ARTrafficSource(link=T.WAN, target=_ROUTER),
            identity=make_identity(mac=_ROUTER),
            fetch_data_callback=callback,
        )

        # Filtered to the requested link
        assert result == {T.WAN: {M.RX: 5, M.DOWNLOAD: 5}}
        assert not any(isinstance(s, ARTrafficAiMeshSource) for s in requested)

    async def test_interface_only_link_remote_empty(self) -> None:
        """An interface-only link on a remote node yields nothing."""

        callback, requested = _callback(interface={T.WAN: {M.RX: 5}})

        result = await fetch_state(
            AsyncMock(),
            ARTrafficSource(link=T.WAN, target=_REMOTE),
            identity=make_identity(mac=_ROUTER),
            fetch_data_callback=callback,
        )

        assert result == {}
        assert requested == []

    async def test_backhaul_directions(self) -> None:
        """The backhaul directions follow the medium of the node."""

        metrics = {
            M.PHY_RX_SPEED: 1.0,
            M.PHY_TX_SPEED: 2.0,
            M.RX_SPEED: 3.0,
            M.RX_SPEED_AVG: 4.0,
            M.TX_SPEED: 5.0,
            M.TX_SPEED_AVG: 6.0,
        }
        node_side = {
            M.PHY_DOWNLOAD_SPEED: 1.0,
            M.PHY_UPLOAD_SPEED: 2.0,
            M.DOWNLOAD_SPEED: 3.0,
            M.DOWNLOAD_SPEED_AVG: 4.0,
            M.UPLOAD_SPEED: 5.0,
            M.UPLOAD_SPEED_AVG: 6.0,
        }
        parent_side = {
            M.PHY_DOWNLOAD_SPEED: 2.0,
            M.PHY_UPLOAD_SPEED: 1.0,
            M.DOWNLOAD_SPEED: 5.0,
            M.DOWNLOAD_SPEED_AVG: 6.0,
            M.UPLOAD_SPEED: 3.0,
            M.UPLOAD_SPEED_AVG: 4.0,
        }
        identity = make_identity(mac=_ROUTER)
        source = ARTrafficSource(link=T.BACKHAUL, target=_REMOTE)

        # The same source follows a node moved between cable and WiFi
        for medium, expected in (
            (ARAiMeshMedium.WIRED, node_side),
            (ARAiMeshMedium.WIRELESS, parent_side),
            (ARAiMeshMedium.MLO, parent_side),
            (ARAiMeshMedium.PLC, node_side),
            (ARAiMeshMedium.MOCA, node_side),
        ):
            mac = MacAddress(_REMOTE)
            identity.update_aimesh(
                ARAiMeshTopology(
                    nodes={
                        mac: ARAiMeshNode(
                            mac=mac, backhaul=ARAiMeshBackhaul(medium=medium)
                        )
                    }
                )
            )
            callback, _ = _callback(aimesh={T.BACKHAUL: dict(metrics)})

            result = await fetch_state(
                AsyncMock(),
                source,
                identity=identity,
                fetch_data_callback=callback,
            )

            assert result == {T.BACKHAUL: {**metrics, **expected}}

    async def test_unknown_no_directions(self) -> None:
        """An unknown link keeps its metrics without a direction."""

        callback, _ = _callback(aimesh={T.UNKNOWN: {M.RX_SPEED: 1.0}})

        result = await fetch_state(
            AsyncMock(),
            ARTrafficSource(target=_REMOTE),
            identity=make_identity(mac=_ROUTER),
            fetch_data_callback=callback,
        )

        assert result == {T.UNKNOWN: {M.RX_SPEED: 1.0}}

    async def test_backhaul_aimesh_only(self) -> None:
        """The backhaul link is served by AiMesh, never interface."""

        callback, requested = _callback(
            aimesh={T.BACKHAUL: {M.RX_SPEED: 80.0}},
            interface={T.WAN: {M.RX: 1}},
        )

        result = await fetch_state(
            AsyncMock(),
            ARTrafficSource(link=T.BACKHAUL, target=_ROUTER),
            identity=make_identity(mac=_ROUTER),
            fetch_data_callback=callback,
        )

        assert result == {
            T.BACKHAUL: {M.DOWNLOAD_SPEED: 80.0, M.RX_SPEED: 80.0}
        }
        assert not any(
            isinstance(s, ARTrafficInterfaceSource) for s in requested
        )

    async def test_overlap_link_filters_interface(self) -> None:
        """An overlap link merges, returning only that link."""

        callback, _ = _callback(
            aimesh={T.WIRED: {M.RX_SPEED: 100.0}},
            interface={
                T.WIRED: {M.RX: 10, M.RX_SPEED: 999.0},
                T.WAN: {M.RX: 5},
            },
        )

        result = await fetch_state(
            AsyncMock(),
            ARTrafficSource(link=T.WIRED, target=_ROUTER),
            identity=make_identity(mac=_ROUTER),
            fetch_data_callback=callback,
        )

        assert result == {
            T.WIRED: {
                M.RX: 10,
                M.RX_SPEED: 100.0,
                M.UPLOAD: 10,
                M.UPLOAD_SPEED: 100.0,
            }
        }

    async def test_overlap_link_absent_in_interface(self) -> None:
        """A link missing from the interface result is dropped from it."""

        callback, _ = _callback(
            aimesh={ARWiFiBand.BAND_6G1: {M.RX_SPEED: 5.0}},
            interface={T.WAN: {M.RX: 1}},
        )

        result = await fetch_state(
            AsyncMock(),
            ARTrafficSource(link=ARWiFiBand.BAND_6G1, target=_ROUTER),
            identity=make_identity(mac=_ROUTER),
            fetch_data_callback=callback,
        )

        assert result == {
            ARWiFiBand.BAND_6G1: {M.RX_SPEED: 5.0, M.UPLOAD_SPEED: 5.0}
        }

    @pytest.mark.parametrize(
        ("link", "download", "upload"),
        [
            (T.BRIDGE, M.TX, M.RX),
            (T.LACP, M.TX, M.RX),
            (T.LACP1, M.TX, M.RX),
            (T.LACP2, M.TX, M.RX),
            (T.WAN_SECONDARY, M.RX, M.TX),
            (T.WAN, M.RX, M.TX),
            (T.WIRED, M.TX, M.RX),
            (ARWiFiBand.BAND_5G1, M.TX, M.RX),
        ],
        ids=lambda value: getattr(value, "name", None),
    )
    async def test_directions(self, link: Any, download: M, upload: M) -> None:
        """Download is toward the clients, upload from them, on every link."""

        raw = {
            M.PHY_RX_SPEED: 7.0,
            M.PHY_TX_SPEED: 8.0,
            M.RX: 1,
            M.RX_SPEED: 2.0,
            M.RX_SPEED_AVG: 3.0,
            M.TX: 4,
            M.TX_SPEED: 5.0,
            M.TX_SPEED_AVG: 6.0,
        }
        callback, _ = _callback(interface={link: raw})

        result = await fetch_state(
            AsyncMock(),
            ARTrafficSource(link=link, target=_ROUTER),
            identity=make_identity(mac=_ROUTER),
            fetch_data_callback=callback,
        )

        phy = {M.RX: M.PHY_RX_SPEED, M.TX: M.PHY_TX_SPEED}
        speed = {M.RX: M.RX_SPEED, M.TX: M.TX_SPEED}
        average = {M.RX: M.RX_SPEED_AVG, M.TX: M.TX_SPEED_AVG}
        assert result == {
            link: {
                **raw,
                M.DOWNLOAD: raw[download],
                M.DOWNLOAD_SPEED: raw[speed[download]],
                M.DOWNLOAD_SPEED_AVG: raw[average[download]],
                M.PHY_DOWNLOAD_SPEED: raw[phy[download]],
                M.PHY_UPLOAD_SPEED: raw[phy[upload]],
                M.UPLOAD: raw[upload],
                M.UPLOAD_SPEED: raw[speed[upload]],
                M.UPLOAD_SPEED_AVG: raw[average[upload]],
            }
        }

    @pytest.mark.parametrize(
        "value",
        [None, {None: None}],
        ids=["not_dict", "non_dict_content"],
    )
    async def test_bad_fetch_results(self, value: Any) -> None:
        """Non-dict fetch results collapse to an empty state."""

        async def callback(sources: Any) -> Any:
            return value

        result = await fetch_state(
            AsyncMock(),
            ARTrafficSource(target=_REMOTE),
            identity=make_identity(mac=_ROUTER),
            fetch_data_callback=callback,
        )

        assert result == {}


class TestTrafficPaths:
    """Tests for traffic_paths, traffic_metrics and TRAFFIC_METRICS."""

    @pytest.mark.parametrize(
        ("link", "expected"),
        [
            (T.BACKHAUL, {ARTrafficPath.AIMESH}),
            (T.BRIDGE, {ARTrafficPath.INTERFACE}),
            (T.LACP, {ARTrafficPath.INTERFACE}),
            (T.LACP1, {ARTrafficPath.INTERFACE}),
            (T.LACP2, {ARTrafficPath.INTERFACE}),
            (T.WAN_SECONDARY, {ARTrafficPath.INTERFACE}),
            (T.WAN, {ARTrafficPath.INTERFACE}),
            (T.WIRED, {ARTrafficPath.AIMESH, ARTrafficPath.INTERFACE}),
            (
                ARWiFiBand.BAND_5G1,
                {ARTrafficPath.AIMESH, ARTrafficPath.INTERFACE},
            ),
        ],
        ids=lambda value: getattr(value, "name", None),
    )
    def test_paths(self, link: Any, expected: set[ARTrafficPath]) -> None:
        """Every link is read by its own paths."""

        assert traffic_source.traffic_paths(link) == expected

    def test_metrics(self) -> None:
        """Every path reports its own metrics."""

        assert {
            ARTrafficPath.AIMESH: {
                M.PHY_RX_SPEED,
                M.PHY_TX_SPEED,
                M.RX_SPEED,
                M.RX_SPEED_AVG,
                M.TX_SPEED,
                M.TX_SPEED_AVG,
            },
            ARTrafficPath.INTERFACE: {M.RX, M.RX_SPEED, M.TX, M.TX_SPEED},
        } == traffic_source.TRAFFIC_METRICS

    @pytest.mark.parametrize(
        ("link", "expected"),
        [
            (
                T.BACKHAUL,
                {
                    M.DOWNLOAD_SPEED,
                    M.DOWNLOAD_SPEED_AVG,
                    M.PHY_DOWNLOAD_SPEED,
                    M.PHY_RX_SPEED,
                    M.PHY_TX_SPEED,
                    M.PHY_UPLOAD_SPEED,
                    M.RX_SPEED,
                    M.RX_SPEED_AVG,
                    M.TX_SPEED,
                    M.TX_SPEED_AVG,
                    M.UPLOAD_SPEED,
                    M.UPLOAD_SPEED_AVG,
                },
            ),
            (
                T.WAN,
                {
                    M.DOWNLOAD,
                    M.DOWNLOAD_SPEED,
                    M.RX,
                    M.RX_SPEED,
                    M.TX,
                    M.TX_SPEED,
                    M.UPLOAD,
                    M.UPLOAD_SPEED,
                },
            ),
            (
                T.WIRED,
                {
                    M.DOWNLOAD,
                    M.DOWNLOAD_SPEED,
                    M.DOWNLOAD_SPEED_AVG,
                    M.PHY_DOWNLOAD_SPEED,
                    M.PHY_RX_SPEED,
                    M.PHY_TX_SPEED,
                    M.PHY_UPLOAD_SPEED,
                    M.RX,
                    M.RX_SPEED,
                    M.RX_SPEED_AVG,
                    M.TX,
                    M.TX_SPEED,
                    M.TX_SPEED_AVG,
                    M.UPLOAD,
                    M.UPLOAD_SPEED,
                    M.UPLOAD_SPEED_AVG,
                },
            ),
        ],
        ids=lambda value: getattr(value, "name", None),
    )
    def test_link_metrics(self, link: Any, expected: set[M]) -> None:
        """Every link lists its metrics, directions where known."""

        assert traffic_source.traffic_metrics(link) == expected

    @pytest.mark.parametrize(
        ("link", "path", "expected"),
        [
            (
                T.BACKHAUL,
                None,
                {
                    M.DOWNLOAD_SPEED,
                    M.DOWNLOAD_SPEED_AVG,
                    M.PHY_DOWNLOAD_SPEED,
                    M.PHY_UPLOAD_SPEED,
                    M.UPLOAD_SPEED,
                    M.UPLOAD_SPEED_AVG,
                },
            ),
            (T.BACKHAUL, ARTrafficPath.INTERFACE, set()),
            (
                T.WAN,
                None,
                {M.DOWNLOAD, M.DOWNLOAD_SPEED, M.UPLOAD, M.UPLOAD_SPEED},
            ),
            (
                T.WIRED,
                ARTrafficPath.INTERFACE,
                {M.DOWNLOAD, M.DOWNLOAD_SPEED, M.UPLOAD, M.UPLOAD_SPEED},
            ),
            (
                ARWiFiBand.BAND_5G1,
                ARTrafficPath.AIMESH,
                {
                    M.DOWNLOAD_SPEED,
                    M.DOWNLOAD_SPEED_AVG,
                    M.PHY_DOWNLOAD_SPEED,
                    M.PHY_UPLOAD_SPEED,
                    M.UPLOAD_SPEED,
                    M.UPLOAD_SPEED_AVG,
                },
            ),
        ],
        ids=lambda value: getattr(value, "name", None),
    )
    def test_link_metrics_directed(
        self, link: Any, path: ARTrafficPath | None, expected: set[M]
    ) -> None:
        """Without raw, only directions where known, limited to the path."""

        assert (
            traffic_source.traffic_metrics(link, path, raw=False) == expected
        )

    def test_link_metrics_unknown(self) -> None:
        """An unknown link has only the raw metrics."""

        raw = frozenset().union(*traffic_source.TRAFFIC_METRICS.values())

        assert traffic_source.traffic_metrics(T.UNKNOWN) == raw

    def test_link_metrics_path_raw(self) -> None:
        """A path keeps the raw metrics by default."""

        assert traffic_source.traffic_metrics(
            T.WAN, ARTrafficPath.INTERFACE
        ) == traffic_source.traffic_metrics(T.WAN)


def test_registers_dispatcher(monkeypatch: pytest.MonkeyPatch) -> None:
    """Importing the module registers the public source."""

    mock_register = Mock()
    monkeypatch.setattr(
        "asusrouter.registry.ARCallableRegistry.register_source",
        mock_register,
    )

    module = importlib.reload(traffic_source)

    mock_register.assert_called_once_with(
        module.ARTrafficSource,
        fetch_state=module.fetch_state,
    )
