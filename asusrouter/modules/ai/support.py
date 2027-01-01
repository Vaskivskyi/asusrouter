"""AI board support helpers for AsusRouter."""

from __future__ import annotations

from typing import TYPE_CHECKING

from asusrouter.modules.ai.enums import ARAICapability
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.support.helpers import support_available, support_value

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity


def ai_board_supported(identity: ARDeviceIdentity | None) -> bool:
    """Check whether the device has an AI board."""

    return identity is not None and support_available(
        identity.support, ARSupportType.AI
    )


def ai_assistant_supported(identity: ARDeviceIdentity | None) -> bool:
    """Check whether the AI board can answer questions."""

    if identity is None or not ai_board_supported(identity):
        return False
    capabilities = support_value(
        identity.support, ARSupportType.AI_CAPABILITIES
    )
    return ARAICapability.SLM in (capabilities or ())


__all__ = ["ai_assistant_supported", "ai_board_supported"]
