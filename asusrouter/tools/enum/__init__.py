"""Enum tools for AsusRouter."""

from __future__ import annotations

from typing import Any, Self, cast

from asusrouter.tools.converters.raw import raw_to_int, raw_to_str


def _unknown_or_raise(cls: type, value: Any) -> Any:
    """Return the enum's `UNKNOWN` member, or raise when it is undefined."""

    unknown = getattr(cls, "UNKNOWN", None)
    if unknown is not None:
        return unknown

    raise ValueError(
        f"{cls.__name__}.from_value: cannot resolve {value!r} "
        "and no `UNKNOWN` member is defined"
    )


def _known(cls: type, member: Any) -> Any:
    """Return the member, or None when it is the `UNKNOWN` fallback."""

    return None if member is getattr(cls, "UNKNOWN", None) else member


class FromIntMixin:
    """Mixin providing a `from_value` classmethod for int-based enums.

    Any enum inheriting from this mixin have to define an `UNKNOWN` member.
    """

    @classmethod
    def from_value(cls, value: Any) -> Self:
        """Resolve an enum member."""

        # If already an enum member, return it
        if isinstance(value, cls):
            return value

        # Try integer conversion first
        vint = raw_to_int(value)
        if vint is not None:
            value_map = getattr(cls, "_value2member_map_", {})
            member = value_map.get(vint)
            if member is not None:
                return cast(Self, member)

        # Try key names
        vstr = raw_to_str(value)
        if isinstance(vstr, str):
            member = getattr(cls, vstr.upper(), None)
            if member is not None:
                return cast(Self, member)

        # Fallback to UNKNOWN member if defined on the enum class
        return cast(Self, _unknown_or_raise(cls, value))

    @classmethod
    def from_value_known(cls, value: Any) -> Self | None:
        """Resolve an enum member, None when it falls back to UNKNOWN."""

        return cast("Self | None", _known(cls, cls.from_value(value)))


class FromStrMixin:
    """Mixin providing a `from_value` classmethod for string-based enums.

    Any enum inheriting from this mixin have to define an `UNKNOWN` member.
    """

    @classmethod
    def from_value(cls, value: Any) -> Self:
        """Resolve an enum member from a string value."""

        # If already an enum member, return it
        if isinstance(value, cls):
            return value

        vstr = raw_to_str(value)
        if isinstance(vstr, str):
            # Check whether this is a value
            value_map = getattr(cls, "_value2member_map_", {})
            member = value_map.get(vstr)
            if member is not None:
                return cast(Self, member)

            # Check if a key exists
            member = getattr(cls, vstr.upper(), None)
            if member is not None:
                return cast(Self, member)

        # Fallback to UNKNOWN member if defined on the enum class
        return cast(Self, _unknown_or_raise(cls, value))

    @classmethod
    def from_value_known(cls, value: Any) -> Self | None:
        """Resolve an enum member, None when it falls back to UNKNOWN."""

        return cast("Self | None", _known(cls, cls.from_value(value)))


__all__ = [
    "FromIntMixin",
    "FromStrMixin",
]
