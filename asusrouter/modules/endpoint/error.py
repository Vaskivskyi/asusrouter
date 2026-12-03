"""Endpoint error handling."""

from __future__ import annotations

import logging
from typing import Any

from asusrouter.const import UNKNOWN_MEMBER, HTTPStatus
from asusrouter.error import (
    AsusRouterAccessError,
    AsusRouterLogoutError,
    AsusRouterRequestFormatError,
)
from asusrouter.modules.common.access import ARAccessError
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.tools.readers import read_json_content

_LOGGER = logging.getLogger(__name__)


def handle_access_error(
    endpoint: AREndpoint, status: Any, headers: Any, content: Any
) -> None:
    """Handle access errors."""

    # Read the page as json
    message = read_json_content(content)

    # Get error code
    error_status = int(message.get("error_status") or UNKNOWN_MEMBER)
    # Formatting errors
    if error_status in (
        HTTPStatus.JSON_BAD_FORMAT,
        HTTPStatus.JSON_BAD_REQUEST,
    ):
        raise AsusRouterRequestFormatError("JSON format error")

    try:
        error = ARAccessError(error_status)
    except ValueError:
        error = ARAccessError.UNKNOWN

    # Success
    if error == ARAccessError.SUCCESS:
        return

    _LOGGER.debug("Access error message: %s", message)

    # Additional values
    attributes: dict[str, Any] = {}

    # Handle logout code (even though it's not an error)
    if error == ARAccessError.LOGOUT:
        raise AsusRouterLogoutError("Session is logged out")

    # Try again later error
    if error == ARAccessError.TRY_AGAIN:
        timeout = message.get("remaining_lock_time")
        if timeout:
            attributes["timeout"] = int(timeout)

    # Return
    raise AsusRouterAccessError(
        "Access error", error=error, attributes=attributes
    )


__all__ = [
    "ARAccessError",
    "handle_access_error",
]
