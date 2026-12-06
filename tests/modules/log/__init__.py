"""Tests for the log module."""

from __future__ import annotations

from asusrouter.modules.log.entry import ARLogEntry, ARLogProgram
from asusrouter.tools.security.text import SensitiveText


def log_entry(name: str | None, content: str) -> ARLogEntry:
    """Build an entry with the given program token and content."""

    program = ARLogProgram(name) if name is not None else None

    return ARLogEntry(
        "Jul 22 08:43:21",
        program=program,
        content=SensitiveText(content),
    )


__all__ = [
    "log_entry",
]
