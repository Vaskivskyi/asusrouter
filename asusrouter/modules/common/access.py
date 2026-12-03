"""Common access module for AsusRouter."""

from __future__ import annotations

from enum import IntEnum

from asusrouter.const import UNKNOWN_MEMBER, HTTPStatus
from asusrouter.tools.enum import FromIntMixin


class ARAccessError(FromIntMixin, IntEnum):
    """Access error enum."""

    UNKNOWN = UNKNOWN_MEMBER

    SUCCESS = HTTPStatus.OK

    NO_ERROR = 0
    NO_TOKEN = 1
    AUTHORIZATION = 2
    CREDENTIALS = 3
    NO_REFERER = 4
    WEB_NO_REFERER = 5
    REFERER_FAILED = 6
    TRY_AGAIN = 7
    LOGOUT = 8
    ANOTHER = 9
    CAPTCHA = 10
    RESET_REQUIRED = 11


__all__ = [
    "ARAccessError",
]
