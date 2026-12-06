"""Clients summary for AsusRouter."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from asusrouter.modules.clients.models import (
    ARClient,
    ARClientConnection,
    ARClientGroupState,
    ARClientLink,
    ARClientsSummary,
)
from asusrouter.modules.common.connection import ARConnectionType
from asusrouter.modules.common.parental_control import ARParentalControlType
from asusrouter.tools.identifiers import MacAddress


def _link_rank(link: ARClientLink) -> tuple[float, float]:
    """Rank a link by its rate, then by its signal."""

    tx = link.tx_speed if link.tx_speed is not None else float("-inf")
    rssi = link.rssi if link.rssi is not None else float("-inf")
    return tx, rssi


def active_link(connection: ARClientConnection) -> ARClientLink | None:
    """Pick the link carrying the traffic, None without wireless links."""

    # The device's own top-level MLO rates are those of the busiest link
    return max(connection.links, key=_link_rank, default=None)


def _connection_rank(
    connection: ARClientConnection,
) -> tuple[bool, bool, float]:
    """Rank a connection: wired first, then the most recent one."""

    since = connection.connected_since
    return (
        connection.type == ARConnectionType.WIRED,
        since is not None,
        since.timestamp() if since is not None else 0.0,
    )


def summarize_client_group(
    clients: dict[MacAddress, ARClient],
    macs: Iterable[MacAddress],
) -> ARClientGroupState:
    """Find the active client of a group and its active link."""

    state = ARClientGroupState()
    best: tuple[bool, bool, float] | None = None
    types: set[ARParentalControlType | None] = set()
    for mac in macs:
        client = clients.get(mac)
        if client is not None:
            types.add(client.parental_control)
        connection = client.connection if client is not None else None
        if client is None or not client.online or connection is None:
            continue
        rank = _connection_rank(connection)
        # Strictly greater: on a tie the earlier MAC of the group wins
        if best is None or rank > best:
            state = ARClientGroupState(
                client=client, link=active_link(connection)
            )
            best = rank
    # One write of every client brings differing rules in line again
    if len(types) == 1:
        state.parental_control = types.pop()
    return state


def summarize_clients(
    clients: dict[MacAddress, ARClient],
) -> ARClientsSummary:
    """Count the online guests and find the latest connected client."""

    guest = 0
    latest: ARClient | None = None
    latest_since: datetime | None = None
    for client in clients.values():
        connection = client.connection
        if not client.online or connection is None:
            continue
        if connection.guest:
            guest += 1
        since = connection.connected_since
        if since is not None and (
            latest_since is None or since > latest_since
        ):
            latest, latest_since = client, since
    return ARClientsSummary(guest=guest, latest=latest)
