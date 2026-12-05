"""Diagnostics endpoint helpers."""

from __future__ import annotations

import time
from typing import Any

# Newest of several points (a single point is unreliable for sparse
# nodes); 60/30 matches the device dashboard
DIAG_DURATION = 60
DIAG_POINT = 30


def diag_window() -> dict[str, Any]:
    """Build the diagnostics time window request fields."""

    return {
        "ts": int(time.time()),
        "duration": DIAG_DURATION,
        "point": DIAG_POINT,
    }


def read_diag_contents(data: Any) -> list[Any] | None:
    """Read the diagnostics rows from a parsed reply, or None."""

    contents = data.get("contents") if isinstance(data, dict) else None
    return contents if isinstance(contents, list) else None


__all__ = [
    "DIAG_DURATION",
    "DIAG_POINT",
    "diag_window",
    "read_diag_contents",
]
