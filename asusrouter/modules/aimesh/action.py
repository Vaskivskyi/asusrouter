"""AiMesh action for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import TYPE_CHECKING, Any

from asusrouter.modules.action import ARAction
from asusrouter.modules.aimesh.enums import (
    ARAiMeshCapability,
    ARAiMeshCommand,
    ARAiMeshFeature,
    ARAiMeshRole,
)
from asusrouter.modules.aimesh.source import ARAiMeshSourceUniversal
from asusrouter.modules.aimesh.topology import ARAiMeshNode, ARAiMeshTopology
from asusrouter.modules.common.command import DEVICE_LIST_KEY, ARActionMode
from asusrouter.modules.endpoint import AREndpoint, build_push_request
from asusrouter.modules.nvram import async_expire_state
from asusrouter.modules.service.action import (
    ARServiceResult,
    read_service_result,
)
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.support.helpers import (
    support_available,
    support_capability,
)
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.identifiers import MacAddress
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity

_LOGGER = logging.getLogger(__name__)

# Action mode and the node feature each command needs
_COMMANDS: dict[ARAiMeshCommand, tuple[ARActionMode, ARAiMeshFeature]] = {
    ARAiMeshCommand.REBOOT: (
        ARActionMode.AIMESH_REBOOT,
        ARAiMeshFeature.MANUAL_REBOOT,
    ),
    ARAiMeshCommand.RECONNECT: (
        ARActionMode.AIMESH_REBUILD,
        ARAiMeshFeature.MANUAL_RECONN,
    ),
}


@dataclass(eq=False, repr=False, kw_only=True)
class ARAiMeshAction(ARAction):
    """Reboot or reconnect AiMesh nodes, never the router itself."""

    command: ARAiMeshCommand
    # None targets every node that supports the command
    nodes: tuple[MacAddress, ...] | None = None

    def _key(self) -> tuple[Any, ...]:
        """Key by the command and the nodes."""

        return (self.command, self.nodes)


def _is_mesh_router(identity: ARDeviceIdentity | None) -> bool:
    """Check whether the device is the router of an AiMesh."""

    if identity is None:
        return False
    return support_available(identity.support, ARSupportType.AIMESH) and bool(
        support_capability(
            identity.support,
            ARSupportType.AIMESH_CAPABILITIES,
            ARAiMeshCapability.ROUTER,
        )
    )


def _is_eligible(node: ARAiMeshNode, feature: ARAiMeshFeature) -> bool:
    """Check whether the command can run on the node."""

    return (
        node.role is ARAiMeshRole.NODE
        and node.online
        and feature in node.features
    )


async def _async_topology(
    fetch_data_callback: ARCallbackType,
) -> ARAiMeshTopology | None:
    """Read the current AiMesh topology."""

    result = await fetch_data_callback(ARAiMeshSourceUniversal)
    if not isinstance(result, dict):
        return None
    topology = result.get(ARAiMeshSourceUniversal)
    return topology if isinstance(topology, ARAiMeshTopology) else None


def _targets(
    topology: ARAiMeshTopology,
    nodes: tuple[MacAddress, ...] | None,
    feature: ARAiMeshFeature,
) -> list[MacAddress]:
    """Get the nodes to send, empty when any requested node is not valid."""

    eligible = [
        node.mac
        for node in topology.nodes.values()
        if _is_eligible(node, feature)
    ]
    if nodes is None:
        return eligible

    # One invalid node refuses all, so the router never gets in the list
    requested = list(dict.fromkeys(nodes))
    if not requested or any(mac not in eligible for mac in requested):
        return []
    return requested


async def run_action(
    callback: ARCallbackType,
    action: ARAiMeshAction,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    expire_callback: ARCallbackType | None = None,
    fetch_raw_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Run the command on the AiMesh nodes."""

    identity: ARDeviceIdentity | None = kwargs.get("identity")

    command = _COMMANDS.get(action.command)
    if command is None:
        return ARServiceResult(success=False)
    action_mode, feature = command

    if not _is_mesh_router(identity) or fetch_data_callback is None:
        _LOGGER.debug("%s needs the AiMesh router", action.command)
        return ARServiceResult(success=False)

    topology = await _async_topology(fetch_data_callback)
    targets = (
        [] if topology is None else _targets(topology, action.nodes, feature)
    )
    # An empty list would run the command on the router too
    if not targets:
        _LOGGER.debug("No node to %s", action.command)
        return ARServiceResult(success=False)

    request = build_push_request(
        action_mode,
        {DEVICE_LIST_KEY: ",".join(mac.as_asus() for mac in targets)},
    )
    # Post raw when possible, so a failed post reads as a failure
    poster = fetch_raw_callback or callback
    response = await poster(endpoint=AREndpoint.PUSH_DATA, request=request)
    # The device accepts a node command with an empty reply
    result = (
        ARServiceResult(success=True)
        if response == ""
        else read_service_result(response)
    )

    if result.success:
        await async_expire_state(expire_callback, ARAiMeshSourceUniversal)

    return result


ARCallReg.register_action(ARAiMeshAction, run_action=run_action)


__all__ = [
    "ARAiMeshAction",
    "run_action",
]
