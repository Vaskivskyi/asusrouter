"""Ping targets action for AsusRouter."""

from __future__ import annotations

import logging
from typing import Any

from asusrouter.modules.action import ARAction, ARActionType
from asusrouter.modules.common.status import MODIFY_KEY
from asusrouter.modules.endpoint import AREndpoint, build_push_request
from asusrouter.modules.nvram import (
    ARNvramType,
    async_expire_state,
    async_get_value,
    nvram_arguments,
)
from asusrouter.modules.ping.targets.source import (
    ARPingTarget,
    ARPingTargetInput,
    ARPingTargetsSourceUniversal,
    encode_targets,
    parse_targets,
    valid_target_name,
)
from asusrouter.modules.service.action import ARServiceResult
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_bool
from asusrouter.tools.identifiers.ip import IpAddress
from asusrouter.tools.security.text import SensitiveText
from asusrouter.tools.types import ARCallbackType

_LOGGER = logging.getLogger(__name__)

# Default name for a target added by bare IP; names need not be unique
_DEFAULT_TARGET_NAME = "target"


def _normalize(target: ARPingTargetInput) -> ARPingTarget | None:
    """Coerce a target, IP, or IP string into a target; drop if invalid.

    The IP is always coerced to `IpAddress` - a target constructed with a
    string IP would otherwise break IP-keyed dedup and comparison.
    """

    name: str
    value: Any
    if isinstance(target, ARPingTarget):
        name, value = target.name, target.ip
        if not valid_target_name(name):
            name = _DEFAULT_TARGET_NAME
    else:
        name, value = _DEFAULT_TARGET_NAME, target

    ip = IpAddress.from_value_safe(value)
    if ip is None:
        return None
    return ARPingTarget(name=name, ip=ip)


class ARPingTargetsAction(ARAction):
    """Add, remove, or clean the DNS ping target list."""

    def __init__(
        self,
        *,
        op: ARActionType,
        targets: ARPingTargetInput | list[ARPingTargetInput] | None = None,
    ) -> None:
        """Initialize the action with an operation and optional target(s)."""

        super().__init__()

        # Accept a single target or a list; a bare str must not be iterated
        if targets is None:
            provided: list[ARPingTargetInput] = []
        elif isinstance(targets, (ARPingTarget, IpAddress, str)):
            provided = [targets]
        else:
            provided = list(targets)

        self.op = op
        self.targets: list[ARPingTarget] = [
            normalized
            for target in provided
            if (normalized := _normalize(target)) is not None
        ]

    def _key(self) -> tuple[Any, ...]:
        """Key by the operation and the targets."""

        return (
            self.op,
            tuple((SensitiveText(t.name), t.ip) for t in self.targets),
        )


def _add(
    current: list[ARPingTarget], new: list[ARPingTarget]
) -> list[ARPingTarget]:
    """Merge by IP: update the name on a match, append new IPs.

    The result is unique by IP, collapsing any pre-existing duplicates.
    """

    merged: dict[IpAddress, ARPingTarget] = {}
    for target in (*current, *new):
        merged[target.ip] = target
    return list(merged.values())


def _remove(
    current: list[ARPingTarget], drop: list[ARPingTarget]
) -> list[ARPingTarget]:
    """Drop targets by IP match, ignoring the name.

    The result is unique by IP, collapsing any pre-existing duplicates.
    """

    dropped = {target.ip for target in drop}
    merged: dict[IpAddress, ARPingTarget] = {}
    for target in current:
        if target.ip not in dropped:
            merged[target.ip] = target
    return list(merged.values())


async def _async_current(
    fetch_data_callback: ARCallbackType,
) -> list[ARPingTarget]:
    """Fetch the current target list, bypassing the cache."""

    raw = await async_get_value(
        fetch_data_callback, ARNvramType.DNS_PING_LIST, force=True
    )
    return parse_targets(raw) if isinstance(raw, str) else []


async def run_action(
    callback: ARCallbackType,
    action: ARPingTargetsAction,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    expire_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Apply an add/remove/clean operation to the ping target list."""

    if action.op is ARActionType.CLEAN:
        targets: list[ARPingTarget] = []
    elif action.op in (ARActionType.ADD, ARActionType.REMOVE):
        if not action.targets:
            _LOGGER.debug("No compatible target provided; nothing to apply")
            return ARServiceResult(success=False)
        if fetch_data_callback is None:
            return ARServiceResult(success=False)
        current = await _async_current(fetch_data_callback)
        targets = (
            _add(current, action.targets)
            if action.op is ARActionType.ADD
            else _remove(current, action.targets)
        )
        if targets == current:
            _LOGGER.debug("Target list unchanged; nothing to apply")
            return ARServiceResult(success=True)
    else:
        return ARServiceResult(success=False)

    request = build_push_request(
        payload=nvram_arguments(
            {ARNvramType.DNS_PING_LIST: encode_targets(targets)}
        ),
    )
    data = await callback(endpoint=AREndpoint.PUSH_DATA, request=request)
    if (
        not isinstance(data, dict)
        or raw_to_bool(data.get(MODIFY_KEY)) is not True
    ):
        return ARServiceResult(success=False)

    # Drop the now-stale cached targets and their nvram list
    await async_expire_state(
        expire_callback,
        ARPingTargetsSourceUniversal,
        items=ARNvramType.DNS_PING_LIST,
    )

    return ARServiceResult(success=True)


ARCallReg.register_action(ARPingTargetsAction, run_action=run_action)


__all__ = [
    "ARPingTargetsAction",
    "run_action",
]
