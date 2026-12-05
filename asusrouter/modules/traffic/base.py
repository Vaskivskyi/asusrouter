"""Traffic Base module for AsusRouter."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.source import ARTargetedSource
from asusrouter.modules.traffic.enums import ARTrafficType
from asusrouter.modules.wifi import ARWiFiBand

# A traffic link: a fixed type or a specific wifi band (wireless)
ARTrafficLink = ARTrafficType | ARWiFiBand


def _coerce_link(value: Any) -> ARTrafficLink | None:
    """Coerce a value to a traffic link (band preferred), or None."""

    if value is None:
        return None
    if isinstance(value, (ARTrafficType, ARWiFiBand)):
        return value
    band = ARWiFiBand.from_value(value)
    if band is not ARWiFiBand.UNKNOWN:
        return band
    traffic_type = ARTrafficType.from_value(value)
    return traffic_type if traffic_type is not ARTrafficType.UNKNOWN else None


class ARTrafficSource(ARTargetedSource):
    """Traffic data source for one device (`target`) and `link`.

    `target` None means the connected router; `link` None means all of
    the device's available links.
    """

    def __init__(self, *, link: Any = None, target: Any = None) -> None:
        """Initialize the traffic source."""

        self._link: ARTrafficLink | None = None
        super().__init__(target)
        self.link = link

    @property
    def link(self) -> ARTrafficLink | None:
        """Get the traffic link (type or band), or None for all."""

        return self._link

    @link.setter
    def link(self, value: Any) -> None:
        """Set the traffic link."""

        self._link = _coerce_link(value)

    def _key(self) -> tuple[Any, ...]:
        """Key by the target device and link."""

        return (self._target, self._link)
