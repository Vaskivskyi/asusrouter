"""Tests for the WiFi enums."""

from __future__ import annotations

import pytest

from asusrouter.modules.wifi.enums import ARWiFiBand


class TestARWiFiBandFromNband:
    """Tests for ARWiFiBand.from_nband."""

    @pytest.mark.parametrize(
        ("code", "expected"),
        [
            ("1", ARWiFiBand.BAND_5G1),
            ("2", ARWiFiBand.BAND_2G1),
            ("4", ARWiFiBand.BAND_6G1),
            ("9", ARWiFiBand.UNKNOWN),
            ("", ARWiFiBand.UNKNOWN),
            (None, ARWiFiBand.UNKNOWN),
        ],
    )
    def test_from_nband(self, code: str | None, expected: ARWiFiBand) -> None:
        """A Broadcom nband radio code maps to its band."""

        assert ARWiFiBand.from_nband(code) is expected
