"""AI module for AsusRouter."""

from __future__ import annotations

from asusrouter.modules.ai.action import (
    ARAIBoardInstallAction,
    ARAIBoardRebootAction,
    ARAIBoardRefreshAction,
    ARAIQuestionAction,
)
from asusrouter.modules.ai.enums import (
    ARAIBoardAppType,
    ARAICapability,
    ARAISuggestion,
)
from asusrouter.modules.ai.models import (
    ARAIAnswer,
    ARAIBoardApp,
    ARAIBoardState,
)
from asusrouter.modules.ai.source import (
    ARAIBoardSource,
    ARAIBoardSourceUniversal,
)
from asusrouter.modules.ai.support import (
    ai_assistant_supported,
    ai_board_supported,
)

__all__ = [
    "ARAIAnswer",
    "ARAIBoardApp",
    "ARAIBoardAppType",
    "ARAIBoardInstallAction",
    "ARAIBoardRebootAction",
    "ARAIBoardRefreshAction",
    "ARAIBoardSource",
    "ARAIBoardSourceUniversal",
    "ARAIBoardState",
    "ARAICapability",
    "ARAIQuestionAction",
    "ARAISuggestion",
    "ai_assistant_supported",
    "ai_board_supported",
]
