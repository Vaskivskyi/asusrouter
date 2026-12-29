"""Tests for the clients translation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import patch

import pytest

from asusrouter.modules.aimesh import ARAiMeshNode, ARAiMeshTopology
from asusrouter.modules.clients import translate
from asusrouter.modules.clients.models import ARClientConnection
from asusrouter.modules.clients.translate import build_clients
from asusrouter.modules.common.connection import ARConnectionType
from asusrouter.modules.common.device import ARDeviceType
from asusrouter.modules.common.internet import ARInternetMode
from asusrouter.modules.common.ip import ARIPMethod
from asusrouter.modules.common.parental_control import ARParentalControlType
from asusrouter.modules.network.enums import ARNetworkType
from asusrouter.modules.wifi import ARWiFiAuth, ARWiFiBand, ARWiFiFrequency
from asusrouter.tools.identifiers import IpAddress, MacAddress, Ssid
from tests.helpers import make_identity

_ROUTER = "AA:BB:CC:00:00:01"
_C1 = "AA:BB:CC:00:00:11"
_C2 = "AA:BB:CC:00:00:12"
_C3 = "AA:BB:CC:00:00:13"
_NODE = "AA:BB:CC:00:00:2F"
_MBIT = 1000000.0


class TestHelpers:
    """Tests for the small translation helpers."""

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("01:30:15   ", timedelta(hours=1, minutes=30, seconds=15)),
            ("   30:15:27", timedelta(hours=30, minutes=15, seconds=27)),
            ("invalid", timedelta()),
        ],
    )
    def test_uptime_timedelta(self, value: str, expected: timedelta) -> None:
        """A `HH:MM:SS` string parses into a timedelta, else zero."""

        assert translate._uptime_timedelta(value) == expected

    @patch("asusrouter.modules.clients.translate.datetime")
    def test_since_delta(self, mock_datetime: Any) -> None:
        """A duration is subtracted from now; empty input yields None."""

        mock_datetime.now.return_value = datetime(2023, 8, 15, tzinfo=UTC)

        result = translate._since_delta("48:00:15")  # 48 hours, 15 seconds
        assert result == datetime(2023, 8, 12, 23, 59, 45, tzinfo=UTC)

        assert translate._since_delta(None) is None
        assert translate._since_delta("") is None

    @pytest.mark.parametrize(
        ("macs", "types", "expected"),
        [
            # No lists, no rules
            (None, None, {}),
            # The first rule of a duplicate MAC wins
            (
                f"{_C1}>{_C1}",
                "1>2",
                {_C1: ARParentalControlType.TIME},
            ),
            # A missing type reads as UNKNOWN
            (
                f"{_C1}>{_C2}",
                "1",
                {
                    _C1: ARParentalControlType.TIME,
                    _C2: ARParentalControlType.UNKNOWN,
                },
            ),
            # An invalid MAC is skipped, positions stay aligned
            (
                f"bad>{_C2}",
                "1>2",
                {_C2: ARParentalControlType.BLOCK},
            ),
        ],
    )
    def test_rule_types(
        self, macs: Any, types: Any, expected: dict[str, Any]
    ) -> None:
        """Rule MACs map to their types from the parallel lists."""

        raw = {"MULTIFILTER_MAC": macs, "MULTIFILTER_ENABLE": types}

        assert translate.rule_types(raw) == {
            MacAddress(mac): type_ for mac, type_ in expected.items()
        }

    def test_rule_types_non_dict(self) -> None:
        """A non-dict reply has no rules."""

        assert translate.rule_types(None) == {}

    def test_clean_strips_trailing_space_keys(self) -> None:
        """Firmware trailing-space keys are normalized."""

        assert translate._clean({"conn_ts ": 1, "os_type ": 2}) == {
            "conn_ts": 1,
            "os_type": 2,
        }

    @pytest.mark.parametrize(
        ("value", "expected"),
        [("1", _MBIT), ("0", 0.0), ("", None), (None, None)],
        ids=["one", "zero", "empty", "none"],
    )
    def test_rate(self, value: Any, expected: float | None) -> None:
        """Mibit/s link rate converts to bits/s, empty -> None."""

        assert translate._rate(value) == expected

    def test_name_precedence(self) -> None:
        """NickName wins over name; empty across entries -> None."""

        assert translate._name({"name": "n", "nickName": "nick"}) == "nick"
        assert translate._name({"name": "n"}, {"nickName": "x"}) == "x"
        assert translate._name({"name": ""}, {}) is None

    def test_is_mesh_node(self) -> None:
        """amesh_isRe marks a mesh node."""

        assert translate._is_mesh_node({"amesh_isRe": "1"}) is True
        assert translate._is_mesh_node({"amesh_isRe": "0"}) is False
        assert translate._is_mesh_node({}) is False

    @pytest.mark.parametrize(
        ("value", "expected"),
        [("-45", -45), ("0", None), ("", None), (None, None)],
    )
    def test_signal(self, value: str | None, expected: int | None) -> None:
        """A zero signal is no measurement."""

        assert translate._signal(value) == expected

    def test_is_aiboard(self) -> None:
        """IsAiBoard marks the AI board."""

        assert translate._is_aiboard({"isAiBoard": "1"}) is True
        assert translate._is_aiboard({"isAiBoard": "0"}) is False
        assert translate._is_aiboard({}) is False

    @pytest.mark.parametrize(
        ("tag", "expected"),
        [
            ("5G", ARWiFiBand.BAND_5G1),
            ("5G1", ARWiFiBand.BAND_5G1),
            ("5G2", ARWiFiBand.BAND_5G2),
            ("6G1", ARWiFiBand.BAND_6G1),
            ("2G", ARWiFiBand.BAND_2G1),
            ("7G1", None),
            ("bad", None),
        ],
        ids=["5g", "5g1", "5g2", "6g1", "2g", "unknown_freq", "no_match"],
    )
    def test_tag_to_band(self, tag: str, expected: Any) -> None:
        """Band tags are 1-based; bare == first; junk -> None."""

        assert translate._tag_to_band(tag) is expected


class TestBuildClients:
    """Tests for build_clients."""

    def test_non_dict(self) -> None:
        """A non-dict payload yields no clients."""

        assert build_clients(None, make_identity(mac=_ROUTER)) == {}

    def test_skips_non_client_keys_and_bad_macs(self) -> None:
        """Maclist / ClientAPILevel / invalid entries are skipped."""

        raw = {
            "get_clientlist": {
                "maclist": ["x"],
                "ClientAPILevel": "7",
                "not-a-mac": {"mac": "not-a-mac"},
                "bad": "not-a-dict",
            }
        }

        assert build_clients(raw, make_identity(mac=_ROUTER)) == {}

    def test_excludes_mesh_node_and_router(self) -> None:
        """Mesh nodes and the router itself are not clients."""

        raw = {
            "get_clientlist": {
                _NODE: {"mac": _NODE, "amesh_isRe": "1", "isOnline": "1"},
                _ROUTER: {"mac": _ROUTER, "isOnline": "1"},
                _C1: {"mac": _C1, "isOnline": "1", "isWL": "0"},
            }
        }

        result = build_clients(raw, make_identity(mac=_ROUTER))

        assert list(result) == [MacAddress(_C1)]

    def test_db_only_client_is_offline(self) -> None:
        """A database-only MAC becomes an offline, connection-less client."""

        raw = {
            "get_clientlist_from_json_database": {
                _C2: {
                    "mac": _C2,
                    "name": "Old",
                    "vendor": "Acme",
                    "os_type": "3",
                    "amesh_isRe": "0",
                }
            }
        }

        client = build_clients(raw, make_identity(mac=_ROUTER))[
            MacAddress(_C2)
        ]

        assert client.online is False
        assert client.connection is None
        assert client.name == "Old"
        assert client.os_type == 3
        assert client.device_type is ARDeviceType.UNKNOWN

    def test_db_only_mesh_node_excluded(self) -> None:
        """A database-only mesh node is excluded too."""

        raw = {
            "get_clientlist_from_json_database": {
                _NODE: {"mac": _NODE, "amesh_isRe": "1"},
            }
        }

        assert build_clients(raw, make_identity(mac=_ROUTER)) == {}

    def test_excludes_topology_node_without_flag(self) -> None:
        """A topology node is excluded even when its entry lacks the flag."""

        identity = make_identity(mac=_ROUTER)
        identity.update_aimesh(
            ARAiMeshTopology(
                nodes={MacAddress(_NODE): ARAiMeshNode(mac=MacAddress(_NODE))}
            )
        )
        raw = {
            "get_clientlist": {
                _NODE: {"mac": _NODE, "isOnline": "1"},
                _C1: {"mac": _C1, "isOnline": "1", "isWL": "0"},
            },
            "get_clientlist_from_json_database": {_NODE: {"mac": _NODE}},
        }

        assert list(build_clients(raw, identity)) == [MacAddress(_C1)]

    def test_excludes_ai_board(self) -> None:
        """The AI board is excluded, its database entry too."""

        raw = {
            "get_clientlist": {
                _C2: {"mac": _C2, "isOnline": "1", "isAiBoard": "1"},
                _C1: {"mac": _C1, "isOnline": "1", "isWL": "0"},
            },
            "get_clientlist_from_json_database": {_C2: {"mac": _C2}},
        }

        assert list(build_clients(raw, make_identity(mac=_ROUTER))) == [
            MacAddress(_C1)
        ]

    def test_online_wireless_client_with_db_merge(self) -> None:
        """Online wireless client merges DB extras into the model."""

        raw = {
            "get_clientlist": {
                _C1: {
                    "mac": _C1,
                    "isOnline": "1",
                    "isWL": "2",
                    "rssi": "-46",
                    "curRx": "1",
                    "curTx": "0",
                    "ip": "192.168.1.5",
                    "ipMethod": "DHCP",
                    "internetState": "1",
                    "internetMode": "allow",
                    "amesh_papMac": _NODE,
                    "ssid": "Net",
                    "wlAuth": "WPA2-PSK",
                    "isGN": "",
                    "sdn_type": "MAINFH",
                    "mlo": "0",
                    "name": "PC",
                    "nickName": "MyPC",
                    "vendor": "Apple, Inc.",
                    "type": "5",
                }
            },
            "get_clientlist_from_json_database": {
                _C1: {
                    "mac": _C1,
                    "vendorclass": "Apple",
                    "os_type": "2",
                    "conn_ts": "1700000000",
                }
            },
        }

        client = build_clients(raw, make_identity(mac=_ROUTER))[
            MacAddress(_C1)
        ]

        assert client.online is True
        assert client.name == "MyPC"
        assert client.vendor == "Apple, Inc."
        assert client.vendor_class == "Apple"
        assert client.device_type is ARDeviceType.IP_CAM
        assert client.os_type == 2
        assert client.internet_mode is ARInternetMode.ALLOW

        conn = client.connection
        assert conn is not None
        assert conn.type is ARConnectionType.WIRELESS
        assert conn.ip == IpAddress("192.168.1.5")
        assert conn.ip_method is ARIPMethod.DHCP
        assert conn.internet_access is True
        assert conn.node == MacAddress(_NODE)
        assert conn.ssid == Ssid("Net")
        assert conn.sdn is ARNetworkType.MAINFH
        assert conn.security is ARWiFiAuth.WPA2_PSK
        assert conn.guest is False
        assert conn.mlo is False
        # The last access time of the database is not the start
        assert conn.connected_since is None
        assert len(conn.links) == 1
        link = conn.links[0]
        assert link.frequency is ARWiFiFrequency.FREQ_5G
        assert link.rssi == -46
        assert link.rx_speed == _MBIT
        assert link.tx_speed == 0.0


class TestConnection:
    """Tests for connection-specific behavior."""

    def _online(
        self,
        *,
        wifi: dict[ARWiFiBand, int] | None = None,
        db: dict[str, Any] | None = None,
        **extra: Any,
    ) -> ARClientConnection:
        raw: dict[str, Any] = {
            "get_clientlist": {_C1: {"mac": _C1, "isOnline": "1", **extra}}
        }
        if db is not None:
            raw["get_clientlist_from_json_database"] = {_C1: db}
        conn = build_clients(raw, make_identity(mac=_ROUTER, wifi=wifi))[
            MacAddress(_C1)
        ].connection
        assert conn is not None
        return conn

    def test_wired_has_no_links(self) -> None:
        """A wired client has WIRED type and no links."""

        conn = self._online(isWL="0", amesh_papMac="")

        assert conn.type is ARConnectionType.WIRED
        assert conn.links == []
        assert conn.mlo is False
        # empty papMac falls back to the router
        assert conn.node == MacAddress(_ROUTER)

    def test_guest_detection(self) -> None:
        """IsGN set with a non-main SDN type marks a guest."""

        assert (
            self._online(isWL="1", isGN="2", sdn_type="LEGACY").guest is True
        )
        assert (
            self._online(isWL="1", isGN="2", sdn_type="MAINFH").guest is False
        )

    def test_security_absent(self) -> None:
        """No wlAuth leaves security unset."""

        assert self._online(isWL="1").security is None

    @pytest.mark.parametrize(
        ("value", "band", "frequency"),
        [
            ("1", ARWiFiBand.BAND_2G1, ARWiFiFrequency.FREQ_2G),
            ("2", ARWiFiBand.BAND_5G1, ARWiFiFrequency.FREQ_5G),
            ("3", ARWiFiBand.BAND_5G2, ARWiFiFrequency.FREQ_5G),
            ("4", ARWiFiBand.BAND_6G1, ARWiFiFrequency.FREQ_6G),
            ("5", ARWiFiBand.BAND_6G2, ARWiFiFrequency.FREQ_6G),
        ],
    )
    def test_live_band(
        self, value: str, band: ARWiFiBand, frequency: ARWiFiFrequency
    ) -> None:
        """The live isWL names the band of a single link."""

        wifi = {ARWiFiBand.BAND_5G1: 1, ARWiFiBand.BAND_5G2: 2}
        link = self._online(wifi=wifi, isWL=value).links[0]

        assert link.band is band
        assert link.frequency is frequency

    @pytest.mark.parametrize(
        "wifi",
        [{ARWiFiBand.BAND_2G1: 0, ARWiFiBand.BAND_5G1: 1}, {}],
        ids=["dualband", "unknown-radios"],
    )
    def test_dualband_iswl_3_is_5g1(self, wifi: dict[ARWiFiBand, int]) -> None:
        """Without a second 5 GHz radio, isWL 3 is the first one."""

        link = self._online(wifi=wifi, isWL="3").links[0]

        assert link.band is ARWiFiBand.BAND_5G1
        assert link.frequency is ARWiFiFrequency.FREQ_5G

    @pytest.mark.parametrize(
        ("value", "frequency"),
        [("2", ARWiFiFrequency.FREQ_5G), ("3", ARWiFiFrequency.FREQ_5G)],
    )
    def test_db_wireless_frequency_only(
        self, value: str, frequency: ARWiFiFrequency
    ) -> None:
        """The database value gives only the frequency, never the band."""

        link = self._online(db={"mac": _C1, "wireless": value}).links[0]

        assert link.band is None
        assert link.frequency is frequency

    def test_unknown_iswl_no_links(self) -> None:
        """An unmappable isWL yields no links."""

        conn = self._online(isWL="9")

        assert conn.links == []

    @patch("asusrouter.modules.clients.translate.datetime")
    def test_wireless_connect_time(self, mock_datetime: Any) -> None:
        """The live connection duration gives connected_since."""

        mock_datetime.now.return_value = datetime(2023, 8, 15, tzinfo=UTC)

        conn = self._online(isWL="1", wlConnectTime="01:30:00")

        assert conn.connected_since == datetime(
            2023, 8, 14, 22, 30, tzinfo=UTC
        )
        assert conn.duration == timedelta(hours=1, minutes=30)

    @pytest.mark.parametrize(
        "extra",
        [
            pytest.param(
                {"isWL": "1", "wlConnectTime": "00:00:00"}, id="zero"
            ),
            pytest.param({"isWL": "1", "wlConnectTime": ""}, id="empty"),
            pytest.param({"isWL": "1"}, id="absent"),
            pytest.param(
                {"isWL": "0", "wlConnectTime": "01:00:00"}, id="wired"
            ),
        ],
    )
    def test_no_wireless_connect_time(self, extra: dict[str, str]) -> None:
        """A zero, empty or wired connection time is not read."""

        assert self._online(**extra).connected_since is None


class TestMLO:
    """Tests for multi-link (MLO) building."""

    def test_live_mlo_links(self) -> None:
        """Live mlo_links become one link per radio with metrics."""

        conn = build_clients(
            {
                "get_clientlist": {
                    _C1: {
                        "mac": _C1,
                        "isOnline": "1",
                        "isWL": "2",
                        "mlo": "1",
                        "mlo_links": {
                            "5G1": {
                                "mac": _C2,
                                "rssi": "-63",
                                "tx": "1",
                                "rx": "0",
                                "conn_time": "01:00:00",
                            },
                            "7G": {"mac": _C2, "rssi": "-70"},
                            "bad": "not-a-dict",
                        },
                    }
                }
            },
            make_identity(mac=_ROUTER),
        )[MacAddress(_C1)].connection

        assert conn is not None
        assert conn.mlo is True
        assert len(conn.links) == 2
        link = conn.links[0]
        assert link.band is ARWiFiBand.BAND_5G1
        assert link.frequency is ARWiFiFrequency.FREQ_5G
        assert link.mac == MacAddress(_C2)
        assert link.rssi == -63
        assert link.tx_speed == _MBIT
        assert isinstance(link.connected_since, datetime)
        # Unmapped radio -> no band, unknown frequency
        assert conn.links[1].band is None
        assert conn.links[1].frequency is ARWiFiFrequency.UNKNOWN

    @pytest.mark.parametrize(
        ("model", "tags"),
        [
            (None, ["6G1", "5G1", "5G2", "2G", "6G2", "7G"]),
            ("GT-BE98", ["6G1", "5G1", "5G2", "2G", "6G2", "7G"]),
            ("BQ16", ["6G1", "5G2", "5G1", "2G", "6G2", "7G"]),
            ("BQ16_PRO", ["6G1", "5G1", "6G2", "2G", "5G2", "7G"]),
            ("BT6", ["5G2", "5G1", "2G", "6G1", "6G2", "7G"]),
            ("BT8", ["5G2", "5G1", "2G", "6G1", "6G2", "7G"]),
            ("RT-BE95U", ["5G1", "6G1", "2G", "5G2", "6G2", "7G"]),
        ],
    )
    def test_mlo_links_order(self, model: str | None, tags: list[str]) -> None:
        """The main link of the model comes first, unlisted bands last."""

        raw = {
            "get_clientlist": {
                _C1: {
                    "mac": _C1,
                    "isOnline": "1",
                    "isWL": "2",
                    "mlo": "1",
                    "mlo_links": {
                        tag: {"mac": _C2}
                        for tag in ("2G", "5G1", "5G2", "6G1", "6G2", "7G")
                    },
                }
            }
        }

        conn = build_clients(raw, make_identity(mac=_ROUTER, model=model))[
            MacAddress(_C1)
        ].connection

        assert conn is not None
        assert [link.band for link in conn.links] == [
            translate._tag_to_band(tag) for tag in tags
        ]

    def test_links_without_mlo_flag(self) -> None:
        """The links are read without the flag, the client is not MLO."""

        raw = {
            "get_clientlist": {
                _C1: {
                    "mac": _C1,
                    "isOnline": "1",
                    "isWL": "4",
                    "mlo": "0",
                    "rssi": "0",
                    "mlo_links": {
                        "6G1": {"mac": _C2, "rssi": "-45", "mlo": "1"}
                    },
                }
            }
        }

        conn = build_clients(raw, make_identity(mac=_ROUTER))[
            MacAddress(_C1)
        ].connection

        assert conn is not None
        assert conn.mlo is False
        assert len(conn.links) == 1
        assert conn.links[0].band is ARWiFiBand.BAND_6G1
        assert conn.links[0].rssi == -45

    def test_offline_mlo_from_db_macs(self) -> None:
        """MLO without live links uses DB per-band MACs; junk is skipped."""

        raw = {
            "get_clientlist": {
                _C1: {"mac": _C1, "isOnline": "1", "isWL": "2", "mlo": "1"}
            },
            "get_clientlist_from_json_database": {
                _C1: {
                    "mac": _C1,
                    "mlo": "1",
                    "mlo_5G_mac": _C2,  # -> BAND_5G1
                    "mlo_5G2_mac": _NODE,  # -> BAND_5G2
                    "mlo_7G_mac": _C2,  # unmappable band -> skipped
                    "mlo_all_mac": f"<{_C2}",  # combined -> skipped
                    "vendor": "x",  # non-mlo field -> skipped
                }
            },
        }

        conn = build_clients(raw, make_identity(mac=_ROUTER))[
            MacAddress(_C1)
        ].connection

        assert conn is not None
        assert conn.mlo is True
        bands = {link.band for link in conn.links}
        assert bands == {ARWiFiBand.BAND_5G1, ARWiFiBand.BAND_5G2}

    def test_mlo_flagged_but_no_data_falls_back(self) -> None:
        """MLO flagged with no links/macs falls back to a single link."""

        conn = build_clients(
            {
                "get_clientlist": {
                    _C1: {
                        "mac": _C1,
                        "isOnline": "1",
                        "isWL": "1",
                        "mlo": "1",
                    }
                }
            },
            make_identity(mac=_ROUTER),
        )[MacAddress(_C1)].connection

        assert conn is not None
        assert len(conn.links) == 1
        assert conn.links[0].frequency is ARWiFiFrequency.FREQ_2G
