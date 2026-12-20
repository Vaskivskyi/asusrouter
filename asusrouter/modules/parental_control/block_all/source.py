"""Block-all-devices data source for AsusRouter."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from asusrouter.modules.nvram import ARNvramType, async_fetch_values
from asusrouter.modules.parental_control.enums import ARParentalControlField
from asusrouter.modules.parental_control.support import block_all_supported
from asusrouter.modules.source import ARDataSource
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_bool
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity

# `MULTIFILTER_BLOCK_ALL` cuts internet for every device at once
KEY_BLOCK_ALL = ARNvramType.PARENTAL_CONTROL_BLOCK_ALL


class ARBlockAllSource(ARDataSource):
    """AsusRouter block-all-devices data source."""


# Universal instance - preferred
ARBlockAllSourceUniversal: ARBlockAllSource = ARBlockAllSource()


async def fetch_state(
    callback: ARCallbackType,
    source: ARBlockAllSource,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    identity: ARDeviceIdentity | None = None,
    **kwargs: Any,
) -> dict[Any, Any]:
    """Fetch the block-all switch through the NVRAM module."""

    if not block_all_supported(identity):
        return {}
    return await async_fetch_values(fetch_data_callback, KEY_BLOCK_ALL)


def translate_state(
    data: Any, **kwargs: Any
) -> dict[ARParentalControlField, bool]:
    """Translate the raw block-all nvram into a structured dict."""

    if not isinstance(data, dict) or not data:
        return {}
    return {
        ARParentalControlField.BLOCK_ALL: raw_to_bool(data.get(KEY_BLOCK_ALL))
        or False
    }


ARCallReg.register_source(
    ARBlockAllSource,
    fetch_state=fetch_state,
    translate_state=translate_state,
)


__all__ = [
    "ARBlockAllSource",
    "ARBlockAllSourceUniversal",
    "fetch_state",
    "translate_state",
]
