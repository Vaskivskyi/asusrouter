"""Password tools."""

from __future__ import annotations

from asusrouter.tools.identifiers.text import ARSensitiveStr
from asusrouter.tools.security import REDACTED_STR, ARSecurityLevel


class Password(ARSensitiveStr):
    """Password representation.

    A password is a secret: its raw value is exposed only at the unsafe
    security level, and its string form is always redacted to prevent
    accidental leaks in logs or tracebacks. Use `value` for explicit access.
    """

    __slots__ = ()

    reveal_level = ARSecurityLevel.UNSAFE
    maskable = False

    def __str__(self) -> str:
        """Return the redacted representation."""

        return REDACTED_STR

    def __repr__(self) -> str:
        """Return the redacted representation."""

        return f"Password({REDACTED_STR})"
