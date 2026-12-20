"""Tests for the seen-value tools."""

from __future__ import annotations

from asusrouter.tools.seen import ARSeenSet


class TestARSeenSet:
    """Tests for ARSeenSet."""

    def test_add_first_time_only(self) -> None:
        """Only the first add of a value is new."""

        seen = ARSeenSet()

        assert seen.add("a") is True
        assert seen.add("a") is False
        assert seen.add("b") is True

    def test_clear(self) -> None:
        """A cleared set reports values as new again."""

        seen = ARSeenSet()
        seen.add("a")
        seen.clear()

        assert seen.add("a") is True
