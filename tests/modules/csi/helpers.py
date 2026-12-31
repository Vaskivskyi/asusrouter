"""Helpers for the CSI tests."""

from __future__ import annotations

from collections.abc import Sequence
import math
import struct

from asusrouter.tools.identifiers import MacAddress

ANTENNAS = 4
TONES = 58

MAC = MacAddress.from_value("AA:BB:CC:DD:EE:01")
MAC_OTHER = MacAddress.from_value("AA:BB:CC:DD:EE:02")
MAC_ROUTER = MacAddress.from_value("AA:BB:CC:DD:EE:10")


def wave(shift: float = 0.0) -> list[int]:
    """Build the tones of one antenna."""

    return [
        round(1000 + 500 * math.sin(tone / 5 + shift)) for tone in range(TONES)
    ]


def packet(
    antennas: Sequence[Sequence[int]] | None = None,
    mac: MacAddress = MAC,
) -> bytes:
    """Build a packet from the tones of every antenna."""

    antennas = antennas or [wave()] * ANTENNAS
    values = [
        value
        for tone in range(TONES)
        for antenna in antennas
        for value in (antenna[tone], 0)
    ]
    header = b"\x01\x00\x00\x00" + mac.to_bytes()
    return header.ljust(96, b"\x00") + struct.pack(f"<{len(values)}h", *values)
