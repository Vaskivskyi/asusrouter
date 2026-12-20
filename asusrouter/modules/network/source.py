"""Network data source for AsusRouter."""

# Networks (main + guest/IoT) come from SDN on modern firmware and from
# per-band nvram on legacy firmware; both yield networks grouped by type

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from asusrouter.modules.network import legacy, sdn
from asusrouter.modules.network.enums import ARNetworkField, ARNetworkType
from asusrouter.modules.network.handle import ARNetworkKey
from asusrouter.modules.nvram import ARNvramType
from asusrouter.modules.source import ARDataSource
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.support.helpers import support_available
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity


class ARNetworkSource(ARDataSource):
    """AsusRouter network data source (router-global)."""


# Universal instance - preferred
ARNetworkSourceUniversal: ARNetworkSource = ARNetworkSource()


def _sdn_supported(identity: ARDeviceIdentity | None) -> bool:
    """Whether the device supports SDN (the `mtlancfg` backend flag)."""

    return identity is not None and support_available(
        identity.support, ARSupportType.SDN
    )


async def fetch_state(
    callback: ARCallbackType,
    source: ARNetworkSource,
    *,
    identity: ARDeviceIdentity | None = None,
    fetch_data_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> dict[Any, Any]:
    """Fetch the networks from SDN or, on legacy firmware, per-band nvram."""

    if _sdn_supported(identity):
        return await sdn.async_fetch(fetch_data_callback)

    wifi = identity.wifi if identity is not None else {}
    return await legacy.async_fetch(fetch_data_callback, wifi)


def translate_state(
    data: Any,
    *,
    identity: ARDeviceIdentity | None = None,
    **kwargs: Any,
) -> dict[ARNetworkType, dict[ARNetworkKey, dict[ARNetworkField, Any]]]:
    """Translate the fetched data into networks grouped by type."""

    if not isinstance(data, dict):
        return {}

    if ARNvramType.SDN_RL in data:
        bands = list(identity.wifi) if identity is not None else []
        return sdn.translate(data, bands)

    wifi = identity.wifi if identity is not None else {}
    return legacy.translate(data, wifi)


ARCallReg.register_source(
    ARNetworkSource, fetch_state=fetch_state, translate_state=translate_state
)


__all__ = [
    "ARNetworkSource",
    "ARNetworkSourceUniversal",
    "fetch_state",
    "translate_state",
]
