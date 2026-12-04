"""Error module."""

from __future__ import annotations

from typing import Any

import aiohttp

from asusrouter.modules.common.access import ARAccessError


class AsusRouterError(Exception):
    """Base class for errors in AsusRouter library."""


class AsusRouter404Error(AsusRouterError):
    """Page not found error."""


class AsusRouterAccessError(AsusRouterError):
    """Access error with the device access error code."""

    def __init__(
        self,
        *args: Any,
        error: ARAccessError = ARAccessError.UNKNOWN,
        timeout: int | None = None,
    ) -> None:
        """Initialise access error."""

        super().__init__(*args)
        self.error = error
        self.timeout = timeout  # seconds of a login lock, TRY_AGAIN only


class AsusRouterConnectionError(
    AsusRouterError, aiohttp.ClientConnectionError
):
    """Connection error."""


class AsusRouterFallbackError(AsusRouterError):
    """Fallback error."""


class AsusRouterFallbackForbiddenError(AsusRouterFallbackError):
    """Fallback forbidden error."""


class AsusRouterFallbackLoopError(AsusRouterFallbackError):
    """Fallback loop error."""


class AsusRouterLogoutError(AsusRouterError):
    """Logout error."""


class AsusRouterRequestFormatError(AsusRouterError):
    """Request format error."""


class AsusRouterSSLCertificateError(AsusRouterError):
    """SSL certificate error."""


class AsusRouterTimeoutError(AsusRouterError):
    """Timeout error."""
