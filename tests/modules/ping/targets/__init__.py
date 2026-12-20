"""Tests for the ping targets sub-feature."""

from __future__ import annotations

from unittest.mock import AsyncMock

from asusrouter.modules.nvram import ARNvramType
from asusrouter.modules.ping.targets import ARPingTarget
from asusrouter.tools.identifiers.ip import IpAddress

RAW = "<Cloudflare>1.1.1.1<Cloudflare>1.0.0.1<Google>8.8.8.8"


def ip(value: str) -> IpAddress:
    """Build an Ip address from a string."""

    address = IpAddress.from_value_safe(value)
    assert address is not None
    return address


def target(name: str, address: str) -> ARPingTarget:
    """Build a ping target."""

    return ARPingTarget(name=name, ip=ip(address))


def list_callback(raw: str | None) -> AsyncMock:
    """Build a fetch_data_callback returning the given dns_ping_list value."""

    return AsyncMock(return_value={ARNvramType.DNS_PING_LIST: raw})


__all__ = [
    "RAW",
    "ip",
    "list_callback",
    "target",
]
