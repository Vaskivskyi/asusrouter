"""Host AP daemon (hostapd) log event translation for AsusRouter."""

from __future__ import annotations

from enum import StrEnum

from asusrouter.const import UNKNOWN_MEMBER_STR
from asusrouter.modules.log.translate.common import (
    CLIENT_CONVERT,
    MAC_PATTERN,
    RADIO_CONVERT,
    WL_PATTERN,
)
from asusrouter.modules.log.translate.pattern import (
    ARLogPattern,
    ARLogPatternSet,
)
from asusrouter.tools.enum import FromStrMixin


class AREventHostapd(FromStrMixin, StrEnum):
    """Host AP daemon event types."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    STA_ADD_FAILED = "sta_add_failed"


PATTERNS = ARLogPatternSet(
    AREventHostapd.UNKNOWN,
    (
        ARLogPattern(
            AREventHostapd.STA_ADD_FAILED,
            rf"{WL_PATTERN}: STA (?P<client_mac>{MAC_PATTERN}) "
            r"IEEE 802\.11: Could not add STA to kernel driver",
            convert={
                **CLIENT_CONVERT,
                **RADIO_CONVERT,
            },
            marker="Could not add STA to kernel driver",
        ),
    ),
)
