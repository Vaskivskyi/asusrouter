"""Tests for the nvram-list readers."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.tools.readers.nvram_list import (
    decode,
    get_field,
    split_fields,
    split_parallel,
    split_rows,
    split_table,
)


class TestDecode:
    """Tests for decode."""

    def test_decodes_separators(self) -> None:
        """Char-encoded separators decode to `<`/`>`."""

        assert decode("&#60a&#62b") == "<a>b"

    def test_plain_passthrough(self) -> None:
        """A plain string passes through unchanged."""

        assert decode("<a>b") == "<a>b"

    @pytest.mark.parametrize("raw", [None, 5, ["<a>"]])
    def test_non_string(self, raw: Any) -> None:
        """A non-string yields an empty string."""

        assert decode(raw) == ""


class TestSplitFields:
    """Tests for split_fields."""

    def test_splits_fields(self) -> None:
        """An encoded `>`-joined list splits into its fields."""

        assert split_fields("a&#62b>c") == ["a", "b", "c"]

    def test_keeps_empty_fields(self) -> None:
        """Empty fields stay, so parallel lists keep their positions."""

        assert split_fields("a>>c") == ["a", "", "c"]

    @pytest.mark.parametrize("raw", [None, "", 5])
    def test_no_data(self, raw: Any) -> None:
        """No list reads as no fields."""

        assert split_fields(raw) == []


class TestSplitRows:
    """Tests for split_rows."""

    def test_splits_rows(self) -> None:
        """Rows split on `<`, decoded first."""

        assert split_rows("&#60a&#62b&#60c") == ["", "a>b", "c"]

    def test_keeps_empty_rows(self) -> None:
        """Empty rows are kept, so positional lists stay aligned."""

        assert split_rows("<a<<b") == ["", "a", "", "b"]

    @pytest.mark.parametrize("raw", [None, "", 5])
    def test_no_data(self, raw: Any) -> None:
        """No usable data yields no rows."""

        assert split_rows(raw) == []


class TestSplitParallel:
    """Tests for split_parallel."""

    def test_aligns_rows(self) -> None:
        """Parallel lists align by position."""

        assert split_parallel("a&#62b", "1>2") == [("a", "1"), ("b", "2")]

    def test_pads_short_lists(self) -> None:
        """A short or missing list pads with empty fields."""

        assert split_parallel("a>b", "1", None) == [
            ("a", "1", ""),
            ("b", "", ""),
        ]

    def test_empty(self) -> None:
        """No values, no rows."""

        assert split_parallel(None, "") == []


class TestSplitTable:
    """Tests for split_table."""

    def test_splits_rows_into_fields(self) -> None:
        """Each decoded row is split into its fields."""

        assert split_table("a>1&#60b&#622") == [["a", "1"], ["b", "2"]]

    def test_skips_empty_rows(self) -> None:
        """Empty rows are dropped."""

        assert split_table("<a>1<<b>2") == [["a", "1"], ["b", "2"]]

    @pytest.mark.parametrize("raw", [None, "", 5])
    def test_no_data(self, raw: Any) -> None:
        """No list reads as no rows."""

        assert split_table(raw) == []


class TestGetField:
    """Tests for get_field."""

    def test_present(self) -> None:
        """A present field is returned as-is."""

        assert get_field(["a", "b"], 1) == "b"

    def test_out_of_range(self) -> None:
        """An absent or negative index yields None."""

        assert get_field(["a"], 5) is None
        assert get_field(["a"], -1) is None
