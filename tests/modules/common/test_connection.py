"""Tests for the common connection enums."""

from __future__ import annotations

from asusrouter.modules.common.connection import (
    ARConnectionMethod,
    ARConnectionState,
    ARConnectionStatus,
)


class TestARConnectionMethod:
    """Tests for ARConnectionMethod."""

    def test_values(self) -> None:
        """Members map to their string values."""

        assert ARConnectionMethod.DHCP.value == "dhcp"
        assert ARConnectionMethod.STATIC.value == "static"
        assert ARConnectionMethod.PPPOE.value == "pppoe"
        assert ARConnectionMethod.PPTP.value == "pptp"
        assert ARConnectionMethod.L2TP.value == "l2tp"


class TestARConnectionState:
    """Tests for ARConnectionState."""

    def test_values(self) -> None:
        """Members map to their router codes."""

        assert ARConnectionState.DISCONNECTED == 0
        assert ARConnectionState.CONNECTED == 1

    def test_from_value(self) -> None:
        """Raw int-like values resolve to the matching member."""

        assert ARConnectionState.from_value("1") is (
            ARConnectionState.CONNECTED
        )
        assert ARConnectionState.from_value(0) is (
            ARConnectionState.DISCONNECTED
        )


class TestARConnectionStatus:
    """Tests for ARConnectionStatus."""

    def test_values(self) -> None:
        """Members map to their router codes."""

        assert ARConnectionStatus.ERROR == -1
        assert ARConnectionStatus.DISCONNECTED == 0
        assert ARConnectionStatus.CONNECTING == 1
        assert ARConnectionStatus.CONNECTED == 2
        assert ARConnectionStatus.INITIALIZING == 3

    def test_from_value(self) -> None:
        """Raw int-like values resolve to the matching member."""

        assert ARConnectionStatus.from_value("2") is (
            ARConnectionStatus.CONNECTED
        )
        assert ARConnectionStatus.from_value(0) is (
            ARConnectionStatus.DISCONNECTED
        )
