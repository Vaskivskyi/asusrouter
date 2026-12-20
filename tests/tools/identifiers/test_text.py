"""Tests for the shared string identifier base."""

from __future__ import annotations

import pytest

from asusrouter.tools.identifiers import (
    Hostname,
    Password,
    Serial,
    Ssid,
    Username,
)
from asusrouter.tools.identifiers.text import ARSensitiveStr

TYPES = [Hostname, Password, Serial, Ssid, Username]


@pytest.mark.parametrize("kind", TYPES)
class TestARSensitiveStr:
    """Shared behaviour of every string identifier."""

    def test_value(self, kind: type[ARSensitiveStr]) -> None:
        """The raw value is kept as a string."""

        assert kind(123).value == "123"

    def test_from_value(self, kind: type[ARSensitiveStr]) -> None:
        """An instance is returned as is, anything else is wrapped."""

        instance = kind("abc")

        assert kind.from_value(instance) is instance
        assert kind.from_value("abc") == instance

    @pytest.mark.parametrize("empty", [None, ""])
    def test_from_value_safe_empty(
        self, kind: type[ARSensitiveStr], empty: str | None
    ) -> None:
        """A missing or empty value gives None."""

        assert kind.from_value_safe(empty) is None

    def test_from_value_safe(self, kind: type[ARSensitiveStr]) -> None:
        """An instance is returned as is, a value is wrapped."""

        instance = kind("abc")

        assert kind.from_value_safe(instance) is instance
        assert kind.from_value_safe("abc") == instance

    def test_equality_and_hash(self, kind: type[ARSensitiveStr]) -> None:
        """Equal to the same type or string with the same value."""

        assert kind("abc") == kind("abc")
        assert kind("abc") == "abc"
        assert kind("abc") != kind("xyz")
        assert kind("abc") != 123
        assert hash(kind("abc")) == hash(kind("abc"))

    def test_not_equal_to_other_type(self, kind: type[ARSensitiveStr]) -> None:
        """The same value in another identifier type is not equal."""

        other = next(item for item in TYPES if item is not kind)

        assert kind("abc") != other("abc")


@pytest.mark.parametrize("kind", [Hostname, Serial, Ssid])
def test_repr(kind: type[ARSensitiveStr]) -> None:
    """The representation shows the type and the raw value."""

    assert repr(kind("abc")) == f"{kind.__name__}('abc')"
