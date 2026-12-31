"""CSI receiver for AsusRouter."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from asusrouter.modules.csi.models import ARCsiMotion, ARCsiMotionConfig
from asusrouter.modules.csi.motion import ARCsiMotionDetector
from asusrouter.tools.identifiers import MacAddress


class ARCsiReceiver(asyncio.DatagramProtocol):
    """Receive the CSI packets of a target and report the motion."""

    def __init__(
        self,
        mac: MacAddress,
        on_motion: Callable[[ARCsiMotion], None],
        config: ARCsiMotionConfig | None = None,
    ) -> None:
        """Initialize the receiver for the target."""

        self._detector = ARCsiMotionDetector(mac, config)
        self._loop = asyncio.get_running_loop()
        self._on_motion = on_motion
        self._transport: asyncio.BaseTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        """Keep the transport to close it later."""

        self._transport = transport

    def datagram_received(
        self, data: bytes, addr: tuple[str | bytes, int]
    ) -> None:
        """Pass a packet to the detector."""

        result = self._detector.update(data, self._loop.time())
        if result is not None:
            self._on_motion(result)

    def configure(self, config: ARCsiMotionConfig) -> None:
        """Change the settings of the detection while receiving."""

        self._detector.config = config

    def close(self) -> None:
        """Stop receiving."""

        if self._transport is not None:
            self._transport.close()
            self._transport = None


async def async_create_receiver(
    mac: MacAddress,
    on_motion: Callable[[ARCsiMotion], None],
    *,
    port: int,
    host: str = "0.0.0.0",  # noqa: S104
    config: ARCsiMotionConfig | None = None,
) -> ARCsiReceiver:
    """Open the UDP port and receive the packets of the target."""

    loop = asyncio.get_running_loop()
    _, receiver = await loop.create_datagram_endpoint(
        lambda: ARCsiReceiver(mac, on_motion, config),
        local_addr=(host, port),
    )
    return receiver


__all__ = [
    "ARCsiReceiver",
    "async_create_receiver",
]
