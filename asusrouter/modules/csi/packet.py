"""CSI packets for AsusRouter."""

from __future__ import annotations

import logging
from math import hypot, sqrt
from operator import mul
from statistics import median
import struct

from asusrouter.tools.identifiers import MacAddress

_LOGGER = logging.getLogger(__name__)

# The layout is not documented, it was read from recorded packets
_ANTENNAS = 4
_HEADER_SIZE = 96
_MAC = slice(4, 10)
_PACKET_SIZE = 1024
_TONES = struct.Struct(f"<{(_PACKET_SIZE - _HEADER_SIZE) // 2}h")

# Shape of the signal per antenna, None for an antenna without a signal
ARCsiShape = tuple[tuple[float, ...] | None, ...]


def _get_antenna_shape(
    tones: list[float], lowest: float, highest: float
) -> tuple[float, ...] | None:
    """Get the shape of one antenna, its strength does not matter."""

    if median(tones) < lowest:
        return None
    # A few tones can be far off in every packet
    limited = [min(tone, highest) for tone in tones]
    mean = sum(limited) / len(limited)
    centred = [tone - mean for tone in limited]
    size = sqrt(sum(map(mul, centred, centred)))
    return tuple(tone / size for tone in centred) if size else None


def read_shape(
    packet: bytes,
    mac: MacAddress,
    *,
    strength_max: float,
    strength_min: float,
) -> ARCsiShape | None:
    """Read the shape of the signal, None when not from the target."""

    if packet[_MAC] != mac.to_bytes():
        return None
    if len(packet) != _PACKET_SIZE:
        _LOGGER.debug("Unknown CSI packet size: %d", len(packet))
        return None

    values = _TONES.unpack_from(packet, _HEADER_SIZE)
    tones = list(map(hypot, values[::2], values[1::2]))
    used = [tone for tone in tones if tone]
    if not used:
        return None

    usual = median(used)
    shape = tuple(
        _get_antenna_shape(
            tones[antenna::_ANTENNAS],
            usual * strength_min,
            usual * strength_max,
        )
        for antenna in range(_ANTENNAS)
    )
    return shape if any(shape) else None


def compare_shapes(first: ARCsiShape, second: ARCsiShape) -> float:
    """Compare two shapes, 0 when they are equal."""

    matches = [
        sum(map(mul, one, other))
        for one, other in zip(first, second, strict=True)
        if one is not None and other is not None
    ]
    return 1 - sum(matches) / len(matches) if matches else 1.0


__all__ = [
    "ARCsiShape",
    "compare_shapes",
    "read_shape",
]
