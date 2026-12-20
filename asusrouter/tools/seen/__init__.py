"""Seen-value tools for AsusRouter."""

from __future__ import annotations

from collections.abc import Hashable
import threading


class ARSeenSet:
    """Thread-safe set of values already seen, e.g. to warn only once."""

    def __init__(self) -> None:
        """Initialize an empty set."""

        self._seen: set[Hashable] = set()
        self._lock = threading.Lock()

    def add(self, value: Hashable) -> bool:
        """Add the value; True only the first time it is seen."""

        with self._lock:
            if value in self._seen:
                return False
            self._seen.add(value)
            return True

    def clear(self) -> None:
        """Forget every seen value."""

        with self._lock:
            self._seen.clear()


__all__ = ["ARSeenSet"]
