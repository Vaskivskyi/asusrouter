"""Username tools."""

from __future__ import annotations

from asusrouter.tools.identifiers.text import ARSensitiveStr
from asusrouter.tools.security import REDACTED_STR, ARSecurityLevel


class Username(ARSensitiveStr):
    """Login name representation."""

    __slots__ = ()

    reveal_level = ARSecurityLevel.UNSAFE
    maskable = False

    def __str__(self) -> str:
        """Return the redacted representation."""

        return REDACTED_STR

    def __repr__(self) -> str:
        """Return the redacted representation."""

        return f"Username({REDACTED_STR})"
