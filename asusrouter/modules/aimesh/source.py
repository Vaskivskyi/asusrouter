"""AiMesh data source for AsusRouter."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from asusrouter.modules.aimesh.topology import (
    ARAiMeshTopology,
    translate_onboarding_status,
    translate_topology,
)
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.endpoint.hooks import ARHook
from asusrouter.modules.source import ARDataSource
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.support.helpers import support_available
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.readers import read_js_section
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity


class ARAiMeshSource(ARDataSource):
    """AiMesh topology data source."""


# Universal instance - preferred
ARAiMeshSourceUniversal: ARAiMeshSource = ARAiMeshSource()


async def fetch_state(
    callback: ARCallbackType,
    source: ARAiMeshSource,
    *,
    identity: ARDeviceIdentity | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Fetch the raw onboarding data."""

    if identity is None or not support_available(
        identity.support, ARSupportType.AIMESH
    ):
        return {}

    response: Any = await callback(endpoint=AREndpoint.FETCH_ONBOARDING)

    if not isinstance(response, dict):
        return {}

    return response


def translate_state(
    data: dict[str, Any],
    previous: Any = None,
    **kwargs: Any,
) -> ARAiMeshTopology:
    """Translate raw onboarding data into the AiMesh topology."""

    topology = (
        translate_topology(
            read_js_section(data, ARHook.CFG_CLIENTLIST),
            status=translate_onboarding_status(
                read_js_section(data, ARHook.ONBOARDINGSTATUS)
            ),
        )
        if isinstance(data, dict) and data
        else ARAiMeshTopology()
    )

    # The router always lists itself, so no nodes means a failed read
    if not topology.nodes and isinstance(previous, ARAiMeshTopology):
        return previous

    return topology


ARCallReg.register_source(
    ARAiMeshSource, fetch_state=fetch_state, translate_state=translate_state
)


__all__ = [
    "ARAiMeshSource",
    "ARAiMeshSourceUniversal",
    "fetch_state",
    "translate_state",
]
