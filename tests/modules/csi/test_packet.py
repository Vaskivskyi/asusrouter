"""Tests for the CSI packets."""

from __future__ import annotations

import pytest

from asusrouter.modules.csi.packet import (
    ARCsiShape,
    compare_shapes,
    read_shape,
)

from .helpers import ANTENNAS, MAC, MAC_OTHER, TONES, packet, wave


def _read(
    data: bytes, strength_max: float = 3, strength_min: float = 0.2
) -> ARCsiShape | None:
    """Read a packet of the target."""

    return read_shape(
        data, MAC, strength_max=strength_max, strength_min=strength_min
    )


class TestReadShape:
    """Tests for read_shape."""

    def test_strength_does_not_matter(self) -> None:
        """A stronger signal of the same shape is equal."""

        strong = [[value * 2 for value in wave()]] * ANTENNAS
        first = _read(packet())
        second = _read(packet(strong))

        assert first is not None
        assert second is not None
        assert compare_shapes(first, second) == pytest.approx(0)

    @pytest.mark.parametrize(
        "data",
        [
            b"",
            packet()[:-1],
            packet(mac=MAC_OTHER),
            packet([[0] * TONES] * ANTENNAS),
            packet([[1000] * TONES] * ANTENNAS),
        ],
        ids=["empty", "short", "other_mac", "no_signal", "no_shape"],
    )
    def test_refused(self, data: bytes) -> None:
        """Foreign and useless packets give nothing."""

        assert _read(data) is None

    def test_unused_antenna(self) -> None:
        """An antenna without a signal is left out."""

        shape = _read(packet([wave()] * 3 + [[0] * TONES]))

        assert shape is not None
        assert [antenna is None for antenna in shape] == [
            False,
            False,
            False,
            True,
        ]

    def test_strength_limits(self) -> None:
        """The limits decide which signals are used."""

        weak = [value // 4 for value in wave()]
        data = packet([wave()] * 3 + [weak])

        used = _read(data)
        assert used is not None
        assert used[3] is not None
        left_out = _read(data, strength_min=0.5)
        assert left_out is not None
        assert left_out[3] is None

    def test_limits_far_off_tones(self) -> None:
        """A tone which is far off does not hide the shape."""

        def broken(shift: float) -> list[int]:
            return [30000, *wave(shift)[1:]]

        first = _read(packet([broken(0)] * ANTENNAS))
        second = _read(packet([broken(2)] * ANTENNAS))

        assert first is not None
        assert second is not None
        assert compare_shapes(first, second) > 0.1


def test_compare_shapes_without_common_antenna() -> None:
    """Shapes without a common antenna are different."""

    assert compare_shapes(((1.0,), None), (None, (1.0,))) == 1.0
