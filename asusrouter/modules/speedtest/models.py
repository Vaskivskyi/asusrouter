"""SpeedTest data models for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from typing import Any

from asusrouter.const import RequestType
from asusrouter.modules.common.metrics import ARMetricType
from asusrouter.modules.speedtest.enums import (
    ARSpeedTestError,
    ARSpeedTestEventType,
)
from asusrouter.tools.converters.raw import (
    raw_to_float,
    raw_to_int,
    raw_to_str,
)
from asusrouter.tools.units import (
    DataRateUnitConverter,
    UnitOfDataRate,
    read_as_base,
)
from asusrouter.tools.writers import dict_to_request

# Ookla marks a failed run (bad server, disconnect) with this log level
_ERROR_LEVEL = "error"

# === Raw device keys ===

# Fields of a `server` object
_KEY_COUNTRY = "country"
_KEY_HOST = "host"
_KEY_ID = "id"
_KEY_LOCATION = "location"
_KEY_NAME = "name"
_KEY_PORT = "port"

# Fields of a `result` object
_KEY_DOWNLOAD = "download"
_KEY_PACKET_LOSS = "packetLoss"
_KEY_PING = "ping"
_KEY_RESULT = "result"
_KEY_SERVER = "server"
_KEY_TIMESTAMP = "timestamp"
_KEY_UPLOAD = "upload"

# Fields nested in the `download` / `upload` and `ping` objects
_KEY_BANDWIDTH = "bandwidth"
_KEY_HIGH = "high"
_KEY_JITTER = "jitter"
_KEY_LATENCY = "latency"
_KEY_LOW = "low"

# Fields of one row of the event stream. The row type is read by the
# source module too, so it is the one key here that is not module-private
_KEY_ERROR = "error"
_KEY_LEVEL = "level"
_KEY_MESSAGE = "message"
KEY_EVENT_TYPE = "type"

# Fields of the quota object
_KEY_REMAINING = "remaining_cnt"
_KEY_RESET = "reset_remaining"

# Fields of the run and start-time requests (`id` shared with servers)
_KEY_EXE_TYPE = "type"
_KEY_IFACE = "iface"
_KEY_START_TIME = "ookla_start_time"

# Ping field -> metric; `low`/`high` bound the latency samples over the run
_PING_METRICS: tuple[tuple[str, ARMetricType], ...] = (
    (_KEY_LATENCY, ARMetricType.LATENCY),
    (_KEY_JITTER, ARMetricType.JITTER),
    (_KEY_LOW, ARMetricType.LATENCY_MIN),
    (_KEY_HIGH, ARMetricType.LATENCY_MAX),
)


@dataclass
class ARSpeedTestQuota:
    """Quota of speedtest runs."""

    remaining: int | None = None
    reset_in: int | None = None  # seconds, None without a planned reset

    @property
    def exceeded(self) -> bool:
        """Whether the device refuses a new run until the reset."""

        return self.remaining == 0 and self.reset_in is not None


@dataclass
class ARSpeedTestServer:
    """A speedtest server."""

    id: int | None = None
    name: str | None = None
    location: str | None = None
    host: str | None = None
    country: str | None = None
    port: int | None = None


@dataclass
class ARSpeedTestResult:
    """A speedtest result, with the error set if the run failed."""

    result_id: str | None = None
    timestamp: str | None = None
    server: ARSpeedTestServer | None = None
    metrics: dict[ARMetricType, float | int] = field(default_factory=dict)
    error: ARSpeedTestError | None = None


# The exe.cgi trigger accepts `type` (empty to run, `list` to fetch servers),
# an optional server `id`, and the `iface` to test over
EXE_TYPE_RUN = ""
EXE_TYPE_LIST = "list"


def normalize_server_id(value: int | str | None) -> str | None:
    """Coerce a server id to its wire string, or None for the auto server."""

    parsed = raw_to_int(value)
    return str(parsed) if parsed is not None and parsed > 0 else None


class ARSpeedTestTargetMixin:
    """Server and interface a speedtest runs against, keyed by both."""

    def __init__(
        self,
        *,
        server_id: int | str | None = None,
        iface: str | None = None,
    ) -> None:
        """Initialize with an optional server and interface."""

        super().__init__()

        self.server_id = normalize_server_id(server_id)
        self.iface = iface

    def _key(self) -> tuple[Any, ...]:
        """Key by the chosen server and interface."""

        return (self.server_id, self.iface)


def build_run_request(
    exe_type: str,
    server_id: int | str | None = None,
    iface: str | None = None,
) -> str:
    """Build the `ookla_speedtest_exe.cgi` request body."""

    # Pass id through so a `0` is not dropped; None becomes an empty field
    data: dict[str, Any] = {_KEY_EXE_TYPE: exe_type, _KEY_ID: server_id}
    if iface:
        data[_KEY_IFACE] = iface
    return dict_to_request(data, request_type=RequestType.GET)


def build_start_time_request(timestamp_ms: int) -> str:
    """Build the `set_ookla_speedtest_start_time.cgi` request body."""

    return dict_to_request(
        {_KEY_START_TIME: timestamp_ms}, request_type=RequestType.GET
    )


def build_history_request(entries: list[dict[str, Any]]) -> str:
    """Build the `ookla_speedtest_write_history.cgi` request body."""

    body = "".join(
        json.dumps(entry, separators=(",", ":")) + "\n" for entry in entries
    )
    return dict_to_request(
        {"speedTest_history": body}, request_type=RequestType.GET
    )


# Bandwidth arrives in bytes/s; store rate in bits/s as base units
_bandwidth_to_bits = read_as_base(
    DataRateUnitConverter,
    UnitOfDataRate.BYTE_PER_SECOND,
    fallback_value=None,
)


def _server_from_dict(data: Any) -> ARSpeedTestServer | None:
    """Build a server from a result `server` object."""

    if not isinstance(data, dict):
        return None
    return ARSpeedTestServer(
        id=raw_to_int(data.get(_KEY_ID)),
        name=raw_to_str(data.get(_KEY_NAME)),
        location=raw_to_str(data.get(_KEY_LOCATION)),
        host=raw_to_str(data.get(_KEY_HOST)),
        country=raw_to_str(data.get(_KEY_COUNTRY)),
        port=raw_to_int(data.get(_KEY_PORT)),
    )


def result_from_dict(data: dict[str, Any]) -> ARSpeedTestResult:
    """Build a result from a single Ookla `result` object."""

    metrics: dict[ARMetricType, float | int] = {}

    download = data.get(_KEY_DOWNLOAD)
    if isinstance(download, dict):
        value = _bandwidth_to_bits(download.get(_KEY_BANDWIDTH))
        if value is not None:
            metrics[ARMetricType.DOWNLOAD_SPEED] = value

    upload = data.get(_KEY_UPLOAD)
    if isinstance(upload, dict):
        value = _bandwidth_to_bits(upload.get(_KEY_BANDWIDTH))
        if value is not None:
            metrics[ARMetricType.UPLOAD_SPEED] = value

    ping = data.get(_KEY_PING)
    if isinstance(ping, dict):
        for key, metric in _PING_METRICS:
            value = raw_to_float(ping.get(key))
            if value is not None:
                metrics[metric] = value

    packet_loss = raw_to_float(data.get(_KEY_PACKET_LOSS))
    if packet_loss is not None:
        metrics[ARMetricType.PACKET_LOSS] = packet_loss

    return ARSpeedTestResult(
        result_id=raw_to_str(raw_result_id(data)),
        timestamp=raw_to_str(data.get(_KEY_TIMESTAMP)),
        server=_server_from_dict(data.get(_KEY_SERVER)),
        metrics=metrics,
    )


def quota_from_dict(data: Any) -> ARSpeedTestQuota:
    """Build a quota from the raw quota object."""

    if not isinstance(data, dict):
        return ARSpeedTestQuota()
    reset_in = raw_to_int(data.get(_KEY_RESET))
    return ARSpeedTestQuota(
        remaining=raw_to_int(data.get(_KEY_REMAINING)),
        reset_in=reset_in if reset_in is not None and reset_in >= 0 else None,
    )


def _row_is_error(row: Any) -> bool:
    """Whether a single stream row signals a terminal error."""

    if not isinstance(row, dict):
        return False
    if row.get(_KEY_LEVEL) == _ERROR_LEVEL or _KEY_ERROR in row:
        return True
    return ARSpeedTestEventType.from_value(row.get(KEY_EVENT_TYPE)) is (
        ARSpeedTestEventType.ERROR
    )


def stream_has_error(events: Any) -> bool:
    """Whether the stream reports a terminal error (bad server, disconnect)."""

    if not isinstance(events, list):
        return False
    return any(_row_is_error(row) for row in events)


def stream_error_message(events: Any) -> str | None:
    """Return the first error message in the stream, if any."""

    if not isinstance(events, list):
        return None
    for row in events:
        # _row_is_error is only true for dict rows
        if _row_is_error(row):
            message = row.get(_KEY_MESSAGE) or row.get(_KEY_ERROR)
            return raw_to_str(message) if message is not None else None
    return None


def raw_result_id(raw_result: Any) -> Any:
    """Return the raw `result.id` of a result row, or None."""

    result = (
        raw_result.get(_KEY_RESULT) if isinstance(raw_result, dict) else None
    )
    return result.get(_KEY_ID) if isinstance(result, dict) else None


def result_server_id(raw_result: Any) -> str | None:
    """Return the normalized server id of a raw result row, or None."""

    server = (
        raw_result.get(_KEY_SERVER) if isinstance(raw_result, dict) else None
    )
    if not isinstance(server, dict):
        return None
    return normalize_server_id(server.get(_KEY_ID))


def raw_result_from_events(events: Any) -> dict[str, Any] | None:
    """Return the raw final `result` row from an Ookla event stream."""

    if not isinstance(events, list):
        return None

    final: dict[str, Any] | None = None
    for row in events:
        if not isinstance(row, dict):
            continue
        if ARSpeedTestEventType.from_value(row.get(KEY_EVENT_TYPE)) is (
            ARSpeedTestEventType.RESULT
        ):
            final = row

    return final


def result_from_events(events: Any) -> ARSpeedTestResult | None:
    """Extract the final result or the error from an Ookla event stream."""

    final = raw_result_from_events(events)
    if final is not None:
        return result_from_dict(final)
    if stream_has_error(events):
        return ARSpeedTestResult(
            error=ARSpeedTestError.from_value(stream_error_message(events))
        )
    return None


def failed_run_events(message: str | None) -> list[dict[str, Any]]:
    """Build the event stream of a failed run."""

    return [{_KEY_ERROR: message}]


def history_from_list(data: Any) -> list[ARSpeedTestResult]:
    """Build a history list from stored Ookla result objects."""

    if not isinstance(data, list):
        return []
    return [
        result_from_dict(row) for row in data if isinstance(row, dict) and row
    ]


def servers_from_list(data: Any) -> list[ARSpeedTestServer]:
    """Build a server list from an Ookla server list response."""

    if not isinstance(data, list):
        return []
    return [
        server
        for row in data
        if (server := _server_from_dict(row)) is not None
        and server.name is not None
    ]


__all__ = [
    "EXE_TYPE_LIST",
    "EXE_TYPE_RUN",
    "KEY_EVENT_TYPE",
    "ARSpeedTestQuota",
    "ARSpeedTestResult",
    "ARSpeedTestServer",
    "ARSpeedTestTargetMixin",
    "build_history_request",
    "build_run_request",
    "build_start_time_request",
    "failed_run_events",
    "history_from_list",
    "normalize_server_id",
    "quota_from_dict",
    "raw_result_from_events",
    "raw_result_id",
    "result_server_id",
    "stream_error_message",
    "stream_has_error",
    "result_from_dict",
    "result_from_events",
    "servers_from_list",
]
