"""Serial number tools."""

from __future__ import annotations

from asusrouter.tools.identifiers.text import ARSensitiveStr
from asusrouter.tools.security import ARSecurityLevel, hmac_digest

# Bytes of digest used to build a deterministic pseudo-serial
_MASK_BYTES = 4


class Serial(ARSensitiveStr):
    """Serial number representation."""

    __slots__ = ()

    reveal_level = ARSecurityLevel.REASONABLE
    maskable = True

    def mask(self) -> Serial:
        """Return a deterministic pseudo-serial."""

        digest = hmac_digest(self._value.encode())
        return Serial(f"sn-{digest[:_MASK_BYTES].hex()}")
