"""VPN server data source for AsusRouter."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.endpoint.hooks import hook_request
from asusrouter.modules.source import ARDataSource
from asusrouter.modules.vpn.enums import ARVpnProtocol, ARVpnServerField
from asusrouter.modules.vpn.server import openvpn, wireguard
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity

# Protocol -> its backend module (each exposes `nvram_items`)
_BACKENDS = {
    ARVpnProtocol.WIREGUARD: wireguard,
    ARVpnProtocol.OPENVPN: openvpn,
}

# Every backend's config and status, built once
_REQUEST = hook_request(
    wireguard.HOOK,
    *(
        item
        for backend in _BACKENDS.values()
        for item in backend.nvram_items()
    ),
)


class ARVpnServerSource(ARDataSource):
    """AsusRouter VPN server data source (router-global, all protocols)."""


# Universal instance - preferred
ARVpnServerSourceUniversal: ARVpnServerSource = ARVpnServerSource()


async def fetch_state(
    callback: ARCallbackType,
    source: ARVpnServerSource,
    *,
    fetch_raw_callback: ARCallbackType | None = None,
    identity: ARDeviceIdentity | None = None,
    **kwargs: Any,
) -> Any:
    """Fetch the status hook and nvram config for every VPN server."""

    data = await callback(endpoint=AREndpoint.FETCH_DATA, request=_REQUEST)

    # OpenVPN connected clients live in a separate endpoint; only worth
    # fetching when the server is enabled
    if isinstance(data, dict) and openvpn.server_enabled(data, identity):
        data[openvpn.CLIENT_STATUS_KEY] = await callback(
            endpoint=AREndpoint.FETCH_VPN_OPENVPN_STATUS
        )

    if (
        fetch_raw_callback is not None
        and isinstance(data, dict)
        and wireguard.server_enabled(data)
    ):
        data[wireguard.STATS_KEY] = await fetch_raw_callback(
            endpoint=AREndpoint.FETCH_DATA,
            request=hook_request(wireguard.STATS_HOOK),
        )

    return data


def translate_state(
    data: Any,
    *,
    identity: ARDeviceIdentity | None = None,
    previous: Any = None,
    **kwargs: Any,
) -> dict[ARVpnProtocol, dict[int, dict[ARVpnServerField, Any]]]:
    """Translate raw data into VPN server profiles grouped by protocol."""

    if not isinstance(data, dict):
        return {}

    translated = {
        ARVpnProtocol.WIREGUARD: wireguard.translate(data, previous),
        ARVpnProtocol.OPENVPN: openvpn.translate(data, identity),
    }
    return {
        protocol: servers
        for protocol, servers in translated.items()
        if servers
    }


ARCallReg.register_source(
    ARVpnServerSource, fetch_state=fetch_state, translate_state=translate_state
)


__all__ = [
    "ARVpnServerSource",
    "ARVpnServerSourceUniversal",
    "fetch_state",
    "translate_state",
]
