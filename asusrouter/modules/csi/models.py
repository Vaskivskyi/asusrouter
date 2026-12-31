"""CSI data models for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass

from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import IpAddress, MacAddress


@dataclass(frozen=True)
class ARCsiTarget:
    """A wireless device whose signal can be monitored."""

    mac: MacAddress
    band: ARWiFiBand


@dataclass(frozen=True)
class ARCsiState:
    """CSI monitor settings of the device."""

    # None when the firmware has no CSI monitor
    enabled: bool | None = None
    # The device keeps the last target and receiver while disabled
    mac: MacAddress | None = None
    host: IpAddress | None = None
    port: int | None = None

    @property
    def supported(self) -> bool:
        """Whether the firmware has a CSI monitor."""

        return self.enabled is not None


@dataclass(frozen=True, kw_only=True)
class ARCsiMotionConfig:
    """Settings of the motion detection, times are in seconds."""

    # Level seen as motion, None to learn it from the quiet level
    threshold: float | None = None
    # Limits of the learned threshold and its ratio to the quiet level
    threshold_max: float = 0.012
    threshold_min: float = 0.004
    threshold_ratio: float = 4.0
    # Time without movement until motion ends
    hold: float = 30.0
    # Time between two results and the time each of them looks back
    interval: float = 1.0
    window: float = 3.0
    # Age of the packets a new one is compared with
    compare_max: float = 0.8
    compare_min: float = 0.5
    # Time to learn the quiet level from and the part of it which is quiet
    quiet_share: float = 0.2
    quiet_time: float = 600.0
    # Usable signal strength, relative to the usual one in a packet
    strength_max: float = 3.0
    strength_min: float = 1 / 6


@dataclass(frozen=True)
class ARCsiMotion:
    """Motion around the target."""

    motion: bool
    # Change of the signal, 0 when nothing moves
    level: float
    threshold: float


__all__ = [
    "ARCsiMotion",
    "ARCsiMotionConfig",
    "ARCsiState",
    "ARCsiTarget",
]
