"""Tests for the aura support helpers."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.aura import ARAuraCapability
from asusrouter.modules.aura.support import (
    aura_supported,
    night_mode_supported,
    zone_count,
)
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.support.flag import ARSupportType
from tests.helpers import make_identity


def _identity(*, aura: bool = True, night: bool = False) -> ARDeviceIdentity:
    """Build a fake identity exposing an Aura support map."""

    capabilities = {ARAuraCapability.NIGHT_MODE: True} if night else {}
    return make_identity(
        support={
            ARSupportType.AURA: aura,
            ARSupportType.AURA_CAPABILITIES: capabilities,
        }
    )


class TestAuraSupported:
    """Tests for aura_supported."""

    def test_supported(self) -> None:
        """An Aura-capable identity reports supported."""

        assert aura_supported(_identity(aura=True)) is True

    def test_unsupported(self) -> None:
        """An identity without Aura reports unsupported."""

        assert aura_supported(_identity(aura=False)) is False

    def test_no_identity(self) -> None:
        """A missing identity reports unsupported."""

        assert aura_supported(None) is False


class TestNightModeSupported:
    """Tests for night_mode_supported."""

    def test_supported(self) -> None:
        """A night-mode-capable identity reports supported."""

        assert night_mode_supported(_identity(night=True)) is True

    def test_unsupported(self) -> None:
        """An identity without night mode reports unsupported."""

        assert night_mode_supported(_identity(night=False)) is False

    def test_no_identity(self) -> None:
        """A missing identity reports unsupported."""

        assert night_mode_supported(None) is False


@pytest.mark.parametrize(
    ("capabilities", "expected"),
    [
        pytest.param({ARAuraCapability.ZONE: 4}, 4, id="advertised"),
        pytest.param({ARAuraCapability.ZONE: 0}, None, id="zero"),
        pytest.param({ARAuraCapability.ZONE: True}, None, id="flag_only"),
        pytest.param({}, None, id="missing"),
    ],
)
def test_zone_count(
    capabilities: dict[Any, Any], expected: int | None
) -> None:
    """Only a positive advertised zone count is returned."""

    identity = make_identity(
        support={ARSupportType.AURA_CAPABILITIES: capabilities}
    )
    assert zone_count(identity) == expected


def test_zone_count_no_identity() -> None:
    """A missing identity has no zone count."""

    assert zone_count(None) is None
