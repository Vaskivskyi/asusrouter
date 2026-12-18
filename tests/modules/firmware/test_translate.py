"""Tests for the firmware translate module."""

from __future__ import annotations

import logging
from typing import Any

import pytest

from asusrouter.modules.firmware.enums import ARFirmwareType, ARFirmwareUI
import asusrouter.modules.firmware.translate as translate_module
from asusrouter.modules.firmware.translate import (
    _translate_revision,
    translate_build,
    translate_extendno,
    translate_major,
    translate_minor,
    translate_string,
    translate_type,
)


class TestTranslateRevision:
    """Test _translate_revision."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (None, None),
            ("", None),
            ("2", 2),
            ("120", 120),
            ("g8178ee0", "g8178ee0"),
            ("g0d793c1_386-g45e48", "g0d793c1_386-g45e48"),
        ],
    )
    def test_translate_revision(
        self, raw: str | None, expected: int | str | None
    ) -> None:
        """Test _translate_revision."""

        assert _translate_revision(raw) == expected


class TestTranslateMajor:
    """Test translate_major."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (None, None),
            ("", None),
            ("   ", None),
            ("invalid", None),
            ("1.2.3", None),
            ("3.0.0.4", (3, 0, 0, 4)),
            ("3.0.0.6", (3, 0, 0, 6)),
            ("9.0.0.4", (9, 0, 0, 4)),
            ("9.0.0.6", (9, 0, 0, 6)),
            ("3004", (3, 0, 0, 4)),
            ("3006", (3, 0, 0, 6)),
            ("9006", (9, 0, 0, 6)),
            ("  3.0.0.4  ", (3, 0, 0, 4)),
        ],
    )
    def test_translate_major(
        self,
        raw: str | None,
        expected: tuple[int, int, int, int] | None,
    ) -> None:
        """Test translate_major."""

        assert translate_major(raw) == expected


class TestTranslateBuild:
    """Test translate_build."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (None, (None, None, None)),
            ("", (None, None, None)),
            ("   ", (None, None, None)),
            ("not_a_build", (None, None, None)),
            # Bare build, no revision
            ("70", (70, None, None)),
            ("0", (0, None, None)),
            ("8_2", (8, 2, None)),
            ("7_120", (7, 120, None)),
            # Stock: string revision
            ("40456_g8178ee0", (40456, "g8178ee0", None)),
            (
                "34713_g0d793c1_386-g45e48",
                (34713, "g0d793c1_386-g45e48", None),
            ),
            # Dash before the hash
            ("34372-g1a2b", (34372, "g1a2b", None)),
            # Custom UI builds
            ("8_2_rog", (8, 2, ARFirmwareUI.ROG)),
            ("8_2_tuf", (8, 2, ARFirmwareUI.TUF)),
        ],
    )
    def test_translate_build(
        self,
        raw: str | None,
        expected: tuple[int | None, int | str | None, ARFirmwareUI | None],
    ) -> None:
        """Test translate_build."""

        assert translate_build(raw) == expected


class TestTranslateExtendno:
    """Test translate_extendno."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (None, (None, None)),
            ("", (None, None)),
            ("!", (None, None)),
            ("0", (0, None)),
            ("2", (2, None)),
            ("2_rog", (2, ARFirmwareUI.ROG)),
            ("2_tuf", (2, ARFirmwareUI.TUF)),
            ("beta1", ("beta1", None)),
            ("alpha2", ("alpha2", None)),
            ("2-gnuton1", ("2-gnuton1", None)),
            ("2-gnuton0_beta1", ("2-gnuton0_beta1", None)),
            ("2-gnuton1_rog", ("2-gnuton1", ARFirmwareUI.ROG)),
        ],
    )
    def test_translate_extendno(
        self,
        raw: str | None,
        expected: tuple[int | str | None, ARFirmwareUI | None],
    ) -> None:
        """A Merlin extendno is the revision with an optional UI suffix."""

        assert translate_extendno(raw) == expected


class TestTranslateMinor:
    """Test translate_minor."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (None, (None, None)),
            ("", (None, None)),
            (388, (388, None)),
            ("388", (388, None)),
            # Old firmware packs the build into a dotted buildno
            ("380.70", (380, 70)),
            ("384.20", (384, 20)),
        ],
    )
    def test_translate_minor(
        self, raw: Any, expected: tuple[int | None, int | None]
    ) -> None:
        """Test translate_minor splits the build from a dotted buildno."""

        assert translate_minor(raw) == expected


class TestTranslateType:
    """Test translate_type."""

    @pytest.mark.parametrize(
        ("major", "minor", "build", "revision", "ui", "expected"),
        [
            # Unknown: missing major, minor, or build
            (None, 388, 8, None, None, ARFirmwareType.UNKNOWN),
            ((3, 0, 0, 6), None, 8, None, None, ARFirmwareType.UNKNOWN),
            ((3, 0, 0, 6), 388, None, None, None, ARFirmwareType.UNKNOWN),
            # Beta major → STOCK regardless of other fields
            ((9, 0, 0, 6), 102, 8, None, None, ARFirmwareType.STOCK),
            ((9, 0, 0, 6), 102, 8, "gnuton1", None, ARFirmwareType.STOCK),
            ((9, 0, 0, 6), 102, 8, "alpha1", None, ARFirmwareType.STOCK),
            (
                (9, 0, 0, 6),
                102,
                8,
                None,
                ARFirmwareUI.ROG,
                ARFirmwareType.STOCK,
            ),
            # Gnuton (must be checked before Merlin)
            ((3, 0, 0, 6), 388, 8, "gnuton1", None, ARFirmwareType.GNUTON),
            (
                (3, 0, 0, 6),
                388,
                8,
                "1-gnuton0_beta2",
                None,
                ARFirmwareType.GNUTON,
            ),
            # Merlin: alpha or beta string in revision
            ((3, 0, 0, 6), 388, 8, "alpha1", None, ARFirmwareType.MERLIN),
            ((3, 0, 0, 6), 388, 8, "beta2", None, ARFirmwareType.MERLIN),
            ((3, 0, 0, 6), 388, 8, "2beta1", None, ARFirmwareType.MERLIN),
            # Merlin: ROG / TUF UI build
            (
                (3, 0, 0, 6),
                388,
                8,
                None,
                ARFirmwareUI.ROG,
                ARFirmwareType.MERLIN,
            ),
            (
                (3, 0, 0, 6),
                388,
                8,
                "g8178ee0",
                ARFirmwareUI.ROG,
                ARFirmwareType.MERLIN,
            ),
            ((3, 0, 0, 6), 388, 8, 2, ARFirmwareUI.TUF, ARFirmwareType.MERLIN),
            # Stock: string revision with no known markers
            ((3, 0, 0, 6), 388, 8, "g8178ee0", None, ARFirmwareType.STOCK),
            # Stock: no revision
            ((3, 0, 0, 4), 388, 24668, None, None, ARFirmwareType.STOCK),
            # Merlin: numeric revision (stock uses a hash)
            ((3, 0, 0, 4), 388, 8, 2, None, ARFirmwareType.MERLIN),
            ((3, 0, 0, 4), 380, 70, 0, None, ARFirmwareType.MERLIN),
        ],
    )
    def test_translate_type(
        self,
        major: tuple[int, int, int, int] | None,
        minor: int | None,
        build: int | None,
        revision: int | str | None,
        ui: ARFirmwareUI | None,
        expected: ARFirmwareType,
    ) -> None:
        """Test translate_type."""

        assert translate_type(major, minor, build, revision, ui) == expected


class TestTranslateString:
    """Test translate_string."""

    @pytest.fixture(autouse=True)
    def clear_warned_strings(self) -> None:
        """Clear warned strings set before each test."""

        translate_module._WARNED_FW_STRINGS.clear()

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            # None / empty / sentinels
            (None, (None, None, None, None, None)),
            ("", (None, None, None, None, None)),
            ("__", (None, None, None, None, None)),
            ("___", (None, None, None, None, None)),
            ("  __  ", (None, None, None, None, None)),
            # Standard Merlin
            (
                "3.0.0.4.388.8_2",
                ((3, 0, 0, 4), 388, 8, 2, None),
            ),
            # ROG
            (
                "3.0.0.4.388.7_0_rog",
                ((3, 0, 0, 4), 388, 7, 0, ARFirmwareUI.ROG),
            ),
            # Undotted major
            (
                "3004.388.7_120",
                ((3, 0, 0, 4), 388, 7, 120, None),
            ),
            # Beta major
            (
                "9006_102_4856-g8178ee0",
                ((9, 0, 0, 6), 102, 4856, "g8178ee0", None),
            ),
            # Long stock revision
            (
                "3.0.0.6.102.34713_g0d793c1_386-g45e48",
                ((3, 0, 0, 6), 102, 34713, "g0d793c1_386-g45e48", None),
            ),
            # Stock without a hash, build not split into a revision
            (
                "3.0.0.4.388_24668",
                ((3, 0, 0, 4), 388, 24668, None, None),
            ),
            # Merlin update info (`firmver_buildno_extendno`)
            ("3004_388.8_2", ((3, 0, 0, 4), 388, 8, 2, None)),
            ("3004_388.8_beta1", ((3, 0, 0, 4), 388, 8, "beta1", None)),
            ("3004_388.8_2_tuf", ((3, 0, 0, 4), 388, 8, 2, ARFirmwareUI.TUF)),
            (
                "3004_388.13_2-gnuton1",
                ((3, 0, 0, 4), 388, 13, "2-gnuton1", None),
            ),
            # No major (partial)
            (".386.7_120", (None, 386, 7, 120, None)),
            # Whitespace trimmed
            (
                "  9006_102_4856-g8178ee0  ",
                ((9, 0, 0, 6), 102, 4856, "g8178ee0", None),
            ),
        ],
    )
    def test_translate_string(
        self,
        raw: str | None,
        expected: tuple[
            tuple[int, int, int, int] | None,
            int | None,
            int | None,
            int | str | None,
            ARFirmwareUI | None,
        ],
    ) -> None:
        """Test translate_string."""

        assert translate_string(raw) == expected

    def test_translate_string_warns_once(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Test that an unparseable string warns only once."""

        invalid = "this_is_not_a_firmware_string"
        with caplog.at_level(logging.WARNING):
            translate_string(invalid)
            translate_string(invalid)

        assert caplog.text.count(invalid) == 1

    def test_translate_string_warns_per_unique(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Test that each unique invalid string warns once."""

        with caplog.at_level(logging.WARNING):
            translate_string("fw_unparseable_aaa")
            translate_string("fw_unparseable_bbb")

        assert "fw_unparseable_aaa" in caplog.text
        assert "fw_unparseable_bbb" in caplog.text

    def test_translate_string_partial_warns_once(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Test that a partial string (missing major) warns only once."""

        partial = ".388.8_2"
        with caplog.at_level(logging.WARNING):
            translate_string(partial)
            translate_string(partial)

        assert caplog.text.count(partial) == 1
