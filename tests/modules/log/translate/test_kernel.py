"""Tests for the kernel event translation."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.kernel import PATTERNS, AREventKernel
from asusrouter.modules.ports.enums import ARPortSpeed
from asusrouter.tools.identifiers import MacAddress
from tests.modules.log.translate import IDENTIFIER, classified, unread

_KEY = AREventKey
_CLIENT = "aa:bb:cc:00:00:01"
_PORT = "eth3 (Int switch port: 10) (Logical Port: 10) (phyId: 1b)"
_DOWN = f"{_PORT} Link DOWN."
_UP = f"{_PORT} Link Up at 100 mbps full duplex AN: On"
_PORT_STATE = "br0: port 4(wl0.1) entering disabled state"
_TOPOLOGY = "br0: topology change detected, propagating"
_KLOGD = "klogd started: BusyBox v1.25.1 (2018-04-08 14:04:33 EDT)"
_PHY_CAL = "wlc_phy_cal_init_acphy: NOT Implemented"
_TASKLET = "Attempt to kill tasklet from interrupt"
_CONTROLLER = (
    "eth1: Broadcom BCM4331 802.11 Wireless Controller 6.30.163.2002 (r382208)"
)
_WL_MODULE = "wl_module_init: passivemode set to 0x1"
_ENTERED = "device wl0.1 entered promiscuous mode"
_PROMISCUITY_ON = "vlan1: dev_set_promiscuity(master, 1)"
_SBF = f"SBF: dhd0: INIT [{_CLIENT}] ID 65535 BFW 65535 THRSH 2048"
_DEAUTHORIZE = "WLC_SCB_DEAUTHORIZE error (-30)"
_DEAUTHENTICATE = "WLC_SCB_DEAUTHENTICATE_FOR_REASON err -30"


class TestBridge:
    """Bridge STP message translation."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _PORT_STATE,
                {
                    _KEY.EVENT_TYPE: AREventKernel.BRIDGE_PORT_STATE,
                    _KEY.RAW: _PORT_STATE,
                    _KEY.BRIDGE: "br0",
                    _KEY.PORT: 4,
                    _KEY.INTERFACE: "wl0.1",
                    _KEY.STATE: "disabled",
                },
                id="port_state",
            ),
            pytest.param(
                _TOPOLOGY,
                {
                    _KEY.EVENT_TYPE: AREventKernel.BRIDGE_TOPOLOGY_CHANGE,
                    _KEY.RAW: _TOPOLOGY,
                    _KEY.BRIDGE: "br0",
                },
                id="topology_change",
            ),
        ],
    )
    def test_translate(
        self, content: str, expected: dict[AREventKey, Any]
    ) -> None:
        """Each bridge message keeps the fields it names."""

        assert PATTERNS.translate(content) == expected

    @pytest.mark.parametrize("state", ["listening", "learning", "forwarding"])
    def test_state_variants(self, state: str) -> None:
        """Every STP state word is carried through verbatim."""

        content = f"br0: port 1(vlan1) entering {state} state"

        assert PATTERNS.translate(content)[_KEY.STATE] == state


class TestEthernetLink:
    """Ethernet port link state translation."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _DOWN,
                {
                    _KEY.EVENT_TYPE: AREventKernel.ETHERNET_LINK_DOWN,
                    _KEY.RAW: _DOWN,
                    _KEY.INTERFACE: "eth3",
                    _KEY.SWITCH_PORT: 10,
                    _KEY.LOGICAL_PORT: 10,
                    _KEY.PHY_ID: "1b",
                },
                id="down",
            ),
            pytest.param(
                _UP,
                {
                    _KEY.EVENT_TYPE: AREventKernel.ETHERNET_LINK_UP,
                    _KEY.RAW: _UP,
                    _KEY.INTERFACE: "eth3",
                    _KEY.SWITCH_PORT: 10,
                    _KEY.LOGICAL_PORT: 10,
                    _KEY.PHY_ID: "1b",
                    _KEY.SPEED: ARPortSpeed.MBPS_100,
                    _KEY.DUPLEX: "full",
                    _KEY.AUTONEG: True,
                },
                id="up_with_autoneg",
            ),
        ],
    )
    def test_translate(
        self, content: str, expected: dict[AREventKey, Any]
    ) -> None:
        """The port identity is parsed, with speed only when the link is up."""

        assert PATTERNS.translate(content) == expected

    def test_up_without_autoneg(self) -> None:
        """Old firmware omits the AN clause, so no autoneg key."""

        content = (
            "eth0 (Int switch port: 3) (Logical Port: 3) (phyId: c) "
            "Link UP at 1000 mbps full duplex"
        )

        event = PATTERNS.translate(content)

        assert event[_KEY.SPEED] is ARPortSpeed.MBPS_1000
        assert _KEY.AUTONEG not in event


class TestDriver:
    """Driver banner and init message translation."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _KLOGD,
                {
                    _KEY.EVENT_TYPE: AREventKernel.KLOGD_START,
                    _KEY.RAW: _KLOGD,
                    _KEY.VERSION: "1.25.1",
                },
                id="klogd_start",
            ),
            pytest.param(
                _PHY_CAL,
                {
                    _KEY.EVENT_TYPE: AREventKernel.PHY_CAL_INIT,
                    _KEY.RAW: _PHY_CAL,
                },
                id="phy_cal_init",
            ),
            pytest.param(
                _TASKLET,
                {
                    _KEY.EVENT_TYPE: AREventKernel.TASKLET_KILL_ATTEMPT,
                    _KEY.RAW: _TASKLET,
                },
                id="tasklet_kill_attempt",
            ),
            pytest.param(
                _CONTROLLER,
                {
                    _KEY.EVENT_TYPE: AREventKernel.WIRELESS_CONTROLLER,
                    _KEY.RAW: _CONTROLLER,
                    _KEY.INTERFACE: "eth1",
                    _KEY.CHIP: "BCM4331",
                    _KEY.VERSION: "6.30.163.2002",
                    _KEY.REVISION: 382208,
                },
                id="wireless_controller",
            ),
            pytest.param(
                _WL_MODULE,
                {
                    _KEY.EVENT_TYPE: AREventKernel.WL_MODULE_INIT,
                    _KEY.RAW: _WL_MODULE,
                    _KEY.PARAMETER: "passivemode",
                    _KEY.VALUE: 1,
                },
                id="wl_module_init",
            ),
        ],
    )
    def test_translate(
        self, content: str, expected: dict[AREventKey, Any]
    ) -> None:
        """Each driver message keeps the fields it names."""

        assert PATTERNS.translate(content) == expected


class TestPromiscuousMode:
    """Promiscuous mode translation (both message shapes)."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _ENTERED,
                {
                    _KEY.EVENT_TYPE: AREventKernel.PROMISCUOUS_MODE,
                    _KEY.RAW: _ENTERED,
                    _KEY.INTERFACE: "wl0.1",
                    _KEY.ENABLED: True,
                },
                id="entered",
            ),
            pytest.param(
                _PROMISCUITY_ON,
                {
                    _KEY.EVENT_TYPE: AREventKernel.PROMISCUOUS_MODE,
                    _KEY.RAW: _PROMISCUITY_ON,
                    _KEY.INTERFACE: "vlan1",
                    _KEY.ENABLED: True,
                },
                id="set_promiscuity_on",
            ),
        ],
    )
    def test_enabled(
        self, content: str, expected: dict[AREventKey, Any]
    ) -> None:
        """Both shapes map the enabling form to enabled True."""

        assert PATTERNS.translate(content) == expected

    @pytest.mark.parametrize(
        "content",
        [
            pytest.param("device eth1 left promiscuous mode", id="left"),
            pytest.param(
                "vlan1: dev_set_promiscuity(master, 0)",
                id="set_promiscuity_off",
            ),
        ],
    )
    def test_disabled(self, content: str) -> None:
        """Both shapes map the disabling form to enabled False."""

        assert PATTERNS.translate(content)[_KEY.ENABLED] is False


class TestStation:
    """Station-related kernel message translation."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _SBF,
                {
                    _KEY.EVENT_TYPE: AREventKernel.SBF_INIT,
                    _KEY.RAW: classified(_SBF, IDENTIFIER),
                    _KEY.CLIENT_MAC: MacAddress.from_value(_CLIENT),
                },
                id="sbf_init",
            ),
            pytest.param(
                _DEAUTHORIZE,
                {
                    _KEY.EVENT_TYPE: AREventKernel.SCB_DEAUTH_ERROR,
                    _KEY.RAW: _DEAUTHORIZE,
                    _KEY.COMMAND: "WLC_SCB_DEAUTHORIZE",
                    _KEY.ERROR: -30,
                },
                id="scb_deauthorize",
            ),
            pytest.param(
                _DEAUTHENTICATE,
                {
                    _KEY.EVENT_TYPE: AREventKernel.SCB_DEAUTH_ERROR,
                    _KEY.RAW: _DEAUTHENTICATE,
                    _KEY.COMMAND: "WLC_SCB_DEAUTHENTICATE_FOR_REASON",
                    _KEY.ERROR: -30,
                },
                id="scb_deauthenticate",
            ),
        ],
    )
    def test_translate(
        self, content: str, expected: dict[AREventKey, Any]
    ) -> None:
        """Each station message keeps the fields it names."""

        assert PATTERNS.translate(content) == expected


class TestTranslateKernel:
    """The per-program dispatcher."""

    def test_unrecognized(self) -> None:
        """An unhandled message becomes an UNKNOWN event keeping the raw."""

        content = "some future kernel message we do not handle yet"

        assert PATTERNS.translate(content) == {
            _KEY.EVENT_TYPE: AREventKernel.UNKNOWN,
            _KEY.RAW: unread(content),
        }
