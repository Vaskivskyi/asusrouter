"""WiFi module for AsusRouter."""

from __future__ import annotations

from asusrouter.modules.wifi.action import ARWiFiAction, run_action
from asusrouter.modules.wifi.enums import (
    AR_WIFI_MAX_UNITS,
    AR_WIFI_UNIT_FALLBACK,
    ARWiFiAuth,
    ARWiFiAuthMode,
    ARWiFiBand,
    ARWiFiBandwidth,
    ARWiFiCapability,
    ARWiFiField,
    ARWiFiFrequency,
    ARWiFiGeneration,
    ARWiFiMacFilterMode,
    ARWiFiMultiBand,
    ARWiFiSmartConnect,
)
from asusrouter.modules.wifi.source import (
    ARWiFiSource,
    ARWiFiSourceUniversal,
    fetch_state,
    translate_state,
)

__all__ = [
    "AR_WIFI_MAX_UNITS",
    "AR_WIFI_UNIT_FALLBACK",
    "ARWiFiAction",
    "ARWiFiAuth",
    "ARWiFiAuthMode",
    "ARWiFiBand",
    "ARWiFiBandwidth",
    "ARWiFiCapability",
    "ARWiFiField",
    "ARWiFiFrequency",
    "ARWiFiGeneration",
    "ARWiFiMacFilterMode",
    "ARWiFiMultiBand",
    "ARWiFiSmartConnect",
    "ARWiFiSource",
    "ARWiFiSourceUniversal",
    "fetch_state",
    "run_action",
    "translate_state",
]
