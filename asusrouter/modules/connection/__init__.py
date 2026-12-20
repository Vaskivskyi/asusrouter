"""Connection module for AsusRouter."""

from __future__ import annotations

from enum import StrEnum

from asusrouter.const import UNKNOWN_MEMBER_STR
from asusrouter.tools.enum import FromStrMixin


class ARConnection(FromStrMixin, StrEnum):
    """Connection types."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    HTTP = "http"
    HTTPS = "https"
    SSH = "ssh"
