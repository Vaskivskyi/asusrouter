"""Clients models for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from asusrouter.modules.common.connection import ARConnectionType
from asusrouter.modules.common.device import ARDeviceType
from asusrouter.modules.common.internet import ARInternetMode
from asusrouter.modules.common.ip import ARIPMethod
from asusrouter.modules.common.parental_control import ARParentalControlType
from asusrouter.modules.network.enums import ARNetworkType
from asusrouter.modules.wifi import ARWiFiAuth, ARWiFiBand, ARWiFiFrequency
from asusrouter.tools.identifiers import IpAddress, MacAddress, Ssid


@dataclass
class ARClientLink:
    """One radio link of a client's wireless connection."""

    frequency: ARWiFiFrequency = ARWiFiFrequency.UNKNOWN
    band: ARWiFiBand | None = None
    mac: MacAddress | None = None
    rssi: int | None = None
    rx_speed: float | None = None
    tx_speed: float | None = None
    connected_since: datetime | None = None


@dataclass
class ARClientConnection:
    """The current connection of an online client."""

    type: ARConnectionType = ARConnectionType.UNKNOWN
    ip: IpAddress | None = None
    ip_method: ARIPMethod = ARIPMethod.UNKNOWN
    internet_access: bool | None = None
    node: MacAddress | None = None
    ssid: Ssid | None = None
    security: ARWiFiAuth | None = None
    guest: bool = False
    sdn: ARNetworkType | None = None
    mlo: bool = False
    connected_since: datetime | None = None
    # As the device counts it, can stand still while connected
    duration: timedelta | None = None
    links: list[ARClientLink] = field(default_factory=list)


@dataclass
class ARClient:
    """A network client (identity and preferences)."""

    mac: MacAddress
    online: bool = False
    # When it was first seen offline after being online, None when not seen
    offline_since: datetime | None = None
    # False when only kept from an earlier read
    reported: bool = True
    name: str | None = None
    vendor: str | None = None
    vendor_class: str | None = None
    device_type: ARDeviceType = ARDeviceType.UNKNOWN
    os_type: int | None = None
    bound_node: MacAddress | None = None
    # Effective mode: the device reports `allow` for every client while
    # the parental control master is off, whatever the client's rule
    internet_mode: ARInternetMode = ARInternetMode.UNKNOWN
    # Configured parental control rule type, None without a rule
    parental_control: ARParentalControlType | None = None
    connection: ARClientConnection | None = None


@dataclass
class ARClientGroupState:
    """Combined state of several clients seen as one device."""

    client: ARClient | None = None
    link: ARClientLink | None = None
    # Rule type every reported client shares, None without a rule,
    # UNKNOWN when they differ or none is reported
    parental_control: ARParentalControlType | None = (
        ARParentalControlType.UNKNOWN
    )

    @property
    def online(self) -> bool:
        """Whether any client of the group is online."""

        return self.client is not None


@dataclass(frozen=True)
class ARClientPort:
    """A physical port a client is plugged into, set by the user."""

    node: MacAddress
    # As in `ARPortProperty.NATIVE_NAME`
    name: str


@dataclass(frozen=True)
class ARClientLinkRate:
    """Link rate of the active connection of a client."""

    rate: float | None = None  # bits/s
    # The port of the rate, None when wireless
    port: ARClientPort | None = None


@dataclass
class ARClientsCount:
    """Connected clients counts per node."""

    nodes: dict[MacAddress, int] = field(default_factory=dict)

    @property
    def total(self) -> int | None:
        """Clients of every reported node, or None when none reported."""

        # Sum of the reported nodes, so the total costs no request of its own
        return sum(self.nodes.values()) if self.nodes else None


@dataclass
class ARClientsSummary:
    """Summary of the client list."""

    guest: int = 0
    latest: ARClient | None = None
