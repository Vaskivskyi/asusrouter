"""Reader for the ASUS netdev byte-counter payloads."""

from __future__ import annotations

import re

# Nested `'IFACE':{rx:0x..,tx:0x..}` from `update.cgi?output=netdev`
_NETDEV_NESTED_RE = re.compile(
    r"'(\w+)'\s*:\s*\{\s*rx\s*:\s*(0x[0-9a-fA-F]+)\s*,"
    r"\s*tx\s*:\s*(0x[0-9a-fA-F]+)\s*\}"
)
# Flat `"IFACE_rx":"0x.."` from the legacy appGet `netdev` hook
_NETDEV_FLAT_RE = re.compile(r'"(\w+)_(rx|tx)"\s*:\s*"(0x[0-9a-fA-F]+)"')


def read_netdev(content: str) -> dict[str, list[dict[str, int]]]:
    """Parse a netdev payload into the byte counters of every entry.

    Handles both the `update.cgi` JS literal (nested, bare keys, single
    quotes) and the legacy appGet hook (flat `IFACE_rx` keys). Neither is
    parsed as JSON on purpose: the firmware repeats a name for every
    interface it maps to it (on PPPoE both the WAN port and `ppp0` are
    `INTERNET`), so each entry is kept, in the device's order.
    """

    result: dict[str, list[dict[str, int]]] = {}
    for iface, rx, tx in _NETDEV_NESTED_RE.findall(content):
        result.setdefault(iface, []).append(
            {"rx": int(rx, 16), "tx": int(tx, 16)}
        )
    for iface, kind, value in _NETDEV_FLAT_RE.findall(content):
        entries = result.setdefault(iface, [])
        # The n-th `_rx` and the n-th `_tx` of a name are one entry
        entry = next((item for item in entries if kind not in item), None)
        if entry is None:
            entry = {}
            entries.append(entry)
        entry[kind] = int(value, 16)
    return result
