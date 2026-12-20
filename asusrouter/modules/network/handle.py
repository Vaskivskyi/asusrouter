"""Network profile handle for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass

from asusrouter.modules.network.enums import ARNetworkBackend


@dataclass(frozen=True, slots=True, kw_only=True)
class ARNetworkKey:
    """Stable id of a network: its SDN index, or its first legacy band."""

    backend: ARNetworkBackend
    # SDN index, or the WiFi unit of a legacy network
    index: int | None = None
    # Guest slot of a legacy network
    slot: int | None = None


@dataclass(frozen=True)
class ARNetworkHandle:
    """Opaque round-trip target for enabling or disabling a network."""

    backend: ARNetworkBackend

    # SDN
    sdn_idx: int | None = None
    ap_prefix: str | None = None
    ap_idx: int | None = None

    # Legacy
    units: tuple[tuple[int, int | None], ...] = ()

    @property
    def key(self) -> ARNetworkKey:
        """Get the stable id of the network."""

        if self.backend is ARNetworkBackend.SDN:
            return ARNetworkKey(backend=self.backend, index=self.sdn_idx)
        unit, slot = self.units[0] if self.units else (None, None)
        return ARNetworkKey(backend=self.backend, index=unit, slot=slot)


__all__ = [
    "ARNetworkHandle",
    "ARNetworkKey",
]
