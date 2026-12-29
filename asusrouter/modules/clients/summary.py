"""Clients summary for AsusRouter."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from asusrouter.modules.clients.models import (
    ARClient,
    ARClientConnection,
    ARClientGroupState,
    ARClientLink,
    ARClientLinkRate,
    ARClientPort,
    ARClientsSummary,
)
from asusrouter.modules.common.connection import ARConnectionType
from asusrouter.modules.common.parental_control import ARParentalControlType
from asusrouter.modules.ports import ARPortProperty, ARPortsData, ARPortSpeed
from asusrouter.tools.identifiers import MacAddress
from asusrouter.tools.units import UnitOfDataRate, read_data_rate

_read_mbps = read_data_rate(UnitOfDataRate.MEGABIT_PER_SECOND)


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


def _port_rate(
    ports: dict[MacAddress, ARPortsData], port: ARClientPort
) -> float | None:
    """Read the link rate of an Ethernet port, None when it is down."""

    data = ports.get(port.node)
    for item in data.ports if data is not None else ():
        if item.get(ARPortProperty.NATIVE_NAME) != port.name:
            continue
        speed = item.get(ARPortProperty.LINK_RATE)
        if isinstance(speed, ARPortSpeed) and speed > ARPortSpeed.DOWN:
            rate: float = _read_mbps(speed.value)
            return rate
    return None


def read_link_rate(
    state: ARClientGroupState,
    linked: Iterable[ARClientPort],
    ports: dict[MacAddress, ARPortsData],
) -> ARClientLinkRate:
    """Read the link rate of the active client, wired or wireless.

    A wired client has the rate of its fastest linked port.
    """

    connection = state.client.connection if state.client is not None else None
    if connection is None:
        return ARClientLinkRate()
    if connection.type != ARConnectionType.WIRED:
        return ARClientLinkRate(
            rate=state.link.tx_speed if state.link is not None else None
        )

    best = ARClientLinkRate()
    for port in linked:
        # The client was moved, its port on another node is not in use
        if connection.node is not None and port.node != connection.node:
            continue
        rate = _port_rate(ports, port)
        if rate is not None and (best.rate is None or rate > best.rate):
            best = ARClientLinkRate(rate=rate, port=port)
    return best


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
