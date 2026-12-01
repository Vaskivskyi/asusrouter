"""Tests for the clients summary."""

from __future__ import annotations

from datetime import UTC, datetime

from asusrouter.modules.clients.model import ARClient, ARClientConnection
from asusrouter.modules.clients.summary import summarize_clients
from asusrouter.tools.identifiers import MacAddress

_C1 = MacAddress.from_value("AA:BB:CC:00:00:11")
_C2 = MacAddress.from_value("AA:BB:CC:00:00:12")
_C3 = MacAddress.from_value("AA:BB:CC:00:00:13")
_EARLY = datetime(2026, 1, 1, tzinfo=UTC)
_LATE = datetime(2026, 1, 2, tzinfo=UTC)


def _client(
    mac: MacAddress,
    *,
    online: bool = True,
    guest: bool = False,
    since: datetime | None = None,
) -> ARClient:
    return ARClient(
        mac=mac,
        online=online,
        connection=ARClientConnection(guest=guest, connected_since=since),
    )


def test_empty() -> None:
    """No clients: no guests, no latest."""

    summary = summarize_clients({})

    assert summary.guest == 0
    assert summary.latest is None


def test_counts_online_guests() -> None:
    """Only online guests are counted."""

    clients = {
        _C1: _client(_C1, guest=True),
        _C2: _client(_C2, guest=True, online=False),
        _C3: _client(_C3),
    }

    assert summarize_clients(clients).guest == 1


def test_latest_is_newest_online() -> None:
    """The latest is the online client connected most recently."""

    clients = {
        _C1: _client(_C1, since=_LATE),
        _C2: _client(_C2, since=_EARLY),
        _C3: _client(_C3, since=None),
    }

    assert summarize_clients(clients).latest is clients[_C1]


def test_latest_skips_offline_and_unconnected() -> None:
    """Offline or connection-less clients are never the latest."""

    clients = {
        _C1: _client(_C1, online=False, since=_LATE),
        _C2: ARClient(mac=_C2, online=True),
        _C3: _client(_C3, since=_EARLY),
    }

    assert summarize_clients(clients).latest is clients[_C3]
