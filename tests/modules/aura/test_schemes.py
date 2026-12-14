"""Tests for the Aura schemes of a device."""

from __future__ import annotations

import pytest

from asusrouter.modules.aura.enums import ARAuraCapability, ARAuraScheme
from asusrouter.modules.aura.schemes import aura_color_schemes, aura_schemes
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.support.flag import ARSupportType
from tests.helpers import make_identity

_LEDG = make_identity(support={ARSupportType.AURA: True})
_LEGACY_SUPPORT = {
    ARSupportType.AURA_CAPABILITIES: {ARAuraCapability.LEGACY: True}
}
_LEGACY = make_identity(support=_LEGACY_SUPPORT)
_LEGACY_EVENT = make_identity(model="GT-AC2900", support=_LEGACY_SUPPORT)
_NONE = make_identity(support={ARSupportType.AURA: False})

S = ARAuraScheme


@pytest.mark.parametrize(
    ("identity", "schemes", "colored"),
    [
        pytest.param(
            _LEDG,
            (S.GRADIENT, S.STATIC, S.BREATHING, S.EVOLUTION, S.RAINBOW),
            (S.GRADIENT, S.STATIC, S.BREATHING, S.MARQUEE),
            id="ledg",
        ),
        pytest.param(
            _LEGACY,
            (S.STATIC, S.FLASH, S.COLOR_CYCLE, S.COMET, S.STARRY_NIGHT),
            (S.STATIC, S.BREATHING, S.FLASH),
            id="legacy",
        ),
        pytest.param(
            _LEGACY_EVENT,
            (S.EVENT, S.STATIC, S.FLASH),
            (S.STATIC, S.BREATHING, S.FLASH),
            id="legacy_event",
        ),
    ],
)
def test_schemes(
    identity: ARDeviceIdentity,
    schemes: tuple[ARAuraScheme, ...],
    colored: tuple[ARAuraScheme, ...],
) -> None:
    """Each device gets the schemes of its format."""

    available = aura_schemes(identity)
    color_schemes = aura_color_schemes(identity)

    assert set(schemes) <= set(available)
    assert set(color_schemes) == set(colored)
    assert set(color_schemes) <= set(available)


@pytest.mark.parametrize(
    "identity",
    [
        pytest.param(_LEDG, id="ledg"),
        pytest.param(_LEGACY, id="legacy"),
    ],
)
def test_schemes_exclusive(identity: ARDeviceIdentity) -> None:
    """Neither format offers a read-only or another format's scheme."""

    available = set(aura_schemes(identity))

    assert not available & {S.CUSTOM, S.BLINKING, S.OFF, S.ON}
    if identity is _LEDG:
        assert not available & {S.FLASH, S.COMET, S.EVENT}
    else:
        assert not available & {S.GRADIENT, S.MARQUEE, S.EVENT}


@pytest.mark.parametrize(
    "identity",
    [pytest.param(_NONE, id="no_aura"), pytest.param(None, id="no_identity")],
)
def test_no_aura(identity: ARDeviceIdentity | None) -> None:
    """A device without Aura has no schemes."""

    assert aura_schemes(identity) == ()
    assert aura_color_schemes(identity) == ()
