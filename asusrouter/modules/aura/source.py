"""Aura data source for AsusRouter."""

from __future__ import annotations

# The data comes from the `ledg_*` nvram or, on older devices, from the
# `aurargb_*` nvram; both yield the same fields
from typing import TYPE_CHECKING, Any

from asusrouter.modules.aura import ledg, legacy
from asusrouter.modules.aura.enums import ARAuraBackend, ARAuraField
from asusrouter.modules.aura.schemes import aura_color_schemes, aura_schemes
from asusrouter.modules.aura.support import aura_backend
from asusrouter.modules.nvram import ARNvramType, async_fetch_values
from asusrouter.modules.source import ARDataSource
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity


class ARAuraSource(ARDataSource):
    """AsusRouter Aura light effect data source."""


# Universal instance - preferred
ARAuraSourceUniversal: ARAuraSource = ARAuraSource()


async def fetch_state(
    callback: ARCallbackType,
    source: ARAuraSource,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    identity: ARDeviceIdentity | None = None,
    **kwargs: Any,
) -> dict[Any, Any]:
    """Fetch the Aura configuration of the device's backend."""

    backend = aura_backend(identity)
    if backend is None:
        return {}
    request = (
        legacy.REQUEST if backend is ARAuraBackend.LEGACY else ledg.REQUEST
    )
    return await async_fetch_values(fetch_data_callback, request)


def translate_state(
    data: Any,
    *,
    identity: ARDeviceIdentity | None = None,
    **kwargs: Any,
) -> dict[ARAuraField, Any]:
    """Translate raw Aura nvram into a structured dict."""

    if not isinstance(data, dict) or not data:
        return {}

    result = (
        legacy.translate(data, identity)
        if ARNvramType.AURA_LEGACY in data
        or ARNvramType.AURA_LEGACY_VALUE in data
        else ledg.translate(data, identity)
    )
    return result | {
        ARAuraField.SCHEMES: aura_schemes(identity),
        ARAuraField.COLOR_SCHEMES: aura_color_schemes(identity),
    }


ARCallReg.register_source(
    ARAuraSource, fetch_state=fetch_state, translate_state=translate_state
)


__all__ = [
    "ARAuraSource",
    "ARAuraSourceUniversal",
    "fetch_state",
    "translate_state",
]
