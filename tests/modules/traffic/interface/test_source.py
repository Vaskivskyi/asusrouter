"""Tests for the traffic interface source."""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime, timedelta
import importlib
from typing import Any, ClassVar
from unittest.mock import AsyncMock, Mock

import pytest

from asusrouter.error import AsusRouterError
from asusrouter.modules.common.connection import ARConnectionMethod as C
from asusrouter.modules.common.metrics import ARMetricType as M
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.nvram import ARNvramIndexSource, ARNvramIndexType
from asusrouter.modules.ports import (
    ARPortProperty as P,
    ARPortsData,
    ARPortsSourceUniversal,
    ARPortType,
)
from asusrouter.modules.traffic.base import ARTrafficSource, ARTrafficType as T
from asusrouter.modules.traffic.interface import (
    ARTrafficInterfaceSource,
    ARTrafficWiredTotal,
    fetch_state,
    source as interface,
    translate_state,
)
from asusrouter.modules.traffic.interface.source import (
    _REPEAT_GRACE,
    _WIRED_RETURN_GRACE,
    _FetchKey,
)
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import MacAddress
from tests.helpers import make_identity


def _identity() -> ARDeviceIdentity:
    """Identity mapping wireless units 0/1/2 to bands."""

    return make_identity(
        wifi={
            ARWiFiBand.BAND_2G1: 0,
            ARWiFiBand.BAND_5G1: 1,
            ARWiFiBand.BAND_6G1: 2,
        }
    )


class TestSource:
    """Tests for ARTrafficInterfaceSource."""

    def test_is_traffic_source_no_link(self) -> None:
        """It is a traffic source with no link and no target."""

        source = ARTrafficInterfaceSource()

        assert isinstance(source, ARTrafficSource)
        assert source.link is None
        assert source.target is None

    def test_dedup(self) -> None:
        """Every instance is the same cache entry."""

        assert ARTrafficInterfaceSource() == ARTrafficInterfaceSource()
        assert hash(ARTrafficInterfaceSource()) == hash(
            ARTrafficInterfaceSource()
        )

    def test_stash_swaps(self) -> None:
        """Stash returns the previous sample and stores the new one."""

        source = ARTrafficInterfaceSource()
        now1 = {"WIRED": {"rx": 1, "tx": 2}}
        now2 = {"WIRED": {"rx": 3, "tx": 4}}

        prev, prev_ts = source.stash(now1, "t1")
        assert prev is None
        assert prev_ts is None

        prev, prev_ts = source.stash(now2, "t2")
        assert prev == now1
        assert prev_ts == "t1"


_T0 = datetime(2026, 1, 1, tzinfo=UTC)
_PORT = {"rx": 30, "tx": 40}
_PPP = {"rx": 10, "tx": 20}
_ZERO = {"rx": 0, "tx": 0}


class TestWiredTotal:
    """Tests for ARTrafficInterfaceSource.wired_total."""

    _BEFORE: ClassVar = {"WIRED": _PORT, "BRIDGE": _PPP}
    _AFTER: ClassVar = {"WIRED": _PPP, "BRIDGE": _PORT}

    def test_copies_do_not_share(self) -> None:
        """Copies of a source without a saved total are independent."""

        source = ARTrafficInterfaceSource()
        first, second = deepcopy(source), deepcopy(source)
        first.wired_total.update(self._BEFORE)

        assert first.wired_total.update(self._AFTER)["WIRED"] == _PORT
        assert second.wired_total.update(self._AFTER)["WIRED"] == _PPP

    def test_saved_total_updated(self) -> None:
        """The total given to the source is the one its copy updates."""

        total = ARTrafficWiredTotal()
        source = deepcopy(ARTrafficInterfaceSource(total))
        source.wired_total.update(self._BEFORE)
        source.wired_total.update(self._AFTER)

        assert total.to_dict() == {
            "last": self._AFTER,
            "lost": [{"counter": {"rx": 20, "tx": 20}, "ports": []}],
        }


class TestWiredReturned:
    """Tests for ARTrafficInterfaceSource.wired_returned."""

    def test_grace(self) -> None:
        """True from the return of the bytes until the grace ends."""

        source = ARTrafficInterfaceSource()
        source.wired_total.update({"WIRED": _PORT, "BRIDGE": _PPP})
        source.wired_total.update({"WIRED": _PPP, "BRIDGE": _PORT})
        assert not source.wired_returned(_T0)

        source.wired_total.update({"WIRED": _PORT, "BRIDGE": _PORT})
        assert source.wired_returned(_T0)

        source.wired_total.update({"WIRED": _PORT, "BRIDGE": _PORT})
        end = _T0 + _WIRED_RETURN_GRACE
        assert source.wired_returned(end - timedelta(seconds=1))
        assert not source.wired_returned(end)


class TestPick:
    """Tests for ARTrafficInterfaceSource.pick."""

    def test_single_names_kept(self) -> None:
        """A name with one entry is kept, zeros included."""

        source = ARTrafficInterfaceSource()

        assert source.pick(
            {"WIRED": [_PORT], "WIRELESS3": [_ZERO]}, _T0, {}
        ) == {"WIRED": _PORT, "WIRELESS3": _ZERO}

    def test_repeated_takes_first(self) -> None:
        """A repeated name (PPPoE) gives its first entry, the WAN port."""

        source = ARTrafficInterfaceSource()

        assert source.pick({"INTERNET": [_PORT, _PPP]}, _T0, {}) == {
            "INTERNET": _PORT
        }

    @pytest.mark.parametrize(
        "entries",
        [[_PPP], [_ZERO, _PPP], [_ZERO]],
        ids=["one_left", "zero_first", "zero_single"],
    )
    def test_restart_dropped(self, entries: list[dict[str, int]]) -> None:
        """A repeated name caught mid-restart is dropped."""

        source = ARTrafficInterfaceSource()
        source.pick({"INTERNET": [_PORT, _PPP]}, _T0, {"INTERNET": C.PPPOE})

        assert source.pick(
            {"INTERNET": entries, "WIRED": [_PORT]},
            _T0 + timedelta(minutes=1),
            {"INTERNET": C.PPPOE},
        ) == {"WIRED": _PORT}

    def test_single_after_grace(self) -> None:
        """A name single past the grace counts as single again."""

        source = ARTrafficInterfaceSource()
        source.pick({"INTERNET": [_PORT, _PPP]}, _T0, {})

        late = _T0 + _REPEAT_GRACE
        assert source.pick({"INTERNET": [_PPP]}, late, {}) == {
            "INTERNET": _PPP
        }
        assert source.pick({"INTERNET": [_ZERO]}, late, {}) == {
            "INTERNET": _ZERO
        }

    def test_new_protocol_ends_repeat(self) -> None:
        """A new WAN protocol (PPPoE to DHCP) takes a single entry at once."""

        source = ARTrafficInterfaceSource()
        source.pick({"INTERNET": [_PORT, _PPP]}, _T0, {"INTERNET": C.PPPOE})

        assert source.pick(
            {"INTERNET": [_PORT]},
            _T0 + timedelta(seconds=30),
            {"INTERNET": C.DHCP},
        ) == {"INTERNET": _PORT}

    def test_unknown_protocol_keeps_repeat(self) -> None:
        """An unread protocol is no change: the restart is still dropped."""

        source = ARTrafficInterfaceSource()
        source.pick({"INTERNET": [_PORT, _PPP]}, _T0, {"INTERNET": C.PPPOE})

        assert (
            source.pick(
                {"INTERNET": [_PPP]},
                _T0 + timedelta(seconds=30),
                {"INTERNET": C.UNKNOWN},
            )
            == {}
        )


class TestFetch:
    """Tests for _fetch."""

    async def test_modern_used(self) -> None:
        """A non-empty update.cgi result is used without fallback."""

        callback = AsyncMock(return_value={"WIRED": [{"rx": 1, "tx": 2}]})
        fetch_raw_callback = AsyncMock()

        result = await interface._fetch(callback, fetch_raw_callback)

        assert result == {"WIRED": [{"rx": 1, "tx": 2}]}
        callback.assert_awaited_once()
        fetch_raw_callback.assert_not_awaited()

    @pytest.mark.parametrize(
        "modern_outcome",
        [{}, None],
        ids=["empty", "not_found"],
    )
    async def test_falls_back_keeping_repeats(
        self, modern_outcome: dict[str, Any] | None
    ) -> None:
        """A missing update.cgi falls back to raw appGet, keeping repeats."""

        callback = AsyncMock(return_value=modern_outcome)

        # Raw appGet content with the repeated INTERNET keys preserved
        fetch_raw_callback = AsyncMock(
            return_value=(
                '{"netdev":{"INTERNET_rx":"0x0a","INTERNET_tx":"0x14",'
                '"INTERNET_rx":"0x01","INTERNET_tx":"0x02"}}'
            )
        )

        result = await interface._fetch(callback, fetch_raw_callback)

        assert result == {
            "INTERNET": [{"rx": 10, "tx": 20}, {"rx": 1, "tx": 2}]
        }

    async def test_no_raw_callback(self) -> None:
        """Without a raw callback the fallback yields nothing."""

        callback = AsyncMock(return_value={})

        assert await interface._fetch(callback, None) == {}

    async def test_fallback_non_string(self) -> None:
        """A non-string raw fallback response yields empty counters."""

        callback = AsyncMock(return_value={})
        fetch_raw_callback = AsyncMock(return_value=None)

        assert await interface._fetch(callback, fetch_raw_callback) == {}


_MAC = MacAddress.from_value("00:00:00:00:00:01")


def _ports(**links: bool) -> dict[Any, Any]:
    """Ports reply with the given links and a USB port."""

    ports = [
        {P.NATIVE_NAME: name, P.KIND: ARPortType.ETHERNET, P.STATE: link}
        for name, link in links.items()
    ]
    usb = {P.NATIVE_NAME: "U1", P.KIND: ARPortType.USB, P.STATE: False}
    return {
        ARPortsSourceUniversal: {
            _MAC: ARPortsData(info={}, ports=[*ports, usb])
        }
    }


class TestFetchLinks:
    """Tests for _fetch_links."""

    async def test_links(self) -> None:
        """The Ethernet ports of the device are read, never from the cache."""

        callback = AsyncMock(return_value=_ports(L1=True, L2=False))

        assert await interface._fetch_links(
            callback, make_identity(mac=_MAC)
        ) == {"L1": True, "L2": False}
        callback.assert_awaited_once_with(ARPortsSourceUniversal, force=True)

    @pytest.mark.parametrize(
        "reply",
        [None, {}, {ARPortsSourceUniversal: None}],
        ids=["none", "empty", "no_ports"],
    )
    async def test_no_data(self, reply: Any) -> None:
        """A device without readable ports has no links."""

        assert (
            await interface._fetch_links(
                AsyncMock(return_value=reply), make_identity(mac=_MAC)
            )
            == {}
        )

    async def test_error(self) -> None:
        """A failed read of the ports does not fail the traffic."""

        callback = AsyncMock(side_effect=AsusRouterError)

        assert (
            await interface._fetch_links(callback, make_identity(mac=_MAC))
            == {}
        )

    async def test_not_possible(self) -> None:
        """Without a callback or an identity there are no links."""

        callback = AsyncMock()

        assert await interface._fetch_links(None, make_identity()) == {}
        assert await interface._fetch_links(callback, None) == {}
        callback.assert_not_awaited()


class TestGetState:
    """Tests for fetch_state."""

    async def test_first_then_second_sample(self) -> None:
        """First call has no previous; the second carries the first."""

        source = ARTrafficInterfaceSource()
        callback = AsyncMock(
            return_value={
                "WIRED": [{"rx": 1, "tx": 2}],
                "INTERNET": [{"rx": 5, "tx": 6}, {"rx": 1, "tx": 1}],
            }
        )

        wan0 = ARNvramIndexSource(ARNvramIndexType.WAN_PROTO, 0)
        fetch_data_callback = AsyncMock(return_value={wan0: C.PPPOE})

        first = await fetch_state(
            callback,
            source,
            identity=None,
            fetch_data_callback=fetch_data_callback,
        )
        assert first[_FetchKey.NOW] == {
            "WIRED": {"rx": 1, "tx": 2},
            "INTERNET": {"rx": 5, "tx": 6},
        }
        assert first[_FetchKey.PREV] is None
        assert first[_FetchKey.DELTA_TIME] is None

        second = await fetch_state(
            callback,
            source,
            identity=None,
            fetch_data_callback=fetch_data_callback,
        )
        assert second[_FetchKey.PREV] == first[_FetchKey.NOW]
        assert isinstance(second[_FetchKey.DELTA_TIME], float)
        assert second[_FetchKey.DELTA_TIME] >= 0

    async def test_disconnected_port(self) -> None:
        """A disconnected port does not lower the wired total."""

        source = ARTrafficInterfaceSource()
        callback = AsyncMock(
            side_effect=[
                {"WIRED": [_PORT], "BRIDGE": [_PPP]},
                {"WIRED": [_PPP], "BRIDGE": [_PORT]},
            ]
        )

        await fetch_state(callback, source)
        result = await fetch_state(callback, source)

        assert result[_FetchKey.NOW] == {"WIRED": _PORT, "BRIDGE": _PORT}

    async def test_reconnected_port(self) -> None:
        """The sample with the returned bytes is marked."""

        source = ARTrafficInterfaceSource()
        callback = AsyncMock(
            side_effect=[
                {"WIRED": [wired], "BRIDGE": [{"rx": bridge}]}
                for bridge, wired in enumerate((_PORT, _PPP, _PORT), 1)
            ]
        )

        result = [
            (await fetch_state(callback, source))[_FetchKey.WIRED_RETURNED]
            for _ in range(3)
        ]

        assert result == [False, False, True]

    async def test_links_only_when_needed(self) -> None:
        """The ports are read while bytes of the wired total are missing."""

        source = ARTrafficInterfaceSource()
        links = iter(
            [
                _ports(L1=False, L2=False),
                _ports(L1=True, L2=False),
                _ports(L1=True, L2=True),
            ]
        )

        async def _fetch_data(request: Any, **_: Any) -> Any:
            return next(links) if request is ARPortsSourceUniversal else {}

        fetch_data_callback = AsyncMock(side_effect=_fetch_data)
        totals = [100, 100, 10, 60, 101, 102]
        callback = AsyncMock(
            side_effect=[
                {"WIRED": [{"rx": rx}], "BRIDGE": [{"rx": 50 + sample}]}
                for sample, rx in enumerate(totals)
            ]
        )

        result = [
            (
                await fetch_state(
                    callback,
                    source,
                    identity=make_identity(mac=_MAC),
                    fetch_data_callback=fetch_data_callback,
                )
            )[_FetchKey.NOW]["WIRED"]["rx"]
            for _ in totals
        ]

        assert result == [100, 100, 100, 100, 101, 102]
        # Every reply of the ports was used, no further read
        assert next(links, None) is None


class TestTranslateState:
    """Tests for translate_state."""

    def test_non_dict(self) -> None:
        """A non-dict input yields an empty result."""

        assert translate_state(None) == {}

    def test_counters_with_zero_speeds_without_history(self) -> None:
        """With no previous sample counters carry zero speeds."""

        data = {
            _FetchKey.NOW: {"WIRED": {"rx": 100, "tx": 200}},
            _FetchKey.PREV: None,
        }

        assert translate_state(data, identity=None) == {
            T.WIRED: {M.RX: 100, M.TX: 200, M.RX_SPEED: 0.0, M.TX_SPEED: 0.0}
        }

    @pytest.mark.parametrize("now", [{"WIRED": {"rx": 100}}, {}])
    def test_wired_returned(self, now: dict[str, Any]) -> None:
        """A reconnected port marks the wired average as unknown."""

        data = {_FetchKey.NOW: now, _FetchKey.WIRED_RETURNED: True}

        assert translate_state(data) == (
            {
                T.WIRED: {
                    M.RX: 100,
                    M.RX_SPEED: 0.0,
                    M.RX_SPEED_AVG: None,
                    M.TX_SPEED_AVG: None,
                }
            }
            if now
            else {}
        )

    def test_full_map_with_speeds(self) -> None:
        """All interfaces map to links with counters and speeds."""

        data = {
            _FetchKey.NOW: {
                "WIRED": {"rx": 100, "tx": 200},
                "INTERNET": {"rx": 50, "tx": 60},
                "INTERNET1": {"rx": 8, "tx": 8},
                "BRIDGE": {"rx": 4, "tx": 4},
                "WIRELESS0": {"rx": 10, "tx": 20},
                "LACP1": {"rx": 5, "tx": 7},
                "LACP2": {"rx": 3, "tx": 4},
                "WIRELESS9": {"rx": 1, "tx": 1},
            },
            _FetchKey.PREV: {
                "WIRED": {"rx": 20, "tx": 40},
                "INTERNET": {"rx": 10, "tx": 12},
                "INTERNET1": {"rx": 0, "tx": 0},
                "BRIDGE": {"rx": 0, "tx": 0},
                "WIRELESS0": {"rx": 2, "tx": 4},
                "LACP1": {"rx": 1, "tx": 1},
                "LACP2": {"rx": 1, "tx": 1},
            },
            _FetchKey.DELTA_TIME: 2.0,
        }

        result = translate_state(data, identity=_identity())

        assert result[T.WIRED] == {
            M.RX: 100,
            M.TX: 200,
            M.RX_SPEED: 320.0,
            M.TX_SPEED: 640.0,
        }
        assert result[T.WAN] == {
            M.RX: 50,
            M.TX: 60,
            M.RX_SPEED: 160.0,
            M.TX_SPEED: 192.0,
        }
        assert result[T.WAN_SECONDARY] == {
            M.RX: 8,
            M.TX: 8,
            M.RX_SPEED: 32.0,
            M.TX_SPEED: 32.0,
        }
        assert result[ARWiFiBand.BAND_2G1] == {
            M.RX: 10,
            M.TX: 20,
            M.RX_SPEED: 32.0,
            M.TX_SPEED: 64.0,
        }
        assert result[T.LACP1] == {
            M.RX: 5,
            M.TX: 7,
            M.RX_SPEED: 16.0,
            M.TX_SPEED: 24.0,
        }
        # Cumulative LACP = LACP1 + LACP2
        assert result[T.LACP] == {
            M.RX: 8,
            M.TX: 11,
            M.RX_SPEED: 24.0,
            M.TX_SPEED: 36.0,
        }
        # Unknown wireless unit (no band) is skipped
        assert all(link is not ARWiFiBand.UNKNOWN for link in result)

    def test_overflow_zeroes_speed(self) -> None:
        """A negative counter delta (wrap/reset) zeroes only that speed."""

        data = {
            _FetchKey.NOW: {"WIRED": {"rx": 5, "tx": 200}},
            _FetchKey.PREV: {"WIRED": {"rx": 100, "tx": 40}},
            _FetchKey.DELTA_TIME: 2.0,
        }

        assert translate_state(data, identity=None)[T.WIRED] == {
            M.RX: 5,
            M.TX: 200,
            # rx wrapped -> 0; tx normal -> computed
            M.RX_SPEED: 0.0,
            M.TX_SPEED: 640.0,
        }

    def test_wireless_skipped_without_identity(self) -> None:
        """Wireless interfaces are skipped when no band map is available."""

        data = {
            _FetchKey.NOW: {"WIRELESS0": {"rx": 1, "tx": 2}},
            _FetchKey.PREV: None,
        }

        assert translate_state(data, identity=None) == {}

    @pytest.mark.parametrize(
        "delta_time",
        [0.0, 0.5, None],
        ids=["zero", "sub_second", "none"],
    )
    def test_short_interval_zeroes_speed(self, delta_time: Any) -> None:
        """Intervals under a second (or absent) yield zero speeds."""

        data = {
            _FetchKey.NOW: {"WIRED": {"rx": 5, "tx": 6}},
            _FetchKey.PREV: {"WIRED": {"rx": 1, "tx": 2}},
            _FetchKey.DELTA_TIME: delta_time,
        }

        assert translate_state(data, identity=None)[T.WIRED] == {
            M.RX: 5,
            M.TX: 6,
            M.RX_SPEED: 0.0,
            M.TX_SPEED: 0.0,
        }

    def test_partial_counters(self) -> None:
        """Interfaces with only one counter still map, with a zero speed."""

        data = {
            _FetchKey.NOW: {"WIRED": {"rx": 5}},
            _FetchKey.PREV: None,
        }

        assert translate_state(data, identity=None) == {
            T.WIRED: {M.RX: 5, M.RX_SPEED: 0.0}
        }

    def test_unknown_iface_and_missing_prev_kind(self) -> None:
        """Unknown interfaces drop; a missing prev kind zeroes that speed."""

        data = {
            _FetchKey.NOW: {
                "FOO": {"rx": 1, "tx": 2},
                "WIRED": {"rx": 100, "tx": 200},
            },
            _FetchKey.PREV: {"WIRED": {"rx": 20}},
            _FetchKey.DELTA_TIME: 2.0,
        }

        result = translate_state(data, identity=None)

        # FOO is neither static nor wireless -> dropped
        assert list(result) == [T.WIRED]
        # rx has a previous value -> speed; tx has none -> 0
        assert result[T.WIRED] == {
            M.RX: 100,
            M.TX: 200,
            M.RX_SPEED: 320.0,
            M.TX_SPEED: 0.0,
        }


def test_registers_callable(monkeypatch: pytest.MonkeyPatch) -> None:
    """Importing the submodule registers the interface source."""

    mock_register = Mock()
    monkeypatch.setattr(
        "asusrouter.registry.ARCallableRegistry.register_source",
        mock_register,
    )

    importlib.reload(interface)

    mock_register.assert_called_once_with(
        interface.ARTrafficInterfaceSource,
        fetch_state=interface.fetch_state,
        translate_state=interface.translate_state,
    )
