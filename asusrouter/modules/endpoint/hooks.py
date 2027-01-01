"""AsusRouter appGet hooks."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Protocol

from asusrouter.const import UNKNOWN_MEMBER_STR
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.tools.enum import FromStrMixin
from asusrouter.tools.types import ARCallbackType


class ARHook(FromStrMixin, StrEnum):
    """appGet hook commands, sent as `hook=name(args)`."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    # Clients
    ALLCLIENTLIST = "get_allclientlist"
    CFG_CLIENTLIST = "get_cfg_clientlist"
    CLIENTLIST = "get_clientlist"
    CLIENTLIST_DATABASE = "get_clientlist_from_json_database"
    NEWOB_ONBOARDINGLIST = "get_newob_onboardinglist"
    ONBOARDINGSTATUS = "get_onboardingstatus"

    # SpeedTest
    OOKLA_SPEEDTEST_HISTORY = "ookla_speedtest_get_history"
    OOKLA_SPEEDTEST_QUOTA = "ookla_speedtest_get_quota"
    OOKLA_SPEEDTEST_RESULT = "ookla_speedtest_get_result"
    OOKLA_SPEEDTEST_SERVERS = "ookla_speedtest_get_servers"

    # System
    CPU_USAGE = "cpu_usage"
    HEADER_INFO = "get_header_info"
    LABEL_MAC = "get_label_mac"
    LAN_HWADDR = "get_lan_hwaddr"
    LANGUAGE_SUPPORT_LIST = "language_support_list"
    MEMORY_USAGE = "memory_usage"
    NVRAM_DUMP = "nvram_dump"
    NVRAM_GET = "nvram_get"
    UI_SUPPORT = "get_ui_support"
    UPTIME = "uptime"

    # Traffic
    NETDEV = "netdev"

    # VPN
    IPSEC_CONNECTIONS = "get_ipsec_conn"
    VPNC_NONDEF_WAN_PROFILES = "get_vpnc_nondef_wan_prof_list"
    VPNC_STATUS = "get_vpnc_status"
    WIREGUARD_SERVER_STATUS = "get_wgsc_status"

    # WAN
    WAN_UNIT = "get_wan_unit"

    # WiFi
    CHANNEL_LIST_2G = "channel_list_2g"
    CHANNEL_LIST_5G = "channel_list_5g"
    CHANNEL_LIST_5G2 = "channel_list_5g_2"
    CHANNEL_LIST_6G = "channel_list_6g"
    CHANNEL_LIST_6G2 = "channel_list_6g_2"
    CHANSPECS_2G = "chanspecs_2g"
    CHANSPECS_5G = "chanspecs_5g"
    CHANSPECS_5G2 = "chanspecs_5g_2"
    CHANSPECS_6G = "chanspecs_6g"
    CHANSPECS_6G2 = "chanspecs_6g_2"
    WL_CAP_2G = "wl_cap_2g"
    WL_CAP_5G = "wl_cap_5g"
    WL_CAP_5G2 = "wl_cap_5g_2"
    WL_CAP_6G = "wl_cap_6g"
    WL_CAP_6G2 = "wl_cap_6g_2"
    WL_CHANNEL_LIST_2G = "get_wl_channel_list_2g"
    WL_CHANNEL_LIST_5G = "get_wl_channel_list_5g"
    WL_CHANNEL_LIST_5G2 = "get_wl_channel_list_5g_2"
    WL_CHANNEL_LIST_6G = "get_wl_channel_list_6g"
    WL_CHANNEL_LIST_6G2 = "get_wl_channel_list_6g_2"
    WL_CONTROL_CHANNEL = "wl_control_channel"
    WL_NBAND_INFO = "wl_nband_info"


# A hook with its exact argument string
ARHookCall = tuple[ARHook, str]


class ARHookItem(Protocol):
    """An item that renders itself as a single appGet hook call."""

    def as_hook(self) -> ARHookCall:
        """Return the hook and its argument string."""


def hook_request(*items: ARHook | ARHookCall | ARHookItem) -> str:
    """Build an appGet `hook=` request string from one or more hooks."""

    parts: list[str] = []
    for item in items:
        if isinstance(item, ARHook):
            hook, args = item, ""
        elif isinstance(item, tuple):
            hook, args = item
        else:
            hook, args = item.as_hook()
        parts.append(f"{hook.value}({args})")
    return "hook=" + ";".join(parts)


def hook_value(data: Any, item: ARHook | ARHookItem) -> Any:
    """Read one hook item's value from a parsed response, or None.

    Plain hooks key the response by their name; argument-carrying items
    (e.g. `nvram_get`) key it by the argument.
    """

    if not isinstance(data, dict):
        return None
    if isinstance(item, ARHook):
        return data.get(item.value)
    _, key = item.as_hook()
    return data.get(key)


async def async_fetch_hook(
    callback: ARCallbackType, item: ARHook | ARHookItem
) -> Any:
    """Fetch one hook item and return its value, or None."""

    data = await callback(
        endpoint=AREndpoint.FETCH_DATA, request=hook_request(item)
    )
    return hook_value(data, item)
