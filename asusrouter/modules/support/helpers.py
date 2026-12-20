"""Helper for the support module."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, TypeVar

from asusrouter.modules.support.flag import ARSupportType
from asusrouter.tools.converters.raw import raw_to_int
from asusrouter.tools.readers import is_true_in_dict

_K = TypeVar("_K")
_T = TypeVar("_T")


def make_bool_translator(
    key: str, *, negate: bool = False
) -> Callable[[dict[str, Any]], bool]:
    """Create a bool translator for the given support key."""

    def translate(data: dict[str, Any]) -> bool:
        result = is_true_in_dict(key, data)
        return not result if negate else result

    return translate


def make_enum_translator(
    table: dict[str, _T], default: _T
) -> Callable[[dict[str, Any]], _T]:
    """Create a translator returning the first matching value or default."""

    def translate(data: dict[str, Any]) -> _T:
        for key, value in table.items():
            if is_true_in_dict(key, data):
                return value
        return default

    return translate


def make_list_translator(
    table: dict[str, _T],
) -> Callable[[dict[str, Any]], list[_T]]:
    """Create a list translator for the given support value table."""

    def translate(data: dict[str, Any]) -> list[_T]:
        return [
            value for key, value in table.items() if is_true_in_dict(key, data)
        ]

    return translate


def read_flags(
    table: Mapping[str, _K], data: dict[str, Any]
) -> dict[_K, bool]:
    """Read the capabilities whose support flags are set."""

    return {
        capability: True
        for key, capability in table.items()
        if is_true_in_dict(key, data)
    }


def read_ints(table: Mapping[str, _K], data: dict[str, Any]) -> dict[_K, int]:
    """Read the capabilities reported as a non-zero integer."""

    return {
        capability: value
        for key, capability in table.items()
        if (value := raw_to_int(data.get(key)))
    }


def support_available(
    support: dict[ARSupportType, Any], key: ARSupportType
) -> bool:
    """Return True if the bool support flag is set."""

    return support.get(key) is True


def support_available_in(
    support: dict[ARSupportType, Any], key: ARSupportType, item: Any
) -> bool:
    """Return True if item is present in the list or dict under the key."""

    value = support.get(key)
    return isinstance(value, list | dict) and item in value


def support_capability(
    support: dict[ARSupportType, Any], key: ARSupportType, capability: Any
) -> Any:
    """Return a capability's value from the capabilities dict under the key."""

    value = support.get(key)
    return value.get(capability) if isinstance(value, dict) else None


def support_value(
    support: dict[ARSupportType, Any], key: ARSupportType
) -> Any:
    """Return the support value for the given key."""

    return support.get(key)
