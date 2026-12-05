"""System status data source for AsusRouter."""

from __future__ import annotations

from typing import Any, NamedTuple

from asusrouter.config.connection import ARConnectionConfigKey as ARCCKey
from asusrouter.modules.common.metrics import ARMetricType
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.endpoint import AREndpoint, get_endpoint_request_type
from asusrouter.modules.endpoint.diagnostics import (
    diag_window,
    read_diag_contents,
)
from asusrouter.modules.endpoint.hooks import ARHook, hook_value
from asusrouter.modules.source import ARTargetedSource
from asusrouter.modules.system_status import legacy
from asusrouter.modules.system_status.enums import ARSystemType
from asusrouter.modules.system_status.legacy import CpuCounters
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_int
from asusrouter.tools.identifiers import MacAddress
from asusrouter.tools.types import ARCallbackType
from asusrouter.tools.writers import dict_to_request

_DIAG_DB = "sys_detect"
_DIAG_REQUEST_TYPE = get_endpoint_request_type(
    AREndpoint.FETCH_DIAGNOSTICS_DATA
)

# Highest per-core index reported; extra cores still feed the aggregate
_MAX_CORES = 8


class _LegacyPayload(NamedTuple):
    """Transient legacy cpu/ram transport from fetch_state to translate."""

    now: CpuCounters
    prev: CpuCounters | None
    ram: dict[ARMetricType, float]


# Core index -> per-core system type
_CORE_TYPES: dict[int, ARSystemType] = {
    index: ARSystemType[f"CORE_{index}"] for index in range(1, _MAX_CORES + 1)
}


# Modern metric name -> (system type, metric), in response/content order
_METRICS: tuple[tuple[str, ARSystemType, ARMetricType], ...] = (
    ("cpu_usage", ARSystemType.CPU, ARMetricType.USAGE),
    ("mem_usage", ARSystemType.RAM, ARMetricType.USAGE),
)
# Leading column of every row, so one reply can cover every node
_DIAG_NODE = "node_mac"
_DIAG_CONTENT = ";".join((_DIAG_NODE, *(name for name, *_ in _METRICS)))


class ARSystemStatusSource(ARTargetedSource):
    """AsusRouter system status data source.

    Optionally targets a device by MAC; without a target every node is
    reported. Instances are equal by target MAC. The pipeline caches one
    instance per target, so the cpu counters stashed here survive across
    refreshes and let the legacy usage be derived statelessly.
    """

    def __init__(self, target: Any = None) -> None:
        """Initialize the source with an optional target MAC."""

        super().__init__(target)

        # Previous legacy cpu counters for usage deltas
        self._prev_cpu: CpuCounters | None = None

    def stash_cpu(self, counters: CpuCounters) -> CpuCounters | None:
        """Store the current cpu counters, returning the previous ones."""

        prev = self._prev_cpu
        self._prev_cpu = counters
        return prev


# Universal instance - preferred (targets all nodes)
ARSystemStatusSourceUniversal: ARSystemStatusSource = ARSystemStatusSource()


def _force_legacy(connection_config: Any) -> bool:
    """Whether the connection config forces the legacy data path."""

    if connection_config is None:
        return False
    try:
        return bool(connection_config.get(ARCCKey.FORCE_LEGACY_SYSTEM_STATUS))
    except KeyError:
        return False


def _build_request(target: MacAddress | None) -> str:
    """Build the diagnostics request for the target, else every node."""

    request: dict[str, Any] = {
        **diag_window(),
        "db": _DIAG_DB,
        "content": _DIAG_CONTENT,
    }
    if target is not None:
        request["filter"] = f"{_DIAG_NODE}>txt>{target.as_asus()}>0"
    return dict_to_request(request, request_type=_DIAG_REQUEST_TYPE)


async def _get_modern(
    callback: ARCallbackType, target: MacAddress | None
) -> dict[str, Any]:
    """Fetch modern diagnostics rows, grouped by node MAC."""

    data = await callback(
        endpoint=AREndpoint.FETCH_DIAGNOSTICS_DATA,
        request=_build_request(target),
    )
    contents = read_diag_contents(data)
    if contents is None:
        return {}

    nodes: dict[str, Any] = {}
    for row in contents:
        if isinstance(row, list) and row and isinstance(row[0], str):
            nodes.setdefault(row[0], []).append(row[1:])
    return nodes


async def _get_legacy(
    callback: ARCallbackType,
    source: ARSystemStatusSource,
    mac: MacAddress,
) -> dict[str, Any]:
    """Fetch legacy appGet cpu/ram data for the connected router."""

    data = await callback(
        endpoint=AREndpoint.FETCH_DATA,
        request=legacy.LEGACY_REQUEST,
    )
    if not isinstance(data, dict):
        return {}

    now = legacy.parse_cpu(hook_value(data, ARHook.CPU_USAGE) or {})
    ram = legacy.parse_ram(hook_value(data, ARHook.MEMORY_USAGE) or {})
    if not now and not ram:
        return {}

    return {mac.as_asus(): _LegacyPayload(now, source.stash_cpu(now), ram)}


async def fetch_state(
    callback: ARCallbackType,
    source: ARSystemStatusSource,
    *,
    identity: ARDeviceIdentity,
    **kwargs: Any,
) -> dict[str, Any]:
    """Fetch raw cpu/ram data, preferring the modern endpoint.

    Legacy appGet data is calculated and less precise, so it is used only
    when the modern endpoint yields nothing or is forced off.
    """

    target = source.target
    if not _force_legacy(kwargs.get("connection_config")):
        modern = await _get_modern(callback, target)
        if modern:
            return modern

    # appGet cpu/ram is served only for the connected router, never nodes
    router = identity.mac
    if router is None or target not in (None, router):
        return {}
    return await _get_legacy(callback, source, router)


def _translate_modern(
    rows: list[Any],
) -> dict[ARSystemType, dict[ARMetricType, Any]]:
    """Translate modern diagnostics rows (newest row wins)."""

    row = rows[-1]
    status: dict[ARSystemType, dict[ARMetricType, Any]] = {}
    for index, (_, system_type, metric) in enumerate(_METRICS):
        if index >= len(row):
            break
        value = raw_to_int(row[index])
        if value is not None:
            status.setdefault(system_type, {})[metric] = value

    return status


def _translate_legacy(
    payload: _LegacyPayload,
) -> dict[ARSystemType, dict[ARMetricType, Any]]:
    """Translate legacy cpu/ram payload into the unified format."""

    status: dict[ARSystemType, dict[ARMetricType, Any]] = {}

    aggregate, cores = legacy.translate_cpu(payload.now, payload.prev)
    if aggregate is not None:
        status[ARSystemType.CPU] = {ARMetricType.USAGE: aggregate}
        for core, usage in cores.items():
            core_type = _CORE_TYPES.get(core)
            if core_type is not None:
                status[core_type] = {ARMetricType.USAGE: usage}

    if payload.ram:
        status[ARSystemType.RAM] = dict(payload.ram)

    return status


def translate_state(
    data: dict[str, Any],
    *,
    identity: ARDeviceIdentity,
    **kwargs: Any,
) -> dict[MacAddress, dict[ARSystemType, dict[ARMetricType, Any]]]:
    """Translate raw cpu/ram data to the unified per-MAC format."""

    if not isinstance(data, dict) or not data:
        return {}

    result: dict[MacAddress, dict[ARSystemType, dict[ARMetricType, Any]]] = {}
    for mac_raw, payload in data.items():
        mac = MacAddress.from_value_safe(mac_raw)
        if mac is None or not payload:
            continue

        status = (
            _translate_legacy(payload)
            if isinstance(payload, _LegacyPayload)
            else _translate_modern(payload)
        )
        if status:
            result[mac] = status

    return result


ARCallReg.register_source(
    ARSystemStatusSource,
    fetch_state=fetch_state,
    translate_state=translate_state,
)


__all__ = [
    "ARSystemStatusSource",
    "ARSystemStatusSourceUniversal",
    "fetch_state",
    "translate_state",
]
