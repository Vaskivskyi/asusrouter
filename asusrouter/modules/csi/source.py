"""CSI data source for AsusRouter."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.csi.models import ARCsiState
from asusrouter.modules.nvram import ARNvramType, async_fetch_values
from asusrouter.modules.source import ARDataSource
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_bool, raw_to_int
from asusrouter.tools.identifiers import IpAddress, MacAddress
from asusrouter.tools.types import ARCallbackType


class ARCsiSource(ARDataSource):
    """AsusRouter CSI data source."""


# Universal instance - preferred
ARCsiSourceUniversal: ARCsiSource = ARCsiSource()

CSI_REQUEST: tuple[ARNvramType, ...] = (
    ARNvramType.CSI_ENABLE,
    ARNvramType.CSI_HOST,
    ARNvramType.CSI_MAC,
    ARNvramType.CSI_PORT,
)


async def fetch_state(
    callback: ARCallbackType,
    source: ARCsiSource,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> dict[Any, Any]:
    """Fetch the CSI settings through the NVRAM module."""

    return await async_fetch_values(fetch_data_callback, CSI_REQUEST)


def translate_state(data: Any, **kwargs: Any) -> ARCsiState:
    """Translate raw CSI nvram into the state."""

    if not isinstance(data, dict):
        return ARCsiState()

    return ARCsiState(
        # Firmware without the monitor reports an empty value
        enabled=raw_to_bool(data.get(ARNvramType.CSI_ENABLE)),
        mac=MacAddress.from_value_safe(data.get(ARNvramType.CSI_MAC)),
        host=IpAddress.from_value_safe(data.get(ARNvramType.CSI_HOST)),
        port=raw_to_int(data.get(ARNvramType.CSI_PORT)) or None,
    )


ARCallReg.register_source(
    ARCsiSource,
    fetch_state=fetch_state,
    translate_state=translate_state,
)


__all__ = [
    "ARCsiSource",
    "ARCsiSourceUniversal",
    "CSI_REQUEST",
    "fetch_state",
    "translate_state",
]
