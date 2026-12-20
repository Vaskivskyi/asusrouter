"""Common WAN module for AsusRouter."""

from __future__ import annotations

from enum import IntEnum

from asusrouter.const import UNKNOWN_MEMBER
from asusrouter.tools.enum import FromIntMixin


class ARWanAutoDetectState(FromIntMixin, IntEnum):
    """WAN auto-detection state (`autodet_state`, FW `AUTODET_STATE_*`)."""

    UNKNOWN = UNKNOWN_MEMBER

    INITIALIZING = 0
    CHECKING = 1
    FINISHED_OK = 2
    FINISHED_FAIL = 3
    FINISHED_NO_LINK = 4
    FINISHED_NO_DHCP = 5
    FINISHED_WITH_PPPOE = 6


class ARWanAuxState(FromIntMixin, IntEnum):
    """Auxiliary WAN unit state (`wan{n}_auxstate_t`, FW `WAN_AUXSTATE_*`)."""

    UNKNOWN = UNKNOWN_MEMBER

    NONE = 0
    NO_PHY = 1
    NO_INTERNET_ACTIVITY = 2


class ARWanRealIpState(FromIntMixin, IntEnum):
    """External IP check state (`wan{n}_realip_state`)."""

    UNKNOWN = UNKNOWN_MEMBER

    INITIALIZING = 0
    FAILED = 1
    SUCCESS = 2


class ARWanState(FromIntMixin, IntEnum):
    """WAN unit state (`wan{n}_state_t`, FW `WAN_STATE_*`)."""

    UNKNOWN = UNKNOWN_MEMBER

    INITIALIZING = 0
    CONNECTING = 1
    CONNECTED = 2
    DISCONNECTED = 3
    STOPPED = 4
    DISABLED = 5
    STOPPING = 6


class ARWanStopReason(FromIntMixin, IntEnum):
    """Why a WAN unit stopped (`wan{n}_sbstate_t`, FW `WAN_STOPPED_*`)."""

    UNKNOWN = UNKNOWN_MEMBER

    NONE = 0
    PPP_NO_RESPONSE = 1
    PPP_AUTH_FAIL = 2
    DHCP_DECONFIG = 3
    INVALID_IP_ADDRESS = 4
    MANUAL = 5
    SYSTEM_ERROR = 6
    IP_GATEWAY_CONFLICT = 7
    METER_LIMIT = 8
    PIN_CODE_ERROR = 9
    PPP_LACK_ACTIVITY = 10
    DATA_LIMIT = 11
    USB_SCAN = 12


__all__ = [
    "ARWanAuxState",
    "ARWanRealIpState",
    "ARWanAutoDetectState",
    "ARWanState",
    "ARWanStopReason",
]
