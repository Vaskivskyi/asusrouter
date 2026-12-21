"""Tests for the WAN source."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.const import AR_CALL_FETCH_STATE, AR_CALL_TRANSLATE_STATE
from asusrouter.modules.common.connection import (
    ARConnectionMethod,
    ARConnectionStatus,
)
from asusrouter.modules.nvram import (
    ARNvramIndexSource,
    ARNvramIndexType,
    ARNvramType,
)
from asusrouter.modules.wan import (
    ARDualWanMode,
    ARWan,
    ARWanAddress,
    ARWanAutoDetectState,
    ARWanAuxState,
    ARWanRealIpState,
    ARWanSourceUniversal,
    ARWanState,
    ARWanStopReason,
    ARWanUnit,
    fetch_state,
    translate_state,
)
from asusrouter.modules.wan.source import _WAN_REQUEST, _parse_lb_ratio
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.identifiers import IpAddress, MacAddress

_MAC = MacAddress.from_value("AA:BB:CC:DD:EE:FF")


def _idx(kind: ARNvramIndexType, index: int) -> ARNvramIndexSource:
    """Build an indexed source key for the values dict."""

    return ARNvramIndexSource(kind, index)


def _full_values() -> dict[Any, Any]:
    """Build a translated values dict for a fully populated unit 0."""

    return {
        # Globals
        ARNvramType.LINK_INTERNET: ARConnectionStatus.CONNECTED,
        ARNvramType.WAN_AUTODETECT_STATE: ARWanAutoDetectState.FINISHED_OK,
        ARNvramType.LINK_WAN0: True,
        ARNvramType.DUAL_WAN_MODE: "lb",
        ARNvramType.DUAL_WAN_CONFIG: ["lan", "usb"],
        ARNvramType.DUAL_WAN_CAPABILITY: ["wan", "usb", "lan"],
        ARNvramType.DUAL_WAN_LANPORT: 5,
        ARNvramType.DUAL_WAN_LB_RATIO: "9:1",
        ARNvramType.DUAL_WAN_STANDBY: False,
        ARNvramType.DUAL_WAN_ROUTING: False,
        ARNvramType.DUAL_WAN_USB_BACKUP: False,
        ARNvramType.DUAL_WAN_EXTWAN: False,
        ARNvramType.WAN_AUTODETECT: False,
        ARNvramType.WAN_AGGREGATION: True,
        ARNvramType.WAN_AGGREGATION_PORTS: ["1", "2"],
        ARNvramType.WAN_S46_AFTR: IpAddress.from_value("2001:db8::1"),
        ARNvramType.WAN_S46_B4ADDR: IpAddress.from_value("192.0.0.2"),
        ARNvramType.WATCHDOG_ENABLE: True,
        ARNvramType.WATCHDOG_TARGET: "8.8.8.8",
        ARNvramType.WATCHDOG_INTERVAL: 3,
        ARNvramType.WATCHDOG_MAX_FAIL: 2,
        ARNvramType.WATCHDOG_FAILBACK_COUNT: 1,
        # Unit 0 status
        _idx(ARNvramIndexType.WAN_ENABLE, 0): True,
        _idx(ARNvramIndexType.WAN_PRIMARY, 0): True,
        _idx(ARNvramIndexType.WAN_PROTO, 0): ARConnectionMethod.PPPOE,
        _idx(ARNvramIndexType.WAN_STATE, 0): ARWanState.CONNECTED,
        _idx(ARNvramIndexType.WAN_STATE_SUB, 0): ARWanStopReason.NONE,
        _idx(ARNvramIndexType.WAN_STATE_AUX, 0): ARWanAuxState.NONE,
        _idx(ARNvramIndexType.WAN_REALIP, 0): IpAddress.from_value("5.6.7.8"),
        _idx(ARNvramIndexType.WAN_REALIP_STATE, 0): ARWanRealIpState.SUCCESS,
        # Unit 0 addresses
        _idx(ARNvramIndexType.WAN_IPADDR, 0): IpAddress.from_value("1.2.3.4"),
        _idx(ARNvramIndexType.WAN_GATEWAY, 0): IpAddress.from_value("1.2.3.1"),
        _idx(ARNvramIndexType.WAN_NETMASK, 0): IpAddress.from_value(
            "255.255.255.0"
        ),
        _idx(ARNvramIndexType.WAN_DNS, 0): [IpAddress.from_value("8.8.8.8")],
        _idx(ARNvramIndexType.WAN_LEASE, 0): 3600,
        _idx(ARNvramIndexType.WAN_EXPIRES, 0): 100,
        _idx(ARNvramIndexType.WAN_IPADDR_X, 0): IpAddress.from_value(
            "9.9.9.9"
        ),
        # Unit 0 config
        _idx(ARNvramIndexType.WAN_MTU, 0): 1492,
        _idx(ARNvramIndexType.WAN_NAT, 0): True,
        _idx(ARNvramIndexType.WAN_DHCP_ENABLE, 0): True,
        _idx(ARNvramIndexType.WAN_DNS_ENABLE, 0): True,
        _idx(ARNvramIndexType.WAN_DNS1, 0): IpAddress.from_value("1.1.1.1"),
        _idx(ARNvramIndexType.WAN_DNS2, 0): IpAddress.from_value("1.0.0.1"),
        _idx(ARNvramIndexType.WAN_HOSTNAME, 0): "router",
        _idx(ARNvramIndexType.WAN_CLIENTID, 0): "cid",
        _idx(ARNvramIndexType.WAN_VENDORID, 0): "vid",
        _idx(ARNvramIndexType.WAN_MAC_CLONE, 0): _MAC,
        _idx(ARNvramIndexType.WAN_DOT1Q, 0): True,
        _idx(ARNvramIndexType.WAN_VID, 0): 10,
        _idx(ARNvramIndexType.WAN_ROUTING_ISP, 0): "isp",
        _idx(ARNvramIndexType.WAN_ROUTING_ISP_ENABLE, 0): True,
        _idx(ARNvramIndexType.WAN_ISP_COUNTRY, 0): "US",
        _idx(ARNvramIndexType.WAN_ISP_LIST, 0): "list",
        _idx(ARNvramIndexType.WAN_ISP_NUM, 0): "1",
        # Unit 0 PPP
        _idx(ARNvramIndexType.WAN_PPP_ECHO, 0): 1,
        _idx(ARNvramIndexType.WAN_PPP_ECHO_INTERVAL, 0): 6,
        _idx(ARNvramIndexType.WAN_PPP_ECHO_FAILURE, 0): 10,
        _idx(ARNvramIndexType.WAN_PPP_CONN, 0): "conn",
        _idx(ARNvramIndexType.WAN_HEARTBEAT, 0): "host",
        _idx(ARNvramIndexType.WAN_PPPOE_AC, 0): "ac",
        _idx(ARNvramIndexType.WAN_PPPOE_HOSTUNIQ, 0): "uniq",
        _idx(ARNvramIndexType.WAN_PPPOE_IDLETIME, 0): 0,
        _idx(ARNvramIndexType.WAN_PPPOE_MRU, 0): 1492,
        _idx(ARNvramIndexType.WAN_PPPOE_MTU, 0): 1492,
        _idx(ARNvramIndexType.WAN_PPPOE_OPTIONS, 0): "opts",
        _idx(ARNvramIndexType.WAN_PPPOE_SERVICE, 0): "svc",
        # Unit 0 softwire
        _idx(ARNvramIndexType.WAN_S46_DSLITE_MODE, 0): 1,
        _idx(ARNvramIndexType.WAN_S46_DSLITE_SVC, 0): "transix",
        _idx(ARNvramIndexType.WAN_S46_EALEN, 0): 8,
        _idx(ARNvramIndexType.WAN_S46_OFFSET, 0): 6,
        _idx(ARNvramIndexType.WAN_S46_PEER, 0): IpAddress.from_value(
            "2001:db8::2"
        ),
        _idx(ARNvramIndexType.WAN_S46_PREFIX4, 0): IpAddress.from_value(
            "192.0.2.0"
        ),
        _idx(ARNvramIndexType.WAN_S46_PREFIX4LEN, 0): 24,
        _idx(ARNvramIndexType.WAN_S46_PREFIX6, 0): IpAddress.from_value(
            "2001:db8::"
        ),
        _idx(ARNvramIndexType.WAN_S46_PREFIX6LEN, 0): 64,
        _idx(ARNvramIndexType.WAN_S46_PSID, 0): 3,
        _idx(ARNvramIndexType.WAN_S46_PSIDLEN, 0): 4,
    }


class TestParseLbRatio:
    """Tests for _parse_lb_ratio."""

    def test_valid(self) -> None:
        """A `primary:secondary` string parses to two ints."""

        assert _parse_lb_ratio("9:1") == (9, 1)

    @pytest.mark.parametrize(
        "raw",
        ["", "9", "9:1:2", "a:b"],
        ids=["empty", "single", "too_many", "non_int"],
    )
    def test_invalid(self, raw: str) -> None:
        """Malformed ratios resolve to None."""

        assert _parse_lb_ratio(raw) is None


class TestGetState:
    """Tests for fetch_state."""

    async def test_no_data_callback(self) -> None:
        """Without a data callback an empty dict is returned."""

        result = await fetch_state(AsyncMock(), ARWanSourceUniversal)
        assert result == {}

    async def test_returns_values(self) -> None:
        """The fetched NVRAM dict is returned as-is."""

        values = {ARNvramType.LINK_INTERNET: ARConnectionStatus.CONNECTED}
        fetch_data_callback = AsyncMock(return_value=values)

        result = await fetch_state(
            AsyncMock(),
            ARWanSourceUniversal,
            fetch_data_callback=fetch_data_callback,
        )

        assert result == values
        fetch_data_callback.assert_awaited_once_with(_WAN_REQUEST)

    async def test_non_dict_values(self) -> None:
        """A non-dict fetch result degrades to an empty dict."""

        fetch_data_callback = AsyncMock(return_value=None)

        result = await fetch_state(
            AsyncMock(),
            ARWanSourceUniversal,
            fetch_data_callback=fetch_data_callback,
        )

        assert result == {}


class TestTranslateState:
    """Tests for translate_state."""

    def test_non_dict_returns_empty_wan(self) -> None:
        """Non-dict input yields a default ARWan."""

        assert translate_state(None) == ARWan()

    def test_active_unit_and_internet(self) -> None:
        """Active unit and internet status come from the flat keys."""

        wan = translate_state(_full_values())
        assert wan.active_unit == 0
        assert wan.internet_status is ARConnectionStatus.CONNECTED
        assert wan.autodetect_state is ARWanAutoDetectState.FINISHED_OK

    @pytest.mark.parametrize(
        ("mode", "primary", "connected", "expected"),
        [
            pytest.param("fo", 0, (0,), 0, id="failover-primary"),
            pytest.param("fo", 1, (0,), 1, id="failover-switched"),
            pytest.param("fo", None, (0, 1), 0, id="no-primary"),
            pytest.param("lb", 0, (1,), 1, id="balance-first-connected"),
            pytest.param("lb", 0, (), 0, id="balance-none-connected"),
            pytest.param(None, 1, (), 1, id="single-wan-primary"),
        ],
    )
    def test_active_unit_resolution(
        self,
        mode: str | None,
        primary: int | None,
        connected: tuple[int, ...],
        expected: int,
    ) -> None:
        """The active unit follows the device, not the WAN page `wan_unit`."""

        values: dict[Any, Any] = {
            # The unit the WAN settings page edits, never the active one
            ARNvramType.WAN_UNIT: 1 - expected,
            ARNvramType.LINK_INTERNET: ARConnectionStatus.CONNECTED,
        }
        if mode is not None:
            values[ARNvramType.DUAL_WAN_MODE] = mode
            values[ARNvramType.DUAL_WAN_CONFIG] = ["wan", "usb"]
        for index in (0, 1):
            values[_idx(ARNvramIndexType.WAN_PRIMARY, index)] = (
                index == primary
            )
            values[_idx(ARNvramIndexType.WAN_STATE, index)] = (
                ARWanState.CONNECTED
                if index in connected
                else ARWanState.INITIALIZING
            )
            values[_idx(ARNvramIndexType.WAN_STATE_SUB, index)] = (
                ARWanStopReason.NONE
            )
            values[_idx(ARNvramIndexType.WAN_STATE_AUX, index)] = (
                ARWanAuxState.NONE
            )

        assert translate_state(values).active_unit == expected

    def test_full_unit(self) -> None:
        """A fully populated unit 0 is translated end to end."""

        unit = translate_state(_full_values()).units[0]
        assert isinstance(unit, ARWanUnit)

        # Status
        assert unit.enable is True
        assert unit.primary is True
        assert unit.protocol is ARConnectionMethod.PPPOE
        assert unit.state is ARWanState.CONNECTED
        assert unit.stop_reason is ARWanStopReason.NONE
        assert unit.aux_state is ARWanAuxState.NONE
        assert unit.connected is True
        assert unit.link is True
        assert unit.real_ip == IpAddress.from_value("5.6.7.8")
        assert unit.real_ip_state is ARWanRealIpState.SUCCESS
        # Addresses
        assert unit.main.ip == IpAddress.from_value("1.2.3.4")
        assert unit.main.dns == [IpAddress.from_value("8.8.8.8")]
        assert unit.extra.ip == IpAddress.from_value("9.9.9.9")
        # Config
        assert unit.mtu == 1492
        assert unit.nat is True
        assert unit.dhcp_enable is True
        assert unit.dns_auto is True
        assert unit.dns_servers == [
            IpAddress.from_value("1.1.1.1"),
            IpAddress.from_value("1.0.0.1"),
        ]
        assert unit.hostname == "router"
        assert unit.client_id == "cid"
        assert unit.vendor_id == "vid"
        assert unit.mac_clone == _MAC
        assert unit.routing_isp == "isp"
        assert unit.routing_isp_enable is True
        assert unit.isp_country == "US"
        # VLAN
        assert unit.vlan.tagged is True
        assert unit.vlan.vid == 10
        # PPP
        assert unit.ppp.echo == 1
        assert unit.ppp.pppoe_mtu == 1492
        assert unit.ppp.pppoe_service == "svc"
        # Softwire
        assert unit.softwire.dslite_mode == 1
        assert unit.softwire.aftr == IpAddress.from_value("2001:db8::1")
        assert unit.softwire.b4addr == IpAddress.from_value("192.0.0.2")
        assert unit.softwire.peer == IpAddress.from_value("2001:db8::2")
        assert unit.softwire.prefix4_len == 24
        assert unit.softwire.psid == 3

    def test_empty_unit_defaults(self) -> None:
        """A unit with no values falls back to defaults."""

        unit = translate_state(_full_values()).units[1]
        assert unit.enable is False
        assert unit.protocol is ARConnectionMethod.UNKNOWN
        assert unit.state is ARWanState.UNKNOWN
        assert unit.stop_reason is ARWanStopReason.UNKNOWN
        assert unit.aux_state is ARWanAuxState.UNKNOWN
        assert unit.connected is None
        assert unit.link is False
        assert unit.main.ip is None
        assert unit.mtu is None
        assert unit.nat is False
        assert unit.dns_servers == []
        assert unit.mac_clone is None
        assert unit.vlan.tagged is False
        assert unit.softwire.dslite_mode is None

    def test_dualwan_full(self) -> None:
        """The dual WAN block carries all of its config."""

        dualwan = translate_state(_full_values()).dualwan
        assert dualwan is not None
        assert dualwan.mode is ARDualWanMode.LOAD_BALANCE
        assert dualwan.priority == ["lan", "usb"]
        assert dualwan.state is True
        assert dualwan.capability == ["wan", "usb", "lan"]
        assert dualwan.lan_port == 5
        assert dualwan.lb_ratio == (9, 1)

    def test_aggregation_and_watchdog(self) -> None:
        """Aggregation and watchdog blocks are built when reported."""

        wan = translate_state(_full_values())

        assert wan.aggregation is not None
        assert wan.aggregation.state is True
        assert wan.aggregation.ports == ["1", "2"]

        assert wan.watchdog is not None
        assert wan.watchdog.enable is True
        assert wan.watchdog.target == "8.8.8.8"
        assert wan.watchdog.interval == 3

    def test_blocks_none_when_absent(self) -> None:
        """Dual WAN, aggregation and watchdog are None without data."""

        wan = translate_state(
            {ARNvramType.LINK_INTERNET: ARConnectionStatus.CONNECTED}
        )
        assert wan.dualwan is None
        assert wan.aggregation is None
        assert wan.watchdog is None

    def test_empty_data(self) -> None:
        """No data is nothing to report, not two empty units."""

        assert translate_state({}) == ARWan()

    def test_dualwan_none_when_priority_empty(self) -> None:
        """A blank dual WAN priority (e.g. single WAN) yields None."""

        wan = translate_state({ARNvramType.DUAL_WAN_CONFIG: [""]})
        assert wan.dualwan is None

    def test_dualwan_inactive_priority(self) -> None:
        """A `none` secondary priority marks dual WAN inactive."""

        wan = translate_state(
            {
                ARNvramType.DUAL_WAN_MODE: "fo",
                ARNvramType.DUAL_WAN_CONFIG: ["wan", "none"],
            }
        )
        assert wan.dualwan is not None
        assert wan.dualwan.state is False


_UP = ARWanUnit(
    index=0,
    state=ARWanState.CONNECTED,
    stop_reason=ARWanStopReason.NONE,
    aux_state=ARWanAuxState.NONE,
)
_DOWN = ARWanUnit(index=0, state=ARWanState.DISCONNECTED)


class TestUnitConnected:
    """Tests for ARWanUnit.connected."""

    @pytest.mark.parametrize(
        ("state", "stop_reason", "aux_state", "expected"),
        [
            (
                ARWanState.CONNECTED,
                ARWanStopReason.NONE,
                ARWanAuxState.NONE,
                True,
            ),
            # Not a stop in the FW rule
            (
                ARWanState.CONNECTED,
                ARWanStopReason.NONE,
                ARWanAuxState.NO_INTERNET_ACTIVITY,
                True,
            ),
            (
                ARWanState.CONNECTED,
                ARWanStopReason.NONE,
                ARWanAuxState.NO_PHY,
                False,
            ),
            (
                ARWanState.CONNECTED,
                ARWanStopReason.PPP_AUTH_FAIL,
                ARWanAuxState.NONE,
                False,
            ),
            (
                ARWanState.CONNECTED,
                ARWanStopReason.UNKNOWN,
                ARWanAuxState.UNKNOWN,
                False,
            ),
            (
                ARWanState.STOPPED,
                ARWanStopReason.NONE,
                ARWanAuxState.NONE,
                False,
            ),
            (
                ARWanState.DISABLED,
                ARWanStopReason.NONE,
                ARWanAuxState.NONE,
                False,
            ),
            (
                ARWanState.UNKNOWN,
                ARWanStopReason.NONE,
                ARWanAuxState.NONE,
                None,
            ),
        ],
    )
    def test_connected(
        self,
        state: ARWanState,
        stop_reason: ARWanStopReason,
        aux_state: ARWanAuxState,
        expected: bool | None,
    ) -> None:
        """The unit is up only as the FW UI rule says."""

        unit = ARWanUnit(
            index=0, state=state, stop_reason=stop_reason, aux_state=aux_state
        )

        assert unit.connected is expected

    @pytest.mark.parametrize(
        ("ip", "expected"),
        [
            (None, None),
            ("2001:db8::1", None),
            ("203.0.113.7", False),
            ("192.168.1.2", True),
            ("172.16.0.5", True),
            ("10.1.2.3", True),
            ("100.64.0.1", True),
            ("192.0.0.2", True),
            ("192.0.0.8", False),
        ],
    )
    def test_private_address(
        self, ip: str | None, expected: bool | None
    ) -> None:
        """The WAN IP is private by the FW range list (CGNAT included)."""

        unit = ARWanUnit(
            index=0, main=ARWanAddress(ip=IpAddress.from_value_safe(ip))
        )

        assert unit.private_address is expected


class TestWanActive:
    """Tests for ARWan.active."""

    def test_active(self) -> None:
        """The active unit is looked up by index."""

        assert ARWan(active_unit=0, units={0: _UP}).active is _UP

    @pytest.mark.parametrize(
        ("active_unit", "units"),
        [(None, {0: _UP}), (1, {0: _UP})],
        ids=["no_active_unit", "missing_unit"],
    )
    def test_none(
        self, active_unit: int | None, units: dict[int, Any]
    ) -> None:
        """No active unit, or one not reported, gives None."""

        assert ARWan(active_unit=active_unit, units=units).active is None


class TestWanInternet:
    """Tests for ARWan.internet."""

    @pytest.mark.parametrize(
        ("status", "unit", "expected"),
        [
            (ARConnectionStatus.CONNECTED, _UP, True),
            # Stale internet status
            (ARConnectionStatus.CONNECTED, _DOWN, False),
            (ARConnectionStatus.DISCONNECTED, _UP, False),
            (ARConnectionStatus.ERROR, _UP, False),
            (ARConnectionStatus.UNKNOWN, _UP, None),
            (ARConnectionStatus.CONNECTED, ARWanUnit(index=0), None),
            (ARConnectionStatus.CONNECTED, None, None),
        ],
    )
    def test_internet(
        self,
        status: ARConnectionStatus,
        unit: ARWanUnit | None,
        expected: bool | None,
    ) -> None:
        """Internet needs both the status and the active unit up."""

        wan = ARWan(
            active_unit=0,
            units={} if unit is None else {0: unit},
            internet_status=status,
        )

        assert wan.internet is expected


def test_module_registers_source() -> None:
    """The WAN source registers fetch_state and translate_state."""

    assert (
        ARCallReg.get_callable(ARWanSourceUniversal, AR_CALL_FETCH_STATE)
        is fetch_state
    )
    assert (
        ARCallReg.get_callable(ARWanSourceUniversal, AR_CALL_TRANSLATE_STATE)
        is translate_state
    )
