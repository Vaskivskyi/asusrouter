"""Firmware release note reader."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import re

from asusrouter.const import UNKNOWN_MEMBER_STR
from asusrouter.tools.converters.raw import raw_to_str, strip_bom
from asusrouter.tools.enum import FromStrMixin

# Title lines that are not part of the actual change list
_NOTE_HEADER = re.compile(
    r"firmware version:?\s*[\d.]\S*|\W*release notes?\W*", re.IGNORECASE
)

# A marker without a space needs a letter after it, `-5` or `1.2` is a value
_ITEM = re.compile(
    r"[-*+\u2022]\s+|\d{1,2}[.)]\s+|(?:[-\u2022]|\d{1,2}[.)])(?=[^\W\d])"
)
_HEADING_END = (":", "\uff1a")
_HEADING_LENGTH = 60
# Longer lines without a colon are rather points or credits
_HEADING_WORDS = 5
_SENTENCE_END = (".", "\u3002")


class ARFirmwareNoteType(FromStrMixin, StrEnum):
    """What a line of a release note is."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    HEADING = "heading"
    ITEM = "item"
    TEXT = "text"


@dataclass(frozen=True, kw_only=True)
class ARFirmwareNoteLine:
    """A line of a release note without its list marker."""

    type: ARFirmwareNoteType
    text: str


def _is_title(line: str) -> bool:
    """Check whether the line can be a heading without a colon."""

    return (
        len(line) <= _HEADING_LENGTH
        and len(line.split()) <= _HEADING_WORDS
        and not any(char in line for char in ",;/\uff0c")
        and not line.endswith(_SENTENCE_END)
    )


def _find_headings(lines: list[str], items: set[int]) -> set[int]:
    """Find the headings, only the lines which are surely one."""

    headings = {
        index
        for index, line in enumerate(lines)
        if index not in items
        and (
            (len(line) <= _HEADING_LENGTH and line.endswith(_HEADING_END))
            or (_is_title(line) and index + 1 in items)
        )
    }
    if items or headings:
        return headings

    # Nothing is marked, titles are told from the sentences below them
    titles = {index for index, line in enumerate(lines) if _is_title(line)}
    if (
        titles
        and all(
            index in titles or line.endswith(_SENTENCE_END)
            for index, line in enumerate(lines)
            if index > min(titles)
        )
        and not any(
            index + 1 in titles or index + 1 == len(lines) for index in titles
        )
    ):
        return titles
    return set()


def parse_firmware_note(note: str | None) -> tuple[ARFirmwareNoteLine, ...]:
    """Find the headings and the points of a cleaned release note."""

    lines = [
        line for raw in (note or "").splitlines() if (line := raw.strip())
    ]
    items = {index for index, line in enumerate(lines) if _ITEM.match(line)}
    headings = _find_headings(lines, items)
    # The lines below a heading are its points when the note marks none
    first = len(lines) if items else min(headings, default=len(lines))

    result: list[ARFirmwareNoteLine] = []
    for index, line in enumerate(lines):
        if index in headings:
            line_type = ARFirmwareNoteType.HEADING
        elif index in items or index > first:
            line_type = ARFirmwareNoteType.ITEM
        else:
            line_type = ARFirmwareNoteType.TEXT
        result.append(
            ARFirmwareNoteLine(
                type=line_type,
                text=_ITEM.sub("", line, count=1) if index in items else line,
            )
        )
    return tuple(result)


def read_firmware_note(content: str) -> str | None:
    """Parse a firmware release note into cleaned change text.

    Strips the BOM and the header lines, keeping only the change lines.
    Returns None for an empty note.
    """

    raw_note = strip_bom(content)

    clean_lines = [
        line
        for raw_line in raw_note.splitlines()
        if (line := raw_to_str(raw_line)) and not _NOTE_HEADER.fullmatch(line)
    ]

    return "\n".join(clean_lines) or None
