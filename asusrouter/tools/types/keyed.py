"""Keyed identity."""

from __future__ import annotations

from typing import Any


class ARKeyedMixin:
    """Equality, hashing and repr by exact type and `_key()`.

    The empty default key makes every instance of a type equal;
    subclasses with defining fields override `_key` only.
    """

    def _key(self) -> tuple[Any, ...]:
        """Return the defining fields for equality and hashing."""

        return ()

    def __eq__(self, other: object) -> bool:
        """Equal by exact type and defining fields."""

        if type(other) is not type(self):
            return NotImplemented
        return self._key() == other._key()

    def __hash__(self) -> int:
        """Hash by type and defining fields."""

        return hash((type(self), *self._key()))

    def __repr__(self) -> str:
        """Representation by type and defining fields."""

        key = self._key()
        name = type(self).__name__
        return f"<{name} {key!r}>" if key else f"<{name}>"


__all__ = [
    "ARKeyedMixin",
]
