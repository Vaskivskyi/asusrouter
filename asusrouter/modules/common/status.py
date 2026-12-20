"""Common status module for AsusRouter."""

from __future__ import annotations

from enum import StrEnum
import json
from typing import Any

from asusrouter.const import UNKNOWN_MEMBER_STR
from asusrouter.tools.enum import FromStrMixin

# Key holding the status code in a device action response
STATUS_CODE_KEY = "statusCode"

# Numeric status code of an applied dedicated-CGI request
STATUS_CODE_OK = "200"

# Key holding the modify flag in an applyapp response (truthy on success)
MODIFY_KEY = "modify"


class ARStatusCode(FromStrMixin, StrEnum):
    """A status code returned by a device action, reusable across modules."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    FAIL = "fail"
    SUCCESS = "success"


def read_status_code(raw: Any) -> str | None:
    """Read the `statusCode` from a JSON reply body or dict."""

    data: Any = raw
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except ValueError:
            return None
    if not isinstance(data, dict):
        return None
    code = data.get(STATUS_CODE_KEY)
    return None if code is None else str(code)


__all__ = [
    "ARStatusCode",
    "MODIFY_KEY",
    "STATUS_CODE_KEY",
    "STATUS_CODE_OK",
    "read_status_code",
]
