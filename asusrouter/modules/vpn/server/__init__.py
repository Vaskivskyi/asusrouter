"""VPN server module for AsusRouter."""

from __future__ import annotations

from asusrouter.modules.vpn.server.action import ARVpnServerAction, run_action
from asusrouter.modules.vpn.server.source import (
    ARVpnServerSource,
    ARVpnServerSourceUniversal,
    fetch_state,
    translate_state,
)

__all__ = [
    "ARVpnServerAction",
    "ARVpnServerSource",
    "ARVpnServerSourceUniversal",
    "fetch_state",
    "run_action",
    "translate_state",
]
