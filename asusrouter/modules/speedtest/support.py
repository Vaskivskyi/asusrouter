"""SpeedTest device-support helpers for AsusRouter."""

from __future__ import annotations

from typing import TYPE_CHECKING

from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.support.helpers import support_available

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity


def speedtest_supported(identity: ARDeviceIdentity | None) -> bool:
    """Check whether the device exposes speedtest."""

    return identity is not None and support_available(
        identity.support, ARSupportType.SPEEDTEST
    )


__all__ = [
    "speedtest_supported",
]
