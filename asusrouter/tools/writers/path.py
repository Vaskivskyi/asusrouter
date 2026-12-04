"""File path tokens for written device data."""

from __future__ import annotations

import re
from typing import Final

# Path token for an incomplete identity
UNKNOWN_IDENTITY: Final[str] = "unknown"

_UNSAFE_PATH = re.compile(r"[^A-Za-z0-9._-]+")


def path_token(value: str | None) -> str:
    """Reduce a value to a token safe to put in a file name."""

    token = _UNSAFE_PATH.sub("_", value or "").strip("_")

    return token or UNKNOWN_IDENTITY


__all__ = [
    "UNKNOWN_IDENTITY",
    "path_token",
]
