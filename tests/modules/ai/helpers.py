"""Helpers for the AI board tests."""

from __future__ import annotations

from asusrouter.modules.ai.enums import ARAICapability
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.support.flag import ARSupportType
from tests.helpers import make_identity


def ai_identity(*capabilities: ARAICapability) -> ARDeviceIdentity:
    """Build the identity of a device with an AI board."""

    return make_identity(
        support={
            ARSupportType.AI: True,
            ARSupportType.AI_CAPABILITIES: list(capabilities),
        }
    )
