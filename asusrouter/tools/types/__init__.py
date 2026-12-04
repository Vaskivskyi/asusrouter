"""Types tools for AsusRouter."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from asusrouter.tools.types.keyed import ARKeyedMixin

# Universal sync callback
ARCallableType = Callable[..., Any]
# Universal async callback
ARCallbackType = Callable[..., Awaitable[Any]]

__all__ = [
    "ARCallableType",
    "ARCallbackType",
    "ARKeyedMixin",
]
