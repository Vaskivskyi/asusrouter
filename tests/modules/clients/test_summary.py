"""Tests for the clients summary."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from asusrouter.modules.clients.models import (
    ARClient,
    ARClientConnection,
    ARClientGroupState,
    ARClientLink,
    ARClientLinkRate,
    ARClientPort,
)
from asusrouter.modules.clients.summary import (
    active_link,
    read_link_rate,
    summarize_client_group,
    summarize_clients,
)
from asusrouter.modules.common.connection import ARConnectionType
from asusrouter.modules.common.parental_control import ARParentalControlType
from asusrouter.modules.ports import ARPortProperty, ARPortsData, ARPortSpeed
from asusrouter.tools.identifiers import MacAddress

_C1 = MacAddress.from_value("AA:BB:CC:00:00:11")
_C2 = MacAddress.from_value("AA:BB:CC:00:00:12")
_C3 = MacAddress.from_value("AA:BB:CC:00:00:13")
_EARLY = datetime(2026, 1, 1, tzinfo=UTC)
_LATE = datetime(2026, 1, 2, tzinfo=UTC)

_WIRED = ARConnectionType.WIRED
_WIRELESS = ARConnectionType.WIRELESS


def _client(
    mac: MacAddress,
    *,
    online: bool = True,
    guest: bool = False,
    since: datetime | None = None,
    kind: ARConnectionType = _WIRELESS,
    links: list[ARClientLink] | None = None,
) -> ARClient:
    return ARClient(
        mac=mac,
        online=online,
        connection=ARClientConnection(
            type=kind,
            guest=guest,
            connected_since=since,
            links=links or [],
        ),
    )


class TestActiveLink:
    """Tests for active_link."""

    def test_no_links(self) -> None:
        """A connection without links (wired) has no active link."""

        assert active_link(ARClientConnection(type=_WIRED)) is None

    def test_single_link(self) -> None:
        """A single link is the active one, even without metrics."""

        link = ARClientLink()

        assert active_link(ARClientConnection(links=[link])) is link

    @pytest.mark.parametrize(
        ("links", "expected"),
        [
            # The busiest link wins over the stronger one, as on the device
            (
                [
                    ARClientLink(rssi=-63, tx_speed=1020.8),
                    ARClientLink(rssi=-67, tx_speed=3629.6),
                ],
                1,
            ),
            (
                [
                    ARClientLink(rssi=-70, tx_speed=100.0),
                    ARClientLink(rssi=-60, tx_speed=100.0),
                ],
                1,
            ),
            (
                [
                    ARClientLink(rssi=-40),
                    ARClientLink(rssi=-80, tx_speed=0.0),
                ],
                1,
            ),
            (
                [
                    ARClientLink(rssi=-90, tx_speed=50.0),
                    ARClientLink(tx_speed=50.0),
                ],
                0,
            ),
            ([ARClientLink(), ARClientLink()], 0),
        ],
        ids=["rate", "rssi_tiebreak", "no_rate", "no_rssi", "tie"],
    )
    def test_mlo_pick(self, links: list[ARClientLink], expected: int) -> None:
        """MLO: the highest rate wins, then the strongest signal."""

        connection = ARClientConnection(mlo=True, links=links)

        assert active_link(connection) is links[expected]


_NODE = MacAddress.from_value("AA:BB:CC:00:00:01")
_OTHER_NODE = MacAddress.from_value("AA:BB:CC:00:00:02")
_L1 = ARClientPort(_NODE, "L1")
_L2 = ARClientPort(_NODE, "L2")
_L3 = ARClientPort(_NODE, "L3")
_L4 = ARClientPort(_NODE, "L4")
_OTHER = ARClientPort(_OTHER_NODE, "L1")
_PORTS = {
    _NODE: ARPortsData(
        info={},
        ports=[
            {
                ARPortProperty.NATIVE_NAME: name,
                ARPortProperty.LINK_RATE: speed,
            }
            for name, speed in (
                ("L1", ARPortSpeed.MBPS_1000),
                ("L2", ARPortSpeed.MBPS_2500),
                ("L3", ARPortSpeed.DOWN),
                ("L4", ARPortSpeed.UNKNOWN),
            )
        ],
    ),
    _OTHER_NODE: ARPortsData(
        info={},
        ports=[
            {
                ARPortProperty.NATIVE_NAME: "L1",
                ARPortProperty.LINK_RATE: ARPortSpeed.MBPS_10000,
            }
        ],
    ),
}


class TestReadLinkRate:
    """Tests for read_link_rate."""

    @pytest.mark.parametrize(
        ("node", "linked", "expected"),
        [
            (_NODE, [_L1], ARClientLinkRate(1e9, _L1)),
            # The fastest one, never the sum
            (_NODE, [_L1, _L2, _L3], ARClientLinkRate(2.5e9, _L2)),
            (_NODE, [_L2, _L1], ARClientLinkRate(2.5e9, _L2)),
            # A port of another node is not in use
            (_NODE, [_OTHER, _L1], ARClientLinkRate(1e9, _L1)),
            (_NODE, [_OTHER], ARClientLinkRate()),
            (None, [_L1], ARClientLinkRate(1e9, _L1)),
            (_NODE, [_L3], ARClientLinkRate()),
            (_NODE, [_L4], ARClientLinkRate()),
            (_NODE, [ARClientPort(_NODE, "L9")], ARClientLinkRate()),
            (_C1, [ARClientPort(_C1, "L1")], ARClientLinkRate()),
            (_NODE, [], ARClientLinkRate()),
        ],
        ids=[
            "one",
            "fastest",
            "fastest_first",
            "moved_and_current",
            "moved",
            "unknown_node",
            "down",
            "unknown_speed",
            "unknown_port",
            "no_ports_data",
            "not_linked",
        ],
    )
    def test_wired(
        self,
        node: MacAddress | None,
        linked: list[ARClientPort],
        expected: ARClientLinkRate,
    ) -> None:
        """A wired client has the rate of its fastest linked port."""

        client = _client(_C1, kind=_WIRED)
        assert client.connection is not None
        client.connection.node = node

        assert (
            read_link_rate(ARClientGroupState(client=client), linked, _PORTS)
            == expected
        )

    @pytest.mark.parametrize(
        ("link", "expected"),
        [(ARClientLink(tx_speed=866e6), 866e6), (None, None)],
    )
    def test_wireless(
        self, link: ARClientLink | None, expected: float | None
    ) -> None:
        """A wireless client never has the rate of its port."""

        state = ARClientGroupState(client=_client(_C1), link=link)

        assert read_link_rate(state, [_L1], _PORTS) == ARClientLinkRate(
            expected
        )

    def test_offline(self) -> None:
        """An offline client has no rate, even with its port up."""

        assert (
            read_link_rate(ARClientGroupState(), [_L1], _PORTS)
            == ARClientLinkRate()
        )


class TestSummarizeClientGroup:
    """Tests for summarize_client_group."""

    def test_empty_group(self) -> None:
        """No MACs: offline, nothing active."""

        state = summarize_client_group({_C1: _client(_C1)}, [])

        assert state.online is False
        assert state.client is None
        assert state.link is None

    def test_skips_unknown_offline_and_unconnected(self) -> None:
        """Unknown, offline or connection-less clients are never active."""

        clients = {
            _C1: _client(_C1, online=False, kind=_WIRED),
            _C2: ARClient(mac=_C2, online=True),
        }

        state = summarize_client_group(clients, [_C1, _C2, _C3])

        assert state.online is False
        assert state.client is None

    @pytest.mark.parametrize(
        ("kind1", "since1", "kind2", "since2", "expected"),
        [
            (_WIRED, _EARLY, _WIRELESS, _LATE, _C1),
            (_WIRELESS, _LATE, _WIRED, None, _C2),
            (_WIRELESS, _EARLY, _WIRELESS, _LATE, _C2),
            (_WIRELESS, None, _WIRELESS, _EARLY, _C2),
            (_WIRED, _LATE, _WIRED, _EARLY, _C1),
            (_WIRELESS, _EARLY, _WIRELESS, _EARLY, _C1),
        ],
        ids=[
            "wired_first",
            "wired_no_since",
            "newest",
            "known_since",
            "both_wired",
            "tie_first_mac",
        ],
    )
    def test_active_pick(
        self,
        kind1: ARConnectionType,
        since1: datetime | None,
        kind2: ARConnectionType,
        since2: datetime | None,
        expected: MacAddress,
    ) -> None:
        """Wired first, then the most recent connection."""

        clients = {
            _C1: _client(_C1, kind=kind1, since=since1),
            _C2: _client(_C2, kind=kind2, since=since2),
        }

        state = summarize_client_group(clients, [_C1, _C2])

        assert state.online is True
        assert state.client is clients[expected]

    def test_link_of_active_client(self) -> None:
        """The link comes from the active client, not another one."""

        busy = ARClientLink(tx_speed=10.0)
        clients = {
            _C1: _client(
                _C1, since=_EARLY, links=[ARClientLink(tx_speed=500.0)]
            ),
            _C2: _client(_C2, since=_LATE, links=[busy, ARClientLink()]),
        }

        state = summarize_client_group(clients, [_C1, _C2])

        assert state.client is clients[_C2]
        assert state.link is busy

    def test_wired_has_no_link(self) -> None:
        """An active wired client has no link."""

        clients = {_C1: _client(_C1, kind=_WIRED)}

        state = summarize_client_group(clients, [_C1])

        assert state.client is clients[_C1]
        assert state.link is None


class TestSummarizeClients:
    """Tests for summarize_clients."""

    def test_empty(self) -> None:
        """No clients: no guests, no latest."""

        summary = summarize_clients({})

        assert summary.guest == 0
        assert summary.latest is None

    def test_counts_online_guests(self) -> None:
        """Only online guests are counted."""

        clients = {
            _C1: _client(_C1, guest=True),
            _C2: _client(_C2, guest=True, online=False),
            _C3: _client(_C3),
        }

        assert summarize_clients(clients).guest == 1

    def test_latest_is_newest_online(self) -> None:
        """The latest is the online client connected most recently."""

        clients = {
            _C1: _client(_C1, since=_LATE),
            _C2: _client(_C2, since=_EARLY),
            _C3: _client(_C3, since=None),
        }

        assert summarize_clients(clients).latest is clients[_C1]

    def test_latest_skips_offline_and_unconnected(self) -> None:
        """Offline or connection-less clients are never the latest."""

        clients = {
            _C1: _client(_C1, online=False, since=_LATE),
            _C2: ARClient(mac=_C2, online=True),
            _C3: _client(_C3, since=_EARLY),
        }

        assert summarize_clients(clients).latest is clients[_C3]


_BLOCK = ARParentalControlType.BLOCK
_TIME = ARParentalControlType.TIME
_UNKNOWN = ARParentalControlType.UNKNOWN


@pytest.mark.parametrize(
    ("types", "expected"),
    [
        # Offline or online, every reported client counts
        ({_C1: _BLOCK, _C2: _BLOCK}, _BLOCK),
        ({_C1: None, _C2: None}, None),
        # A client not reported does not count
        ({_C1: _TIME}, _TIME),
        ({_C1: _BLOCK, _C2: None}, _UNKNOWN),
        ({_C1: _BLOCK, _C2: _TIME}, _UNKNOWN),
        ({}, _UNKNOWN),
    ],
)
def test_summarize_client_group_parental_control(
    types: dict[MacAddress, ARParentalControlType | None],
    expected: ARParentalControlType | None,
) -> None:
    """The group has the rule type its clients share, UNKNOWN otherwise."""

    clients = {
        mac: ARClient(mac=mac, online=mac == _C1, parental_control=type_)
        for mac, type_ in types.items()
    }

    state = summarize_client_group(clients, [_C1, _C2])

    assert state.parental_control is expected
