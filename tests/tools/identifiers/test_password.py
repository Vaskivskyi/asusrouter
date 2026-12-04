"""Tests for the password tools."""

from __future__ import annotations

from asusrouter.tools.identifiers import Password
from asusrouter.tools.security import (
    REDACTED,
    REDACTED_STR,
    ARSecurityLevel,
    ARSensitive,
)

_PASSWORD = "s3cr3t"


def test_is_sensitive() -> None:
    """Password is sensitive with an UNSAFE reveal level, not maskable."""

    password = Password(_PASSWORD)
    assert isinstance(password, ARSensitive)
    assert password.reveal_level is ARSecurityLevel.UNSAFE
    assert password.maskable is False


def test_value_accessible_but_str_redacted() -> None:
    """Raw value only via value; str and repr never leak it."""

    password = Password(_PASSWORD)
    assert password.value == _PASSWORD
    assert str(password) == REDACTED_STR
    assert repr(password) == f"Password({REDACTED_STR})"
    assert _PASSWORD not in repr(password)


def test_default_mask() -> None:
    """Not maskable, so mask falls back to the redaction marker."""

    assert Password(_PASSWORD).mask() is REDACTED
