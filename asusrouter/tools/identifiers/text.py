"""Shared base for string identifiers."""

from __future__ import annotations

from typing import Any, Self

from asusrouter.tools.security import ARSensitive


class ARSensitiveStr(ARSensitive):
    """Sensitive value held as a string.

    Subclasses declare `reveal_level` and `maskable`, and override `mask`
    or the string forms when they differ.
    """

    __slots__ = ("_value",)

    def __init__(self, value: Any) -> None:
        """Initialize the value."""

        self._value = str(value)

    @classmethod
    def from_value(cls, value: Any) -> Self:
        """Create an instance, returning the same one if already one."""

        if isinstance(value, cls):
            return value
        return cls(value)

    @classmethod
    def from_value_safe(cls, value: Any) -> Self | None:
        """Create an instance, or None for a missing or empty value."""

        if value is None:
            return None
        if isinstance(value, cls):
            return value
        if str(value) == "":
            return None
        return cls(value)

    @property
    def value(self) -> str:
        """Return the raw value."""

        return self._value

    def __str__(self) -> str:
        """Return the raw value."""

        return self._value

    def __repr__(self) -> str:
        """Return the representation."""

        return f"{type(self).__name__}({self._value!r})"

    def __eq__(self, other: object) -> bool:
        """Equal to the same type or a plain string with the same value."""

        if isinstance(other, type(self)):
            return self._value == other._value
        if isinstance(other, str):
            return self._value == other
        return NotImplemented

    def __hash__(self) -> int:
        """Return the hash of the value."""

        return hash(self._value)


__all__ = [
    "ARSensitiveStr",
]
