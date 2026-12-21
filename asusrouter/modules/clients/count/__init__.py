"""Connected clients count module for AsusRouter."""

from __future__ import annotations

from asusrouter.modules.clients.count.source import (
    ARClientsCountSource,
    ARClientsCountSourceUniversal,
    fetch_state,
    target_node_macs,
)
from asusrouter.modules.clients.count.wireless import (
    ARClientsWirelessCountSource,
    ARClientsWirelessCountSourceUniversal,
)

__all__ = [
    "ARClientsCountSource",
    "ARClientsCountSourceUniversal",
    "ARClientsWirelessCountSource",
    "ARClientsWirelessCountSourceUniversal",
    "fetch_state",
    "target_node_macs",
]
