"""SSID tools."""

from __future__ import annotations

from asusrouter.tools.identifiers.text import ARSensitiveStr
from asusrouter.tools.security import ARSecurityLevel


class Ssid(ARSensitiveStr):
    """WiFi SSID representation.

    An SSID is broadcast unless the network is hidden, so it is shown by
    default and only hidden under a strict security level.
    """

    __slots__ = ()

    reveal_level = ARSecurityLevel.DEFAULT
    maskable = False
