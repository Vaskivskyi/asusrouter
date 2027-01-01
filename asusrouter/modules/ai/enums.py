"""AI enums for AsusRouter."""

from __future__ import annotations

from enum import StrEnum

from asusrouter.const import UNKNOWN_MEMBER_STR
from asusrouter.tools.enum import FromStrMixin


class ARAICapability(FromStrMixin, StrEnum):
    """AI capabilities."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    RESET_BETA = "reset_beta"
    SLM = "slm"
    UPGRADE_BETA = "upgrade_beta"


class ARAIBoardAppType(FromStrMixin, StrEnum):
    """Apps the device can install on the AI board, by container name."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    ADGUARD = "adguard-asus"
    ASSISTANT = "slm-asus"
    ASSISTANT_CN = "slm-cn-asus"
    DPANEL = "formal-dpanel-asus"
    FRIGATE = "formal-frigate-asus"
    HOME_ASSISTANT = "homeassistant-asus"
    PORTAINER = "formal-portainer-asus"


class ARAISuggestion(FromStrMixin, StrEnum):
    """What the assistant suggests to do or to open."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    AI_BOARD_IP = "get_aiboard_ip"
    CLIENT_COUNT = "get_client_num"
    FEEDBACK = "feedback"
    FIRMWARE_UPDATE = "firmware_update"
    FIRMWARE_VERSION = "get_firmware_version"
    GUEST_PORTAL_OFF = "disable_portal"
    GUEST_PORTAL_ON = "enable_portal"
    INTERNET_PAUSE = "pause_internet"
    INTERNET_RESUME = "resume_internet"
    LED_OFF = "system_led_off"
    LED_ON = "system_led_on"
    OPERATION_MODE = "op_mode"
    QOS_GAME_OFF = "qos_game_mode_off"
    QOS_GAME_ON = "qos_game_mode_on"
    QOS_MEDIA_OFF = "qos_media_mode_off"
    QOS_MEDIA_ON = "qos_media_mode_on"
    QOS_WORK_OFF = "qos_wfh_mode_off"
    QOS_WORK_ON = "qos_wfh_mode_on"
    REBOOT = "reboot"
    SYSTEM_STATUS = "get_system_status"
    SYSTEM_TIME = "get_system_time"
    SYSTEM_USAGE = "get_cpu_ram_info"
    VPN_SETTINGS = "vpn_setting"
    WAN_IP = "get_wan_ip"
    WAN_SETTINGS = "wan_setting"
    WAN_TYPE = "get_wan_type"
    WIFI_11B_OFF = "11b_disable"
    WIFI_11B_ON = "11b_enable"
    WIFI_SETTINGS = "wifi_setting"
    WIFI_SHARE = "share_wifi"
    WIFI_STATUS = "wifi_txop_status"


__all__ = ["ARAIBoardAppType", "ARAICapability", "ARAISuggestion"]
