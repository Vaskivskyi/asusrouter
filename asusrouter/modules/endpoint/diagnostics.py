"""Diagnostics endpoint helpers."""

from __future__ import annotations

import time
from typing import Any

from asusrouter.modules.endpoint import (
    NODE_MAC,
    AREndpoint,
    get_endpoint_request_type,
)
from asusrouter.tools.identifiers import MacAddress
from asusrouter.tools.writers import dict_to_request

# Newest of several points (a single point is unreliable for sparse
# nodes); 60/30 matches the device dashboard
DIAG_DURATION = 60
DIAG_POINT = 30

# Request fields
_KEY_CONTENT = "content"
_KEY_DB = "db"
_KEY_DURATION = "duration"
_KEY_FILTER = "filter"
_KEY_POINT = "point"
_KEY_TS = "ts"

# Reply rows
_KEY_CONTENTS = "contents"


def diag_window() -> dict[str, Any]:
    """Build the diagnostics time window request fields."""

    return {
        _KEY_TS: int(time.time()),
        _KEY_DURATION: DIAG_DURATION,
        _KEY_POINT: DIAG_POINT,
    }


def diag_request(
    endpoint: AREndpoint,
    *,
    db: str | None = None,
    content: str | None = None,
    node: MacAddress | None = None,
    window: bool = True,
) -> str:
    """Build a diagnostics request, narrowed to `node` when given."""

    request: dict[str, Any] = diag_window() if window else {}
    if db is not None:
        request[_KEY_DB] = db
    if content is not None:
        request[_KEY_CONTENT] = content
    if node is not None:
        # Active-client endpoint takes the MAC as a field, data as a filter
        if endpoint is AREndpoint.FETCH_DIAGNOSTICS_ACTIVE_CLIENT:
            request[NODE_MAC] = node
        else:
            request[_KEY_FILTER] = f"{NODE_MAC}>txt>{node.as_asus()}>0"
    return dict_to_request(
        request, request_type=get_endpoint_request_type(endpoint)
    )


def read_diag_contents(data: Any) -> list[Any] | None:
    """Read the diagnostics rows from a parsed reply, or None."""

    contents = data.get(_KEY_CONTENTS) if isinstance(data, dict) else None
    return contents if isinstance(contents, list) else None


__all__ = [
    "DIAG_DURATION",
    "DIAG_POINT",
    "diag_request",
    "diag_window",
    "read_diag_contents",
]
