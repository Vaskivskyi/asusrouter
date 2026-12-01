"""Clients summary for AsusRouter."""

from __future__ import annotations

from datetime import datetime

from asusrouter.modules.clients.model import ARClient, ARClientsSummary
from asusrouter.tools.identifiers import MacAddress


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
