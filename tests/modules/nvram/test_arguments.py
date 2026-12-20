"""Tests for the NVRAM write arguments."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.nvram import ARNvramType, nvram_arguments


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ({ARNvramType.LED: True}, {"led_val": 1}),
        ({ARNvramType.LED: False}, {"led_val": 0}),
        ({ARNvramType.WGS_UNIT: 2, "id": 2}, {"wgs_unit": 2, "id": 2}),
        ({}, {}),
    ],
    ids=["true", "false", "mixed-keys", "empty"],
)
def test_nvram_arguments(
    values: dict[Any, Any], expected: dict[str, Any]
) -> None:
    """Enum keys become raw keys and bools become 0/1."""

    result = nvram_arguments(values)

    assert result == expected
    assert all(type(key) is str for key in result)
