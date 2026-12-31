"""Tests for the AiMesh topology parsing."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.aimesh.capability import ARAiMeshFeature
from asusrouter.modules.aimesh.enums import ARAiMeshConnectionPriority
from asusrouter.modules.aimesh.topology import (
    ARAiMeshBackhaul,
    ARAiMeshMedium,
    ARAiMeshNode,
    ARAiMeshRadio,
    ARAiMeshRole,
    ARAiMeshTopology,
    ARAiMeshVif,
    _config_flag,
    _connection_priority,
    _dwb_band,
    _parse_vif_prefix,
    _preferred_parent,
    _translate_backhaul,
    _translate_band_units,
    _translate_node,
    _translate_ports,
    _translate_vifs,
    _wired_link_rate,
    translate_onboarding_status,
    translate_topology,
)
from asusrouter.modules.common.region import ARRegion
from asusrouter.modules.firmware import ARFirmware
from asusrouter.modules.ports.enums import ARPortSpeed
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import MacAddress, Ssid

_ROOT = "AA:00:00:00:00:00"
_WIRED = "BB:00:00:00:00:00"
_WL = "CC:00:00:00:00:00"
_AP5G = "AA:00:00:00:00:14"


def _root_raw() -> dict[str, Any]:
    """Build a root (CAP) node."""

    return {
        "mac": _ROOT,
        "alias": "Root",
        "model_name": "M1",
        "ui_model_name": "M1 UI",
        "product_id": "P1",
        "icon_model_name": "ICON1",
        "tcode": "US/01",
        "ip": "192.168.1.1",
        "fwver": "fw1",
        "newfwver": "fw2",
        "online": "1",
        "level": "0",
        "re_path": "0",
        "ap2g": "AA:00:00:00:00:10",
        "ap2g_fh": "AA:00:00:00:00:11",
        "ap2g_iot_fh": "AA:00:00:00:00:12",
        "ap2g_ssid": "S2",
        "ap2g_ssid_fh": "S2FH",
        "ap5g": _AP5G,
        "ap5g_fh": "AA:00:00:00:00:15",
        "ap6g": "AA:00:00:00:00:18",
        "apdwb": "AA:00:00:00:00:18",
        "dwb_band": "2",
        "band_info": {"0": {"unit": 0}, "1": {"unit": 1}, "4": {"unit": 2}},
        "wired_mac": [_WIRED],
        "capability": {
            "1": 95,
            "2": "1",
            "9": "1",
            "26": {
                "wifi_band": {
                    "band1": {
                        "band": "1",
                        "count": "2",
                        "vif": {
                            "wl0.1": {"type": "1", "prefix": "wl0.1"},
                            "wl0.4": {"type": "8", "prefix": "wl0.4"},
                        },
                    }
                }
            },
            "27": {
                "lan_port": {
                    "lan1": {
                        "label_name": "L1",
                        "max_rate": "2500",
                        "index": "1",
                    }
                }
            },
            "28": {
                "wan_port": {"wan1": {"label_name": "W0", "max_rate": "10000"}}
            },
        },
        "plc_status": {},
        "moca_status": {},
        "mlo_status": {"msta": "X"},
        "config": {"ctrl_led": {"led_val": "1"}},
    }


def _wl_raw() -> dict[str, Any]:
    """Build a wireless 5G-2 backhaul node."""

    return {
        "mac": _WL,
        "alias": "WL",
        "ui_model_name": "M2",
        "model_name": "M2_RAW",
        "product_id": "P2",
        "tcode": "EU/01",
        "online": "1",
        "level": "1",
        "re_path": "8",
        "band_num": "3",
        "ap2g": "CC:00:00:00:00:10",
        "ap5g": "CC:00:00:00:00:14",
        "ap5g1": "CC:00:00:00:00:18",
        "apdwb": "CC:00:00:00:00:18",
        "dwb_band": "2",
        "band_info": {"0": {"unit": 0}, "2": {"unit": 1}, "3": {"unit": 2}},
        "pap5g": _AP5G,
        "pap5g_ssid": "PARENT_SSID",
        "rssi5g": "-54",
        "sta5g": "CC:00:00:00:00:1A",
        "ap5g_ssid_fh": "FH5",
        "config": {
            "wireless": {"wl0_radio": "1", "wl1_radio": "1", "wl2_radio": "0"},
            "link_aggregation": {"lacp_enabled": "0"},
            "ctrl_led": {"led_val": "0"},
            "backhalctrl": {"amas_ethernet": "3"},
            "prefer_ap": {
                "amas_wlc_target_bssid": f"<{_ROOT}",
                "amas_wlc0_target_bssid": f"<{_ROOT}",
            },
        },
    }


def _wired_raw() -> dict[str, Any]:
    """Build a wired backhaul node."""

    return {
        "mac": _WIRED,
        "alias": "WIRED",
        "ui_model_name": "M3",
        "online": "1",
        "level": "0",
        "re_path": "1",
        "ap2g": "",
        "ap5g": "",
        "sta2g": "BB:00:00:00:00:91",
        "sta5g": "BB:00:00:00:00:94",
        "band_info": {"0": {"unit": 0}, "1": {"unit": 1}},
        "wired_port": {"wan_port": {"WAN 0": {"link_rate": "G"}}},
        "config": {"wireless": {"wl0_radio": "0", "wl1_radio": "0"}},
    }


class TestParseTopology:
    """Tests for translate_topology and the resulting graph."""

    def test_three_nodes(self) -> None:
        """The sample mesh resolves to root + two children."""

        topo = translate_topology([_root_raw(), _wl_raw(), _wired_raw()])

        assert len(topo.nodes) == 3
        root = topo.root()
        assert root is not None
        assert root.role is ARAiMeshRole.ROUTER
        assert root.backhaul is None

    def test_wireless_backhaul(self) -> None:
        """The wireless node resolves to a 5G-2 uplink to the root."""

        topo = translate_topology([_root_raw(), _wl_raw()])
        node = topo.get(_WL)

        assert node is not None
        bh = node.backhaul
        assert bh is not None
        assert bh.medium is ARAiMeshMedium.WIRELESS
        assert bh.band is ARWiFiBand.BAND_5G2
        assert bh.mac_parent == MacAddress(_ROOT)
        assert bh.rssi == -54
        assert bh.mac_sta == MacAddress("CC:00:00:00:00:1A")

    def test_wired_backhaul(self) -> None:
        """The wired node resolves via the parent's wired_mac list."""

        topo = translate_topology([_root_raw(), _wired_raw()])
        bh = topo.get(_WIRED).backhaul

        assert bh.medium is ARAiMeshMedium.WIRED
        assert bh.mac_parent == MacAddress(_ROOT)
        assert bh.mac_sta == MacAddress(_WIRED)
        assert bh.port == 1

    def test_root_radios_and_ports(self) -> None:
        """The root radios carry MACs, units, dwb and ports."""

        root = translate_topology([_root_raw()]).get(_ROOT)

        assert set(root.radios) == {
            ARWiFiBand.BAND_2G1,
            ARWiFiBand.BAND_5G1,
            ARWiFiBand.BAND_6G1,
        }
        r2 = root.radios[ARWiFiBand.BAND_2G1]
        assert r2.unit == 0
        assert r2.ssid == "S2"
        assert r2.mac_iot == MacAddress("AA:00:00:00:00:12")
        assert root.radios[ARWiFiBand.BAND_6G1].dwb is True
        assert len(root.ports) == 2
        assert any(p.is_wan and p.max_rate == 10000 for p in root.ports)

    def test_radio_on_from_config(self) -> None:
        """radio_on reflects the per-unit wireless config."""

        node = translate_topology([_wl_raw()]).get(_WL)

        assert node.radios[ARWiFiBand.BAND_5G1].state is True
        assert node.radios[ARWiFiBand.BAND_5G2].state is False

    def test_radios_off_still_present(self) -> None:
        """Radios listed in band_info are present even when off."""

        radios = translate_topology([_wired_raw()]).get(_WIRED).radios

        assert set(radios) == {ARWiFiBand.BAND_2G1, ARWiFiBand.BAND_5G1}
        radio = radios[ARWiFiBand.BAND_2G1]
        assert radio.mac_ap is None
        assert radio.state is False

    def test_radios_offline(self) -> None:
        """An offline node has no radios listed only in band_info."""

        raw = _wired_raw()
        raw["online"] = "0"
        # The router repeats the radios of the node before it
        raw["band_info"] = _root_raw()["band_info"]

        assert translate_topology([_root_raw(), raw]).get(_WIRED).radios == {}

        raw["ap2g"] = "BB:00:00:00:00:90"
        radios = translate_topology([_root_raw(), raw]).get(_WIRED).radios

        assert set(radios) == {ARWiFiBand.BAND_2G1}
        assert radios[ARWiFiBand.BAND_2G1].unit is None

    def test_radios_root_without_online(self) -> None:
        """The router keeps its radios without an online state."""

        raw = _root_raw()
        del raw["online"]

        root = translate_topology([raw]).get(_ROOT)

        assert root.radios[ARWiFiBand.BAND_6G1].unit == 2

    def test_radio_sta_mac(self) -> None:
        """Each radio carries its station MAC (even when off)."""

        radios = translate_topology([_wired_raw()]).get(_WIRED).radios

        assert radios[ARWiFiBand.BAND_2G1].mac_sta == MacAddress(
            "BB:00:00:00:00:91"
        )
        assert radios[ARWiFiBand.BAND_5G1].mac_sta == MacAddress(
            "BB:00:00:00:00:94"
        )

    def test_radio_sta_shared_per_frequency(self) -> None:
        """Both 5G radios share the single 5G station MAC."""

        radios = translate_topology([_wl_raw()]).get(_WL).radios
        sta = MacAddress("CC:00:00:00:00:1A")

        assert radios[ARWiFiBand.BAND_5G1].mac_sta == sta
        assert radios[ARWiFiBand.BAND_5G2].mac_sta == sta

    def test_raw_status_dicts_preserved(self) -> None:
        """plc/moca/mlo status dicts are stored raw (even empty)."""

        node = translate_topology([_root_raw()]).get(_ROOT)

        assert node.plc_status == {}
        assert node.moca_status == {}
        assert node.mlo_status == {"msta": "X"}


class TestOnboardingStatus:
    """Tests for the onboarding status + topology wiring."""

    def test_translate(self) -> None:
        """Onboarding status fields decode to ints/bool."""

        status = translate_onboarding_status(
            {
                "cfg_ready": "1",
                "cfg_re_maxnum": "16",
                "cfg_recount": "2",
                "cfg_obrssi": "-20",
                "cfg_wifi_quality": "-65",
                "cfg_ui_obmodel": "RT-AX88U",
            }
        )

        assert status.ready is True
        assert status.re_maxnum == 16
        assert status.re_count == 2
        assert status.rssi == -20
        assert status.wifi_quality == -65
        assert status.model == "RT-AX88U"

    def test_translate_empty(self) -> None:
        """Non-dict input yields a default status."""

        status = translate_onboarding_status("x")

        assert status.ready is False
        assert status.re_maxnum is None

    def test_topology_carries_status(self) -> None:
        """translate_topology attaches the onboarding status."""

        status = translate_onboarding_status({"cfg_ready": "1"})
        topo = translate_topology([], status=status)

        assert topo.status.ready is True

    def test_topology_defaults(self) -> None:
        """Without args the status is default."""

        topo = translate_topology([])

        assert topo.status.ready is False

    @pytest.mark.parametrize(
        "data", [None, "x", 5, {}], ids=["none", "str", "int", "dict"]
    )
    def test_unusable_input(self, data: Any) -> None:
        """Non-list input yields an empty topology."""

        assert translate_topology(data).nodes == {}

    def test_skips_non_dict_and_macless(self) -> None:
        """Non-dict entries and nodes without a MAC are skipped."""

        topo = translate_topology(["x", {"alias": "no-mac"}, _root_raw()])

        assert list(topo.nodes) == [MacAddress(_ROOT)]


_FW_NEW = ARFirmware.from_string("3.0.0.4.388_24386-g1a2b3c4")
_FW_OLD = ARFirmware.from_string("3.0.0.4.388_24346-g1a2b3c4")
_FW_OLDER = ARFirmware.from_string("3.0.0.4.388_24000-g1a2b3c4")
_OFFERED: dict[str, Any] = {
    "firmware": _FW_OLD,
    "firmware_available": _FW_NEW,
    "firmware_update": True,
    "online": True,
}


_2G = ARWiFiBand.BAND_2G1
_5G1 = ARWiFiBand.BAND_5G1
_5G2 = ARWiFiBand.BAND_5G2
_BANDS = (_2G, _5G1, _5G2, ARWiFiBand.BAND_6G1)


def _backhaul(
    medium: ARAiMeshMedium, band: ARWiFiBand | None = None
) -> ARAiMeshBackhaul:
    """Build a backhaul."""

    return ARAiMeshBackhaul(medium=medium, band=band)


class TestTopologyHelpers:
    """Tests for the ARAiMeshTopology reconstruction helpers."""

    def _topo(self) -> ARAiMeshTopology:
        return translate_topology([_root_raw(), _wl_raw(), _wired_raw()])

    def test_get_and_macs(self) -> None:
        """Get resolves a node; macs lists all."""

        topo = self._topo()
        assert topo.get(_ROOT).mac == MacAddress(_ROOT)
        assert topo.get("bad") is None
        assert len(topo.macs()) == 3

    @pytest.mark.parametrize(
        ("other", "expected"),
        [
            ({}, True),
            ({"firmware_available": _FW_OLD}, True),
            ({"firmware_available": _FW_NEW}, False),
            ({"firmware_available": _FW_OLDER}, False),
            ({"firmware_available": _FW_NEW, "online": False}, True),
            (
                {
                    "firmware_available": _FW_NEW,
                    "online": False,
                    "role": ARAiMeshRole.ROUTER,
                },
                False,
            ),
        ],
        ids=["none", "same", "newer", "older", "offline", "router"],
    )
    def test_is_only_update(
        self, other: dict[str, Any], expected: bool
    ) -> None:
        """Any other offer in the group counts, not of an offline node."""

        node, second = MacAddress(_WL), MacAddress(_WIRED)
        topo = ARAiMeshTopology(
            nodes={
                node: ARAiMeshNode(mac=node, **_OFFERED),
                second: ARAiMeshNode(
                    mac=second, **{"firmware": _FW_OLD, "online": True} | other
                ),
            }
        )

        assert topo.is_only_update(node) is expected

    @pytest.mark.parametrize(
        ("band", "changes", "expected"),
        [
            (ARWiFiBand.BAND_2G1, {}, True),
            # Known, but the node cannot switch it
            (ARWiFiBand.BAND_5G1, {}, False),
            (ARWiFiBand.BAND_6G1, {}, False),
            (ARWiFiBand.BAND_2G1, {"role": ARAiMeshRole.ROUTER}, False),
            (
                ARWiFiBand.BAND_2G1,
                {"radios": {_2G: ARAiMeshRadio(band=_2G, unit=0)}},
                False,
            ),
            (
                ARWiFiBand.BAND_2G1,
                {"radios": {_2G: ARAiMeshRadio(band=_2G, state=True)}},
                False,
            ),
        ],
        ids=["yes", "no_feature", "no_radio", "router", "no_state", "no_unit"],
    )
    def test_get_switchable_radio(
        self, band: ARWiFiBand, changes: dict[str, Any], expected: bool
    ) -> None:
        """A radio needs its feature, unit and state."""

        node = ARAiMeshNode(
            mac=MacAddress(_WL),
            **{
                "role": ARAiMeshRole.NODE,
                "features": frozenset({ARAiMeshFeature.WIFI_RADIO_0}),
                "radios": {
                    item: ARAiMeshRadio(band=item, unit=unit, state=False)
                    for unit, item in enumerate((_2G, ARWiFiBand.BAND_5G1))
                },
            }
            | changes,
        )

        radio = node.get_switchable_radio(band)

        assert radio is (node.radios[band] if expected else None)

    @pytest.mark.parametrize(
        ("band", "role", "expected"),
        [
            (_2G, ARAiMeshRole.NODE, True),
            (_5G1, ARAiMeshRole.NODE, False),
            (ARWiFiBand.UNKNOWN, ARAiMeshRole.NODE, False),
            (_2G, ARAiMeshRole.ROUTER, False),
        ],
    )
    def test_can_switch_radio(
        self, band: ARWiFiBand, role: ARAiMeshRole, expected: bool
    ) -> None:
        """An offline node keeps its features, not its radios."""

        node = ARAiMeshNode(
            mac=MacAddress(_WL),
            role=role,
            features=frozenset({ARAiMeshFeature.WIFI_RADIO_0}),
        )

        assert node.can_switch_radio(band) is expected
        assert node.get_switchable_radio(band) is None

    @pytest.mark.parametrize(
        ("backhaul", "used"),
        [
            (_backhaul(ARAiMeshMedium.WIRED), ()),
            (_backhaul(ARAiMeshMedium.MOCA), ()),
            (_backhaul(ARAiMeshMedium.WIRELESS, _2G), (_2G,)),
            # Which of two radios of a frequency is used is not certain
            (_backhaul(ARAiMeshMedium.WIRELESS, _5G2), (_5G1, _5G2)),
            (_backhaul(ARAiMeshMedium.WIRELESS), _BANDS),
            (_backhaul(ARAiMeshMedium.MLO), _BANDS),
            (None, _BANDS),
        ],
        ids=["wired", "moca", "2g", "5g", "no_band", "mlo", "unknown"],
    )
    def test_is_radio_in_use(
        self, backhaul: Any, used: tuple[ARWiFiBand, ...]
    ) -> None:
        """The radios a wireless backhaul can run over are in use."""

        mac = MacAddress(_WL)
        node = ARAiMeshNode(mac=mac, online=True, backhaul=backhaul)
        topo = ARAiMeshTopology(nodes={mac: node})

        assert [
            band for band in _BANDS if topo.is_radio_in_use(mac, band)
        ] == list(used)

    def test_is_radio_in_use_unknown_node(self) -> None:
        """An unknown node has no radios."""

        assert not ARAiMeshTopology().is_radio_in_use(_WL, _2G)

    @pytest.mark.parametrize(
        ("child", "expected"),
        [
            ({}, True),
            ({"online": False}, False),
            ({"backhaul": None}, False),
            ({"backhaul": _backhaul(ARAiMeshMedium.WIRED)}, False),
            ({"backhaul": _backhaul(ARAiMeshMedium.WIRELESS, _2G)}, False),
            # Connected to the router
            ({"parent": _ROOT}, False),
            # A parent not found is closer to the router
            ({"parent": None, "level": 2}, True),
            ({"parent": None, "level": 1}, False),
        ],
        ids=[
            "child",
            "offline",
            "unknown",
            "wired",
            "other_band",
            "other_parent",
            "deeper",
            "same_level",
        ],
    )
    def test_is_radio_in_use_child(
        self, child: dict[str, Any], expected: bool
    ) -> None:
        """A radio can carry the connection of a node behind it."""

        root, mac, other = map(MacAddress, (_ROOT, _WIRED, _WL))
        changes = dict(child)
        backhaul = _backhaul(ARAiMeshMedium.WIRELESS, _5G1)
        parent = changes.pop("parent", _WIRED)
        backhaul.mac_parent = None if parent is None else MacAddress(parent)
        topo = ARAiMeshTopology(
            nodes={
                root: ARAiMeshNode(mac=root, online=True),
                mac: ARAiMeshNode(
                    mac=mac,
                    online=True,
                    level=1,
                    backhaul=_backhaul(ARAiMeshMedium.WIRED),
                ),
                other: ARAiMeshNode(
                    mac=other,
                    **{"online": True, "backhaul": backhaul} | changes,
                ),
            }
        )

        assert topo.is_radio_in_use(mac, _5G1) is expected

    @pytest.mark.parametrize(
        "changes",
        [
            {"firmware_update": False},
            {"online": False},
            {"role": ARAiMeshRole.ROUTER},
        ],
        ids=["up_to_date", "offline", "router"],
    )
    def test_is_only_update_not_offered(self, changes: dict[str, Any]) -> None:
        """Only an online node with an update can be updated."""

        mac = MacAddress(_WL)
        topo = ARAiMeshTopology(
            nodes={mac: ARAiMeshNode(mac=mac, **_OFFERED | changes)}
        )

        assert topo.is_only_update(mac) is False
        assert topo.is_only_update(_WIRED) is False

    def test_parent_and_children(self) -> None:
        """Parent/children resolve across the star."""

        topo = self._topo()
        assert topo.parent(_WL).mac == MacAddress(_ROOT)
        assert {c.mac for c in topo.children(_ROOT)} == {
            MacAddress(_WL),
            MacAddress(_WIRED),
        }

    def test_parent_edge_cases(self) -> None:
        """Parent is None for root and unknown nodes."""

        topo = self._topo()
        assert topo.parent(_ROOT) is None
        assert topo.parent("bad") is None
        assert topo.children("bad") == []

    def test_descendants_cycle(self) -> None:
        """A parent cycle does not loop; the start node is not repeated."""

        one, two = MacAddress(_WL), MacAddress(_WIRED)
        wired = ARAiMeshMedium.WIRED
        topo = ARAiMeshTopology(
            nodes={
                one: ARAiMeshNode(
                    mac=one, backhaul=ARAiMeshBackhaul(wired, mac_parent=two)
                ),
                two: ARAiMeshNode(
                    mac=two, backhaul=ARAiMeshBackhaul(wired, mac_parent=one)
                ),
            }
        )

        assert [n.mac for n in topo.descendants(one)] == [two]

    def test_descendants_and_path(self) -> None:
        """Descendants gather the subtree; path climbs to root."""

        topo = self._topo()
        assert {d.mac for d in topo.descendants(_ROOT)} == {
            MacAddress(_WL),
            MacAddress(_WIRED),
        }
        assert [n.mac for n in topo.path_to_root(_WL)] == [
            MacAddress(_WL),
            MacAddress(_ROOT),
        ]

    def test_root_absent(self) -> None:
        """A mesh without a router returns no root."""

        assert ARAiMeshTopology().root() is None


class TestBackhaulBranches:
    """Targeted tests for the backhaul medium/band branches."""

    @pytest.mark.parametrize(
        ("re_path", "raw", "nodes", "band", "parent"),
        [
            (
                2,
                {"mac": _WL, "re_path": "2", "pap2g": "P", "sta2g": _WL},
                [{"mac": _ROOT, "ap2g": "P"}],
                ARWiFiBand.BAND_2G1,
                _ROOT,
            ),
            (
                128,
                {"mac": _WL, "re_path": "128", "pap6g": "P", "sta6g": _WL},
                [{"mac": _ROOT, "ap6g1": "P"}],
                ARWiFiBand.BAND_6G1,
                _ROOT,
            ),
            (8, {"mac": _WL, "re_path": "8"}, [], ARWiFiBand.BAND_5G1, None),
        ],
        ids=["2g", "6g", "5g_primary"],
    )
    def test_band(
        self,
        re_path: int,
        raw: dict[str, Any],
        nodes: list[dict[str, Any]],
        band: ARWiFiBand,
        parent: str | None,
    ) -> None:
        """re_path resolves the uplink band (and parent when listed)."""

        bh = _translate_backhaul(raw, re_path, nodes)
        assert bh.band is band
        assert bh.mac_parent == MacAddress.from_value_safe(parent)

    @pytest.mark.parametrize(
        "raw",
        [
            {"mac": _WL, "wired_mac": [_WL]},
            {"mac": _WL, "pap2g": "P", "ap2g": "P", "sta2g": _WL},
        ],
        ids=["wired", "wireless"],
    )
    def test_never_own_parent(self, raw: dict[str, Any]) -> None:
        """A node listing its own MAC/BSSID is not its own parent."""

        re_path = 2 if "pap2g" in raw else 1
        bh = _translate_backhaul(raw, re_path, [raw])
        assert bh.mac_parent is None

    def test_mlo(self) -> None:
        """re_path 512 resolves an MLO uplink."""

        raw = {"mac": _WL, "papmlo": _ROOT, "mlo_status": {"msta": _WL}}
        bh = _translate_backhaul(raw, 512, [])
        assert bh.medium is ARAiMeshMedium.MLO
        assert bh.mac_parent == MacAddress(_ROOT)
        assert bh.mac_sta == MacAddress(_WL)

    @pytest.mark.parametrize(
        ("field", "medium"),
        [
            ("plc_status", ARAiMeshMedium.PLC),
            ("moca_status", ARAiMeshMedium.MOCA),
        ],
    )
    def test_wired_medium(self, field: str, medium: ARAiMeshMedium) -> None:
        """Powerline/MoCA refine the wired medium."""

        bh = _translate_backhaul({"mac": _WIRED, field: {"x": 1}}, 1, [])
        assert bh.medium is medium

    def test_unknown_re_path(self) -> None:
        """An unknown re_path yields no backhaul."""

        assert _translate_backhaul({"mac": _WL}, 999, []) is None

    def test_parent_not_found(self) -> None:
        """No matching parent leaves parent None."""

        bh = _translate_backhaul(
            {"mac": _WL, "re_path": "2", "pap2g": "P"}, 2, []
        )
        assert bh.mac_parent is None
        bh_wired = _translate_backhaul({"mac": _WL}, 1, [])
        assert bh_wired.mac_parent is None

    @pytest.mark.parametrize(
        ("re_path", "pap", "ap"),
        [
            (2, "pap2g", "ap2g_fh"),
            (4, "pap5g", "ap5g_fh"),
            (4, "pap5g", "ap5g1_fh"),
            (128, "pap6g", "ap6g_fh"),
            (128, "pap6g", "ap6g1_fh"),
        ],
    )
    def test_wireless_parent_fronthaul(
        self, re_path: int, pap: str, ap: str
    ) -> None:
        """A fronthaul BSSID resolves the wireless parent."""

        bh = _translate_backhaul(
            {"mac": _WL, pap: "P"}, re_path, [{"mac": _ROOT, ap: "P"}]
        )
        assert bh.mac_parent == MacAddress(_ROOT)

    def test_wireless_parent_fronthaul_last(self) -> None:
        """A node repeating the fronthaul BSSID of the parent is skipped."""

        nodes = [
            {"mac": _WIRED, "ap5g": "N", "ap5g_fh": "P"},
            {"mac": _ROOT, "ap5g": "P", "ap5g_fh": "P"},
        ]
        bh = _translate_backhaul({"mac": _WL, "pap5g": "P"}, 4, nodes)
        assert bh.mac_parent == MacAddress(_ROOT)

    def test_wireless_parent_empty_pap(self) -> None:
        """An empty pap leaves the wireless parent None."""

        bh = _translate_backhaul(
            {"mac": _WL, "re_path": "2", "pap2g": ""}, 2, []
        )
        assert bh.mac_parent is None


class TestSmallHelpers:
    """Tests for band-unit and port helpers and _translate_node."""

    @pytest.mark.parametrize(
        ("band_info", "expected"),
        [
            ("x", {}),
            ({"0": {"unit": 0}, "9": {"unit": 5}}, {"2g": 0}),
            ({"0": "x"}, {}),
            ({"0": {"unit": "bad"}}, {}),
        ],
        ids=["not_dict", "known_unknown_index", "info_not_dict", "no_unit"],
    )
    def test_band_units(
        self, band_info: Any, expected: dict[str, int]
    ) -> None:
        """band_info decodes to AP-suffix -> unit."""

        assert _translate_band_units({"band_info": band_info}) == expected

    @pytest.mark.parametrize(
        "capability",
        [
            "x",
            {},
            {"27": "x"},
            {"27": {"lan_port": "x"}},
            {"27": {"lan_port": {"l": "x"}}},
        ],
        ids=[
            "not_dict",
            "empty",
            "section_not_dict",
            "group_not_dict",
            "info_not_dict",
        ],
    )
    def test_ports_empty(self, capability: Any) -> None:
        """Malformed capability yields no ports."""

        assert _translate_ports({"capability": capability}) == []

    def test_node_requires_mac(self) -> None:
        """A node without a MAC is dropped."""

        assert _translate_node({"alias": "x"}, [], root=False) is None

    def test_node_dataclasses(self) -> None:
        """Dataclasses are constructible and typed."""

        node = ARAiMeshNode(mac=MacAddress(_ROOT))
        assert isinstance(node.backhaul, type(None))
        assert isinstance(node.firmware, ARFirmware)
        bh = ARAiMeshBackhaul(medium=ARAiMeshMedium.WIRED)
        assert bh.band is None


class TestTypedFields:
    """Tests for the strongly-typed node fields."""

    def test_alias_mac_is_wrapped(self) -> None:
        """An alias that is a MAC becomes a MacAddress."""

        raw = _root_raw()
        raw["alias"] = "AA:00:00:00:00:99"

        alias = translate_topology([raw]).get(_ROOT).alias

        assert isinstance(alias, MacAddress)
        assert alias == MacAddress("AA:00:00:00:00:99")

    def test_alias_plain_string(self) -> None:
        """A non-MAC alias stays a plain string."""

        alias = translate_topology([_root_raw()]).get(_ROOT).alias

        assert alias == "Root"
        assert not isinstance(alias, MacAddress)

    def test_alias_absent(self) -> None:
        """A missing alias is None."""

        raw = _root_raw()
        del raw["alias"]

        assert translate_topology([raw]).get(_ROOT).alias is None

    def test_firmware_typed(self) -> None:
        """Firmware fields are parsed into ARFirmware."""

        node = translate_topology([_root_raw()]).get(_ROOT)

        assert isinstance(node.firmware, ARFirmware)
        assert isinstance(node.firmware_available, ARFirmware)

    def test_firmware_update_true(self) -> None:
        """firmware_update is set when a newer version is available."""

        raw = _root_raw()
        raw["fwver"] = "3.0.0.6.102_40456"
        raw["newfwver"] = "3.0.0.6.102_40537"

        assert translate_topology([raw]).get(_ROOT).firmware_update is True

    @pytest.mark.parametrize(
        ("available", "expected"),
        [
            ("3.0.0.6.102_40537", "3.0.0.6.102_40537"),
            ("3.0.0.6.102_40000", "3.0.0.6.102_40456"),
        ],
        ids=["update", "up_to_date"],
    )
    def test_latest(self, available: str, expected: str) -> None:
        """The latest firmware is the available one only when newer."""

        raw = _root_raw()
        raw["fwver"] = "3.0.0.6.102_40456"
        raw["newfwver"] = available

        latest = translate_topology([raw]).get(_ROOT).latest

        assert latest == ARFirmware.from_string(expected)

    def test_firmware_update_false_on_invalid(self) -> None:
        """Unparseable versions yield no update."""

        # _root_raw has fwver/newfwver `fw1`/`fw2` (not valid versions)
        assert (
            translate_topology([_root_raw()]).get(_ROOT).firmware_update
            is False
        )

    def test_port_speed_typed(self) -> None:
        """Port max_rate is an ARPortSpeed member."""

        ports = translate_topology([_root_raw()]).get(_ROOT).ports
        wan = next(p for p in ports if p.is_wan)

        assert wan.max_rate is ARPortSpeed.MBPS_10000


class TestEnrichedFields:
    """Tests for the extended node/radio/backhaul fields."""

    def test_model_fields(self) -> None:
        """Model maps product_id/model_name/ui_model_name + icon."""

        node = translate_topology([_root_raw()]).get(_ROOT)

        assert node.model == "P1"
        assert node.model_original == "M1"
        assert node.model_display == "M1 UI"
        assert node.icon == "ICON1"

    def test_region(self) -> None:
        """Tcode resolves to region + area."""

        node = translate_topology([_root_raw()]).get(_ROOT)

        assert node.region is ARRegion.US
        assert node.region_area == 1

    def test_led_and_dwb(self) -> None:
        """Led decodes and dwb resolves to the dedicated band."""

        node = translate_topology([_root_raw()]).get(_ROOT)

        assert node.led is True
        assert node.dwb is ARWiFiBand.BAND_6G1

    def test_radio_fh_ssid(self) -> None:
        """Fronthaul SSID is captured per radio."""

        radio = (
            translate_topology([_root_raw()])
            .get(_ROOT)
            .radios[ARWiFiBand.BAND_2G1]
        )

        assert radio.ssid == Ssid("S2")
        assert radio.ssid_fh == Ssid("S2FH")

    def test_wireless_node_config(self) -> None:
        """The wireless node decodes lacp, led and preferred parent."""

        node = translate_topology([_root_raw(), _wl_raw()]).get(_WL)

        assert node.lacp is False
        assert node.led is False
        assert node.connection_priority is ARAiMeshConnectionPriority.AUTO
        assert node.preferred_parent == MacAddress(_ROOT)

    def test_backhaul_parent_ssid(self) -> None:
        """Wireless backhaul carries the parent SSID."""

        node = translate_topology([_root_raw(), _wl_raw()]).get(_WL)

        assert node.backhaul.ssid_parent == Ssid("PARENT_SSID")

    def test_wired_link_rate(self) -> None:
        """Wired backhaul link rate maps the letter code to ARPortSpeed."""

        node = translate_topology([_root_raw(), _wired_raw()]).get(_WIRED)

        assert node.backhaul.link_rate is ARPortSpeed.MBPS_1000

    def test_consumed_capability_stripped(self) -> None:
        """Decoded keys drop; only the unknown index `9` is kept raw."""

        node = translate_topology([_root_raw()]).get(_ROOT)

        assert node.capability == {"9": "1"}
        assert "27" not in node.capability
        assert "28" not in node.capability

    def test_consumed_config_stripped(self) -> None:
        """The decoded preferred parent section drops from the raw config."""

        node = translate_topology([_root_raw(), _wl_raw()]).get(_WL)

        assert node.config is not None
        assert "prefer_ap" not in node.config
        assert "ctrl_led" in node.config

    def test_config_all_consumed_is_none(self) -> None:
        """Config with only decoded sections becomes None."""

        raw = _wl_raw()
        raw["config"] = {"prefer_ap": {"amas_wlc_target_bssid": f"<{_ROOT}"}}

        node = translate_topology([_root_raw(), raw]).get(_WL)

        assert node.preferred_parent == MacAddress(_ROOT)
        assert node.config is None

    def test_capability_all_consumed_is_none(self) -> None:
        """Capability with only decoded keys becomes None."""

        raw = _root_raw()
        raw["capability"] = {"27": {"lan_port": {}}, "28": {"wan_port": {}}}

        assert translate_topology([raw]).get(_ROOT).capability is None

    def test_virtual_if(self) -> None:
        """Capability 26 decodes per-band vifs with the free flag."""

        node = translate_topology([_root_raw()]).get(_ROOT)
        vifs = node.virtual_if[ARWiFiBand.BAND_2G1]

        assert list(vifs) == [1, 4]
        assert [(v.index, v.type, v.free) for v in vifs.values()] == [
            (1, 1, True),
            (4, 8, False),
        ]

    def test_features_decoded(self) -> None:
        """Capability bits become node features."""

        node = translate_topology([_root_raw()]).get(_ROOT)

        assert ARAiMeshFeature.MANUAL_REBOOT in node.features
        assert ARAiMeshFeature.LED_AURA in node.features

    def test_fully_mapped_capability_stripped(self) -> None:
        """Fully-mapped indices drop; unknown index 9 stays."""

        node = translate_topology([_root_raw()]).get(_ROOT)

        assert "1" not in node.capability
        assert "2" not in node.capability
        assert node.capability == {"9": "1"}


class TestVifHelpers:
    """Tests for the vif helpers."""

    @pytest.mark.parametrize(
        ("prefix", "expected"),
        [("wl0.1", (0, 1)), ("wl2.7", (2, 7)), ("bad", (None, None))],
        ids=["unit0", "unit2", "bad"],
    )
    def test_parse_vif_prefix(
        self, prefix: str, expected: tuple[int | None, int | None]
    ) -> None:
        """The vif prefix splits into unit and index."""

        assert _parse_vif_prefix(prefix) == expected

    @pytest.mark.parametrize(
        "capability",
        ["x", {}, {"26": "x"}, {"26": {"wifi_band": "x"}}],
        ids=["not_dict", "empty", "cap_not_dict", "band_not_dict"],
    )
    def test_translate_vifs_empty(self, capability: Any) -> None:
        """Malformed capability 26 yields no vifs."""

        assert _translate_vifs({"capability": capability}, {}) == {}

    def test_translate_vifs_skips_bad_entries(self) -> None:
        """Non-dict bands/vifs and unparseable entries are skipped."""

        raw = {
            "capability": {
                "26": {
                    "wifi_band": {
                        "bad": "x",
                        "band1": {"vif": "x"},
                        "band2": {
                            "vif": {
                                "wl0.1": "x",
                                "bad": {"type": "1"},
                                "wl0.2": {"type": "x"},
                            }
                        },
                    }
                }
            }
        }

        assert _translate_vifs(raw, {}) == {}

    def test_vif_unknown_band(self) -> None:
        """A vif whose unit has no band maps to UNKNOWN."""

        raw = {
            "capability": {
                "26": {"wifi_band": {"b": {"vif": {"wl9.1": {"type": "1"}}}}}
            }
        }

        vifs = _translate_vifs(raw, {})
        assert list(vifs) == [ARWiFiBand.UNKNOWN]
        assert vifs[ARWiFiBand.UNKNOWN] == {1: ARAiMeshVif(1, 1, free=True)}

    def test_vif_unknown_band_same_index(self) -> None:
        """Units without a band share UNKNOWN, the first index wins."""

        raw = {
            "capability": {
                "26": {
                    "wifi_band": {
                        "b": {
                            "vif": {
                                "wl8.1": {"type": "1"},
                                "wl9.1": {"type": "8"},
                            }
                        }
                    }
                }
            }
        }
        vifs = _translate_vifs(raw, {})
        assert vifs[ARWiFiBand.UNKNOWN] == {1: ARAiMeshVif(1, 1, free=True)}


class TestEnrichmentHelpers:
    """Tests for the enrichment helper edge cases."""

    def test_config_flag_missing(self) -> None:
        """Missing section or key yields None."""

        assert _config_flag({}, "ctrl_led", "led_val") is None
        assert _config_flag({"ctrl_led": {}}, "ctrl_led", "led_val") is None

    @pytest.mark.parametrize(
        ("config", "expected"),
        [
            ({}, None),
            ({"backhalctrl": "x"}, None),
            ({"backhalctrl": {}}, None),
            (
                {"backhalctrl": {"amas_ethernet": "1"}},
                ARAiMeshConnectionPriority.WIFI_ONLY,
            ),
            (
                {"backhalctrl": {"amas_ethernet": "2"}},
                ARAiMeshConnectionPriority.ETHERNET,
            ),
            (
                {"backhalctrl": {"amas_ethernet": "200"}},
                ARAiMeshConnectionPriority.WIFI_5G,
            ),
            (
                {"backhalctrl": {"amas_ethernet": "41"}},
                ARAiMeshConnectionPriority.UNKNOWN,
            ),
        ],
    )
    def test_connection_priority(
        self,
        config: dict[str, Any],
        expected: ARAiMeshConnectionPriority | None,
    ) -> None:
        """The backhaul priority reads exact FW values only."""

        assert _connection_priority(config) == expected

    @pytest.mark.parametrize(
        "config",
        [{}, {"prefer_ap": {}}, {"prefer_ap": {"amas_wlc_target_bssid": 5}}],
        ids=["no_section", "no_key", "not_str"],
    )
    def test_preferred_parent_absent(self, config: dict[str, Any]) -> None:
        """A missing/invalid preferred BSSID yields None."""

        assert _preferred_parent(config) is None

    @pytest.mark.parametrize("dwb", [None, "-1"], ids=["absent", "disabled"])
    def test_dwb_absent(self, dwb: Any) -> None:
        """No dedicated backhaul band yields None."""

        raw = {"dwb_band": dwb} if dwb is not None else {}
        assert _dwb_band(raw, {}) is None

    @pytest.mark.parametrize(
        "raw",
        [{}, {"wired_port": "x"}, {"wired_port": {"wan_port": {"p": {}}}}],
        ids=["no_port", "not_dict", "no_rate"],
    )
    def test_wired_link_rate_unknown(self, raw: dict[str, Any]) -> None:
        """Missing wired link rate is UNKNOWN."""

        assert _wired_link_rate(raw) is ARPortSpeed.UNKNOWN


class TestRouterRole:
    """Tests for telling the router apart from the nodes."""

    def _offline_raw(self) -> dict[str, Any]:
        """Build an offline node, reported with `re_path` 0."""

        return {"mac": _WIRED, "online": "0", "level": "0", "re_path": "0"}

    def test_first_entry_is_router(self) -> None:
        """Only the first entry is the router, every other one a node."""

        topo = translate_topology(
            [_root_raw(), _wl_raw(), self._offline_raw()]
        )

        assert topo.get(_ROOT).role is ARAiMeshRole.ROUTER
        assert topo.get(_WL).role is ARAiMeshRole.NODE
        assert topo.get(_WIRED).role is ARAiMeshRole.NODE

    def test_offline_node_not_root(self) -> None:
        """An offline node listed first among nodes is never the root."""

        topo = translate_topology([_root_raw(), self._offline_raw()])

        assert topo.root() is topo.get(_ROOT)
        assert topo.get(_WIRED).backhaul is None

    def test_router_has_no_backhaul(self) -> None:
        """The router has no uplink, whatever its `re_path`."""

        raw = _wl_raw()

        node = _translate_node(raw, [raw], root=True)

        assert node is not None
        assert node.role is ARAiMeshRole.ROUTER
        assert node.backhaul is None


class TestOnline:
    """Tests for the online node count."""

    @pytest.mark.parametrize(
        ("online", "expected"),
        [(("1", "1", "1"), 3), (("1", "0", "1"), 2), (("0", "0", "0"), 0)],
    )
    def test_count(self, online: tuple[str, ...], expected: int) -> None:
        """Every online node counts, the router included."""

        raws = [_root_raw(), _wl_raw(), _wired_raw()]
        for raw, value in zip(raws, online, strict=True):
            raw["online"] = value

        assert translate_topology(raws).online == expected

    def test_empty(self) -> None:
        """An empty topology has no online nodes."""

        assert ARAiMeshTopology().online == 0
