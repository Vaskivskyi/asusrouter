"""SpeedTest quota data source for AsusRouter."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from asusrouter.modules.endpoint.hooks import ARHook, async_fetch_hook
from asusrouter.modules.source import ARDataSource
from asusrouter.modules.speedtest.models import (
    ARSpeedTestQuota,
    quota_from_dict,
)
from asusrouter.modules.speedtest.support import speedtest_supported
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity


class ARSpeedTestQuotaSource(ARDataSource):
    """AsusRouter speedtest quota data source."""


# Universal instance - preferred
ARSpeedTestQuotaSourceUniversal: ARSpeedTestQuotaSource = (
    ARSpeedTestQuotaSource()
)


async def async_read_quota(callback: ARCallbackType) -> ARSpeedTestQuota:
    """Read the current quota from the device."""

    return quota_from_dict(
        await async_fetch_hook(callback, ARHook.OOKLA_SPEEDTEST_QUOTA)
    )


async def fetch_state(
    callback: ARCallbackType,
    source: ARSpeedTestQuotaSource,
    *,
    identity: ARDeviceIdentity | None = None,
    **kwargs: Any,
) -> Any:
    """Fetch the raw speedtest quota."""

    if not speedtest_supported(identity):
        return {}

    quota = await async_fetch_hook(callback, ARHook.OOKLA_SPEEDTEST_QUOTA)
    return quota if quota is not None else {}


def translate_state(data: Any, **kwargs: Any) -> ARSpeedTestQuota:
    """Translate the raw quota."""

    return quota_from_dict(data)


ARCallReg.register_source(
    ARSpeedTestQuotaSource,
    fetch_state=fetch_state,
    translate_state=translate_state,
)


__all__ = [
    "ARSpeedTestQuotaSource",
    "ARSpeedTestQuotaSourceUniversal",
    "async_read_quota",
    "fetch_state",
    "translate_state",
]
