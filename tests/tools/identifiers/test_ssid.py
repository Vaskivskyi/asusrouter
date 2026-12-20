"""Tests for the SSID tools."""

from __future__ import annotations

from asusrouter.tools.identifiers import Ssid
from asusrouter.tools.security import REDACTED, ARSecurityLevel, ARSensitive

_SSID = "my-network"


def test_is_sensitive() -> None:
    """SSID is sensitive with a DEFAULT reveal level, not maskable."""

    ssid = Ssid(_SSID)
    assert isinstance(ssid, ARSensitive)
    assert ssid.reveal_level is ARSecurityLevel.DEFAULT
    assert ssid.maskable is False


def test_value_and_str() -> None:
    """The raw value is accessible and shown by str."""

    ssid = Ssid(_SSID)
    assert ssid.value == _SSID
    assert str(ssid) == _SSID
    assert repr(ssid) == f"Ssid({_SSID!r})"


def test_default_mask() -> None:
    """Not maskable, so mask falls back to the redaction marker."""

    assert Ssid(_SSID).mask() is REDACTED
