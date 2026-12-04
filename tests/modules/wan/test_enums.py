"""Tests for the WAN enums."""

from __future__ import annotations

from asusrouter.modules.wan.enums import ARDualWanMode


class TestARDualWanMode:
    """Explicit code mappings for ARDualWanMode."""

    def test_values(self) -> None:
        """Members map to their router codes."""

        assert ARDualWanMode.FAILOVER.value == "fo"
        assert ARDualWanMode.FALLBACK.value == "fb"
        assert ARDualWanMode.LOAD_BALANCE.value == "lb"
