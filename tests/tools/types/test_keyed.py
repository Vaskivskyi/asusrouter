"""Tests for the keyed identity mixin."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.tools.types.keyed import ARKeyedMixin


class _Plain(ARKeyedMixin):
    """Keyed by type only."""


class _OtherPlain(ARKeyedMixin):
    """Another type keyed by type only."""


class _Keyed(ARKeyedMixin):
    """Keyed by one field."""

    def __init__(self, value: Any) -> None:
        self.value = value

    def _key(self) -> tuple[Any, ...]:
        return (self.value,)


class TestARKeyedMixin:
    """Tests for ARKeyedMixin."""

    @pytest.mark.parametrize(
        ("first", "second", "equal"),
        [
            (_Plain(), _Plain(), True),
            (_Plain(), _OtherPlain(), False),
            (_Keyed(1), _Keyed(1), True),
            (_Keyed(1), _Keyed(2), False),
        ],
        ids=["same_type", "other_type", "same_key", "other_key"],
    )
    def test_equality_and_hash(
        self, first: ARKeyedMixin, second: ARKeyedMixin, equal: bool
    ) -> None:
        """Equal by exact type and key, with a matching hash."""

        assert (first == second) is equal
        assert (hash(first) == hash(second)) is equal

    def test_not_equal_to_other_objects(self) -> None:
        """A foreign object is never equal."""

        assert _Plain() != object()

    @pytest.mark.parametrize(
        ("instance", "expected"),
        [(_Plain(), "<_Plain>"), (_Keyed(1), "<_Keyed (1,)>")],
        ids=["no_key", "with_key"],
    )
    def test_repr(self, instance: ARKeyedMixin, expected: str) -> None:
        """The repr shows the type and any key."""

        assert repr(instance) == expected
