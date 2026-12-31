"""CSI motion detection for AsusRouter."""

from __future__ import annotations

from collections import deque
from statistics import median

from asusrouter.modules.csi.models import ARCsiMotion, ARCsiMotionConfig
from asusrouter.modules.csi.packet import (
    ARCsiShape,
    compare_shapes,
    read_shape,
)
from asusrouter.tools.identifiers import MacAddress


class ARCsiMotionDetector:
    """Detect motion around a target from its CSI packets."""

    def __init__(
        self, mac: MacAddress, config: ARCsiMotionConfig | None = None
    ) -> None:
        """Initialize the detector for the target."""

        # Can be replaced at any time, the learned level is kept
        self.config = config or ARCsiMotionConfig()
        self._mac = mac
        self._changes: deque[tuple[float, float]] = deque()
        self._levels: deque[tuple[float, float]] = deque()
        self._shapes: deque[tuple[float, ARCsiShape]] = deque()
        self._last_motion: float | None = None
        self._last_result: float | None = None
        self._window_start = 0.0

    def _get_threshold(self) -> float:
        """Get the set threshold or the one for the quiet level."""

        config = self.config
        if config.threshold is not None:
            return config.threshold
        levels = sorted(level for _, level in self._levels)
        quiet = levels[int((len(levels) - 1) * config.quiet_share)]
        return min(
            config.threshold_max,
            max(config.threshold_min, quiet * config.threshold_ratio),
        )

    def update(self, packet: bytes, time: float) -> ARCsiMotion | None:
        """Add a packet, return a result about once per second."""

        config = self.config
        shape = read_shape(
            packet,
            self._mac,
            strength_max=config.strength_max,
            strength_min=config.strength_min,
        )
        if shape is None:
            return None

        while self._shapes and time - self._shapes[0][0] > config.compare_max:
            self._shapes.popleft()
        # On 2.4 GHz packets of two kinds alternate, the best match is the
        # one of the same kind
        change = min(
            (
                compare_shapes(shape, other)
                for other_time, other in self._shapes
                if time - other_time >= config.compare_min
            ),
            default=None,
        )
        self._shapes.append((time, shape))
        if change is None:
            return None

        while self._changes and time - self._changes[0][0] > config.window:
            self._changes.popleft()
        if not self._changes:
            self._window_start = time
        self._changes.append((time, change))
        # The first packets can have nothing of their kind to compare with
        if time - self._window_start < config.window:
            return None

        if (
            self._last_result is not None
            and time - self._last_result < config.interval
        ):
            return None
        self._last_result = time

        level = max(0.0, median(value for _, value in self._changes))
        self._levels.append((time, level))
        while time - self._levels[0][0] > config.quiet_time:
            self._levels.popleft()
        threshold = self._get_threshold()
        if level > threshold:
            self._last_motion = time
        return ARCsiMotion(
            motion=self._last_motion is not None
            and time - self._last_motion < config.hold,
            level=level,
            threshold=threshold,
        )


__all__ = [
    "ARCsiMotionDetector",
]
