"""Endpoint error handling."""

from __future__ import annotations

import logging
from typing import Any

from asusrouter.const import HTTPStatus
from asusrouter.error import (
    AsusRouterAccessError,
    AsusRouterLogoutError,
    AsusRouterRequestFormatError,
)
from asusrouter.modules.common.access import ARAccessError
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.tools.converters.raw import raw_to_int
from asusrouter.tools.readers import read_json_content

_LOGGER = logging.getLogger(__name__)

# Fields of the error reply
_KEY_ERROR_STATUS = "error_status"
_KEY_REMAINING_LOCK_TIME = "remaining_lock_time"


def handle_access_error(
    endpoint: AREndpoint, status: Any, headers: Any, content: Any
) -> None:
    """Handle access errors."""

    # Read the page as json
    message = read_json_content(content)

    # Get error code
    error_status = raw_to_int(message.get(_KEY_ERROR_STATUS))
    # Formatting errors
    if error_status in (
        HTTPStatus.JSON_BAD_FORMAT,
        HTTPStatus.JSON_BAD_REQUEST,
    ):
        raise AsusRouterRequestFormatError("JSON format error")

    error = ARAccessError.from_value(error_status)

    # Success
    if error == ARAccessError.SUCCESS:
        return

    _LOGGER.debug("Access error message: %s", message)

    # Handle logout code (even though it's not an error)
    if error == ARAccessError.LOGOUT:
        raise AsusRouterLogoutError("Session is logged out")

    timeout = (
        raw_to_int(message.get(_KEY_REMAINING_LOCK_TIME)) or None
        if error is ARAccessError.TRY_AGAIN
        else None
    )
    raise AsusRouterAccessError("Access error", error=error, timeout=timeout)


__all__ = [
    "handle_access_error",
]
