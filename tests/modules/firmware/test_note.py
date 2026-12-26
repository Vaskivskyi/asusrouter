"""Tests for the firmware release note reader."""

from __future__ import annotations

import pytest

from asusrouter.modules.firmware.note import (
    ARFirmwareNoteLine,
    ARFirmwareNoteType,
    parse_firmware_note,
    read_firmware_note,
)
from asusrouter.tools.converters.raw import _BOM

_HEADING = ARFirmwareNoteType.HEADING
_ITEM = ARFirmwareNoteType.ITEM
_TEXT = ARFirmwareNoteType.TEXT


class TestParseFirmwareNote:
    """Tests for parse_firmware_note."""

    @pytest.mark.parametrize(
        ("note", "expected"),
        [
            (None, []),
            ("", []),
            # A paragraph alone, links included
            (
                (
                    "This update is required. Please refer to the page.\n"
                    "https://example.com/faq/1/"
                ),
                [
                    (
                        _TEXT,
                        "This update is required. Please refer to the page.",
                    ),
                    (_TEXT, "https://example.com/faq/1/"),
                ],
            ),
            # Points without any mark are not guessed
            (
                "Fixed AiMesh issue\nFixed VPN issue",
                [(_TEXT, "Fixed AiMesh issue"), (_TEXT, "Fixed VPN issue")],
            ),
            # Titles told from the sentences below, after an introduction
            (
                (
                    "Please read first, it is important.\n"
                    "Added\nMode A.\nSecurity Fixes\nFixed B.\nFixed C."
                ),
                [
                    (_TEXT, "Please read first, it is important."),
                    (_HEADING, "Added"),
                    (_ITEM, "Mode A."),
                    (_HEADING, "Security Fixes"),
                    (_ITEM, "Fixed B."),
                    (_ITEM, "Fixed C."),
                ],
            ),
            # Two titles in a row, or a last one, are no titles
            (
                "Added\nImproved\nMode A.",
                [(_TEXT, "Added"), (_TEXT, "Improved"), (_TEXT, "Mode A.")],
            ),
            ("Mode A.\nAdded", [(_TEXT, "Mode A."), (_TEXT, "Added")]),
            # Headings with a colon and points without a mark
            (
                "Bug fixes:\nFixed A\nFixed B",
                [
                    (_HEADING, "Bug fixes:"),
                    (_ITEM, "Fixed A"),
                    (_ITEM, "Fixed B"),
                ],
            ),
            # Marked points, a line without a mark stays a text
            (
                (
                    "Security Fixes\n- Fixed A\nThanks to B, C.\n"
                    "New features\uff1a\n1. Mode D\n2.Mode E\n10) 6 GHz"
                ),
                [
                    (_HEADING, "Security Fixes"),
                    (_ITEM, "Fixed A"),
                    (_TEXT, "Thanks to B, C."),
                    (_HEADING, "New features\uff1a"),
                    (_ITEM, "Mode D"),
                    (_ITEM, "Mode E"),
                    (_ITEM, "6 GHz"),
                ],
            ),
            # A value is no point
            (
                "1.2 GHz\n-5 dBm",
                [(_TEXT, "1.2 GHz"), (_TEXT, "-5 dBm")],
            ),
        ],
    )
    def test_lines(
        self,
        note: str | None,
        expected: list[tuple[ARFirmwareNoteType, str]],
    ) -> None:
        """Only sure headings and points are told from the text."""

        assert parse_firmware_note(note) == tuple(
            ARFirmwareNoteLine(type=line_type, text=text)
            for line_type, text in expected
        )


class TestReadFirmwareNote:
    """Tests for read_firmware_note."""

    def test_strips_headers_and_bom(self) -> None:
        """The BOM and header lines are stripped, change lines kept."""

        content = (
            f"{_BOM}Firmware version 3.0.0.4\nRelease Note\n- Fix A\n- Fix B\n"
        )
        assert read_firmware_note(content) == "- Fix A\n- Fix B"

    @pytest.mark.parametrize(
        "header",
        [
            "Firmware version 3.0.0.6_102_40931-g1a2b3c4_1-g5d6e7",
            "Firmware version: 3.0.0.4.386",
            "- release note -",
            "Release Note:",
        ],
    )
    def test_strips_header(self, header: str) -> None:
        """Every form of a title line is stripped."""

        assert read_firmware_note(f"{header}\r\n\r\nFix\r\n") == "Fix"

    def test_keeps_mentions(self) -> None:
        """A sentence about the firmware version is part of the note."""

        note = "If your router firmware version is lower than 3.0, read this."
        assert read_firmware_note(note) == note

    @pytest.mark.parametrize(
        "content",
        [
            "",
            "\n\n",
            "   \n  \n",
            "Firmware version 1\nRelease Note\n",
        ],
    )
    def test_empty_returns_none(self, content: str) -> None:
        """Empty or header-only notes return None."""

        assert read_firmware_note(content) is None
