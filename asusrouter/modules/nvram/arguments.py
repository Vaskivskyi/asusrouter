"""NVRAM write arguments."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from asusrouter.modules.nvram.enums import ARNvramType


def nvram_arguments(values: Mapping[ARNvramType | str, Any]) -> dict[str, Any]:
    """Build wire write arguments: raw keys, bools as 0/1."""

    return {
        str(key): int(value) if isinstance(value, bool) else value
        for key, value in values.items()
    }


__all__ = ["nvram_arguments"]
