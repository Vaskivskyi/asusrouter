"""CSI module for AsusRouter."""

from __future__ import annotations

from asusrouter.modules.csi.action import ARCsiStartAction, ARCsiStopAction
from asusrouter.modules.csi.models import (
    ARCsiMotion,
    ARCsiMotionConfig,
    ARCsiState,
    ARCsiTarget,
)
from asusrouter.modules.csi.motion import ARCsiMotionDetector
from asusrouter.modules.csi.receiver import (
    ARCsiReceiver,
    async_create_receiver,
)
from asusrouter.modules.csi.source import ARCsiSource, ARCsiSourceUniversal
from asusrouter.modules.csi.targets import get_targets

__all__ = [
    "ARCsiMotion",
    "ARCsiMotionConfig",
    "ARCsiMotionDetector",
    "ARCsiReceiver",
    "ARCsiSource",
    "ARCsiSourceUniversal",
    "ARCsiStartAction",
    "ARCsiState",
    "ARCsiStopAction",
    "ARCsiTarget",
    "async_create_receiver",
    "get_targets",
]
