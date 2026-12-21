"""Clients module for AsusRouter."""

from __future__ import annotations

from asusrouter.modules.clients.action import ARClientsRescanAction, run_action
from asusrouter.modules.clients.count import (
    ARClientsCountSource,
    ARClientsCountSourceUniversal,
    ARClientsWirelessCountSource,
    ARClientsWirelessCountSourceUniversal,
)
from asusrouter.modules.clients.models import (
    ARClient,
    ARClientConnection,
    ARClientGroupState,
    ARClientLink,
    ARClientsCount,
    ARClientsSummary,
)
from asusrouter.modules.clients.source import (
    ARClientsSource,
    ARClientsSourceUniversal,
    fetch_state,
    translate_state,
)
from asusrouter.modules.clients.summary import (
    active_link,
    summarize_client_group,
    summarize_clients,
)

__all__ = [
    "ARClient",
    "ARClientConnection",
    "ARClientGroupState",
    "ARClientLink",
    "ARClientsCount",
    "ARClientsCountSource",
    "ARClientsCountSourceUniversal",
    "ARClientsRescanAction",
    "ARClientsSource",
    "ARClientsSourceUniversal",
    "ARClientsWirelessCountSource",
    "ARClientsWirelessCountSourceUniversal",
    "ARClientsSummary",
    "active_link",
    "fetch_state",
    "run_action",
    "summarize_client_group",
    "summarize_clients",
    "translate_state",
]
