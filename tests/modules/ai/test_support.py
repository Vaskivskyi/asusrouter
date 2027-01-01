"""Tests for the AI board support helpers."""

from __future__ import annotations

import pytest

from asusrouter.modules.ai.enums import ARAICapability
from asusrouter.modules.ai.support import (
    ai_assistant_supported,
    ai_board_supported,
)
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.support.flag import ARSupportType
from tests.helpers import make_identity

from .helpers import ai_identity

_NO_BOARD = make_identity(
    support={ARSupportType.AI_CAPABILITIES: [ARAICapability.SLM]}
)


@pytest.mark.parametrize(
    ("identity", "board", "assistant"),
    [
        pytest.param(ai_identity(ARAICapability.SLM), True, True, id="full"),
        pytest.param(ai_identity(), True, False, id="no_assistant"),
        pytest.param(
            make_identity(support={ARSupportType.AI: True}),
            True,
            False,
            id="no_capabilities",
        ),
        pytest.param(_NO_BOARD, False, False, id="no_board"),
        pytest.param(None, False, False, id="no_identity"),
    ],
)
def test_supported(
    identity: ARDeviceIdentity | None, board: bool, assistant: bool
) -> None:
    """The assistant needs the board and its own flag."""

    assert ai_board_supported(identity) is board
    assert ai_assistant_supported(identity) is assistant
