"""Tests for the CSI motion detection."""

from __future__ import annotations

from collections.abc import Callable

from asusrouter.modules.csi.models import ARCsiMotion, ARCsiMotionConfig
from asusrouter.modules.csi.motion import ARCsiMotionDetector

from .helpers import ANTENNAS, MAC, MAC_OTHER, packet, wave

RATE = 20


def _quiet(_: float) -> bytes:
    """Build the same packet every time."""

    return packet()


def _moving(time: float) -> bytes:
    """Build a packet which changes with the time."""

    return packet([wave(time)] * ANTENNAS)


def _run(
    detector: ARCsiMotionDetector,
    build: Callable[[float], bytes],
    start: int,
    seconds: int,
) -> list[ARCsiMotion]:
    """Feed packets for some seconds, return the results."""

    times = [start + step / RATE for step in range(seconds * RATE)]
    results = [detector.update(build(time), time) for time in times]
    return [result for result in results if result is not None]


class TestARCsiMotionDetector:
    """Tests for ARCsiMotionDetector."""

    def test_quiet(self) -> None:
        """Nothing moves, one result per second."""

        results = _run(ARCsiMotionDetector(MAC), _quiet, 0, 10)

        # The first one needs a full window
        assert 6 <= len(results) <= 7
        assert not any(result.motion for result in results)

    def test_two_kinds_of_packets(self) -> None:
        """Alternating packets of two kinds are not motion."""

        def alternate(time: float) -> bytes:
            return packet([wave(round(time * RATE) % 2)] * ANTENNAS)

        results = _run(ARCsiMotionDetector(MAC), alternate, 0, 10)

        assert results
        assert not any(result.motion for result in results)

    def test_motion_and_hold(self) -> None:
        """Motion is kept for a while after the last movement."""

        detector = ARCsiMotionDetector(MAC)
        assert not _run(detector, _quiet, 0, 10)[-1].motion
        moving = _run(detector, _moving, 10, 5)[-1]
        assert moving.motion
        assert moving.level > moving.threshold

        after = _run(detector, _quiet, 15, 40)
        assert after[10].motion
        assert after[10].level < after[10].threshold
        assert not after[-1].motion

    def test_motion_from_the_start(self) -> None:
        """Motion is seen before the quiet level is known."""

        results = _run(ARCsiMotionDetector(MAC), _moving, 0, 30)

        assert all(result.motion for result in results)

    def test_set_threshold(self) -> None:
        """A set threshold is used at once, the learned one comes back."""

        detector = ARCsiMotionDetector(MAC, ARCsiMotionConfig(threshold=2))
        high = _run(detector, _moving, 0, 10)
        assert {result.threshold for result in high} == {2}
        assert not any(result.motion for result in high)

        detector.config = ARCsiMotionConfig()
        learned = _run(detector, _moving, 10, 5)
        assert learned[-1].threshold == detector.config.threshold_max
        assert learned[-1].motion

    def test_set_hold(self) -> None:
        """Motion ends after the set time."""

        detector = ARCsiMotionDetector(MAC, ARCsiMotionConfig(hold=2))
        assert _run(detector, _moving, 0, 5)[-1].motion

        assert not _run(detector, _quiet, 5, 10)[-1].motion

    def test_set_times(self) -> None:
        """The interval and the age of the packets are used."""

        slow = ARCsiMotionConfig(interval=5)
        assert len(_run(ARCsiMotionDetector(MAC, slow), _quiet, 0, 20)) == 4

        never = ARCsiMotionConfig(compare_min=2, compare_max=1)
        assert not _run(ARCsiMotionDetector(MAC, never), _quiet, 0, 5)

    def test_quiet_time(self) -> None:
        """Only the last levels are used for the threshold."""

        config = ARCsiMotionConfig(quiet_time=5)
        detector = ARCsiMotionDetector(MAC, config)
        moving = _run(detector, _moving, 0, 10)[-1]
        quiet = _run(detector, _quiet, 10, 20)[-1]

        assert moving.threshold == config.threshold_max
        assert quiet.threshold == config.threshold_min

    def test_ignores_other_devices(self) -> None:
        """Packets of other devices give no result."""

        results = _run(
            ARCsiMotionDetector(MAC), lambda _: packet(mac=MAC_OTHER), 0, 5
        )

        assert not results

    def test_start_with_another_kind(self) -> None:
        """A packet without another of its kind is not motion."""

        def start(time: float) -> bytes:
            return packet([wave(3 if time in (0, 100) else 0)] * ANTENNAS)

        detector = ARCsiMotionDetector(MAC)
        # Every start and every gap in the data begins a new window
        for begin in (0, 100):
            results = _run(detector, start, begin, 10)
            assert results
            assert not any(result.motion for result in results)

    def test_gap(self) -> None:
        """Packets before a gap are not compared."""

        detector = ARCsiMotionDetector(MAC)
        _run(detector, _quiet, 0, 5)

        assert detector.update(_moving(100), 100) is None
