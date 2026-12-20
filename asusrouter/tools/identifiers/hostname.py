"""Hostname tools."""

from __future__ import annotations

from asusrouter.tools.identifiers.text import ARSensitiveStr
from asusrouter.tools.security import ARSecurityLevel, hmac_digest

# Bytes of digest used to build a deterministic pseudo-hostname
_MASK_BYTES = 4


class Hostname(ARSensitiveStr):
    """Hostname representation (IP address or DNS name).

    A hostname identifies the user's device, so it is exposed raw only at
    the reasonable level and can be replaced by a deterministic pseudo-host
    when sanitized.
    """

    __slots__ = ()

    reveal_level = ARSecurityLevel.REASONABLE
    maskable = True

    def mask(self) -> Hostname:
        """Return a deterministic pseudo-hostname."""

        digest = hmac_digest(self._value.encode())
        return Hostname(f"host-{digest[:_MASK_BYTES].hex()}")
