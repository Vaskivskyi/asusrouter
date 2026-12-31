"""Tests for the CSI receiver."""

from __future__ import annotations

import asyncio
import socket
from unittest.mock import MagicMock

from asusrouter.modules.csi.models import ARCsiMotionConfig
from asusrouter.modules.csi.receiver import (
    ARCsiReceiver,
    async_create_receiver,
)

from .helpers import MAC, packet


class TestARCsiReceiver:
    """Tests for ARCsiReceiver."""

    async def test_reports_motion(self) -> None:
        """Only the results of the detector are reported."""

        on_motion = MagicMock()
        receiver = ARCsiReceiver(MAC, on_motion)
        result = MagicMock()
        receiver._detector = MagicMock()
        receiver._detector.update.side_effect = [None, result]

        receiver.datagram_received(packet(), ("192.0.2.1", 1))
        on_motion.assert_not_called()
        receiver.datagram_received(packet(), ("192.0.2.1", 1))
        on_motion.assert_called_once_with(result)

    async def test_configure(self) -> None:
        """The settings are changed without a new receiver."""

        first = ARCsiMotionConfig(threshold=0.1)
        second = ARCsiMotionConfig(threshold=0.2)
        receiver = ARCsiReceiver(MAC, MagicMock(), first)
        detector = receiver._detector
        assert detector.config is first

        receiver.configure(second)

        assert receiver._detector is detector
        assert detector.config is second

    async def test_close(self) -> None:
        """The transport is closed once."""

        receiver = ARCsiReceiver(MAC, MagicMock())
        transport = MagicMock()
        receiver.connection_made(transport)

        receiver.close()
        receiver.close()

        transport.close.assert_called_once_with()


async def test_async_create_receiver() -> None:
    """Packets sent to the port reach the detector."""

    receiver = await async_create_receiver(
        MAC, MagicMock(), port=0, host="127.0.0.1"
    )
    received = asyncio.Event()
    receiver._detector = MagicMock()
    receiver._detector.update.side_effect = lambda *_: received.set()
    assert receiver._transport is not None
    address = receiver._transport.get_extra_info("sockname")

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            sender.sendto(packet(), address)
        await asyncio.wait_for(received.wait(), 5)
    finally:
        receiver.close()

    assert receiver._detector.update.call_args.args[0] == packet()
