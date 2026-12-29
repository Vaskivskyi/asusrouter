"""Export tools."""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from datetime import date, time, timedelta
from enum import Enum, StrEnum
import json
from typing import Any

from asusrouter.tools.identifiers.text import ARSensitiveStr
from asusrouter.tools.security import (
    REDACTED_STR,
    ARSecurityLevel,
    ARSensitive,
    Sensitive,
    render,
)


def _plain_enum(value: Enum) -> Any:
    """Convert an enum member to plain data."""

    if isinstance(value, StrEnum):
        return value.value
    return value.name.lower()


def _plain_items(value: Any, level: ARSecurityLevel) -> Any:
    """Convert a value with items to plain data."""

    if isinstance(value, dict):
        return {
            str(to_plain(key, level=level)): to_plain(item, level=level)
            for key, item in value.items()
        }
    if isinstance(value, list | tuple):
        return [to_plain(item, level=level) for item in value]
    # Sorted, so the same set always gives the same output
    if isinstance(value, set | frozenset):
        return sorted((to_plain(item, level=level) for item in value), key=str)
    return {
        field.name: to_plain(getattr(value, field.name), level=level)
        for field in fields(value)
    }


def _plain_scalar(value: Any) -> Any:
    """Convert a value without items to plain data."""

    if value is None or isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, date | time):
        return value.isoformat()
    if isinstance(value, timedelta):
        return value.total_seconds()
    return str(value)


def _plain_sensitive(value: ARSensitive, level: ARSecurityLevel) -> Any:
    """Convert a sensitive value to plain data at the security level."""

    rendered = render(value, level)
    if not isinstance(rendered, ARSensitive):
        return REDACTED_STR
    if isinstance(rendered, Sensitive):
        return to_plain(rendered.value, level=level)
    # The string form of a password stays redacted even when revealed
    if isinstance(rendered, ARSensitiveStr):
        return rendered.value
    return str(rendered)


def to_json(
    value: Any,
    *,
    level: ARSecurityLevel = ARSecurityLevel.SANITIZED,
    **kwargs: Any,
) -> str:
    """Convert any library data to a JSON string."""

    return json.dumps(to_plain(value, level=level), **kwargs)


def to_plain(
    value: Any,
    *,
    level: ARSecurityLevel = ARSecurityLevel.SANITIZED,
) -> Any:
    """Convert any library data to plain JSON-ready values."""

    if isinstance(value, ARSensitive):
        return _plain_sensitive(value, level)
    if isinstance(value, Enum):
        return _plain_enum(value)
    if isinstance(value, dict | list | tuple | set | frozenset) or (
        is_dataclass(value) and not isinstance(value, type)
    ):
        return _plain_items(value, level)
    return _plain_scalar(value)


__all__ = [
    "to_json",
    "to_plain",
]
