"""Tests for the device identity recovery."""

from __future__ import annotations

import pytest

from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.device.recovery import (
    _wifi_generation_from_model,
    recover_support,
)
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.wifi import (
    ARWiFiBand,
    ARWiFiCapability,
    ARWiFiGeneration,
    ARWiFiMultiBand,
)
from tests.helpers import make_identity

_S = ARSupportType
_C = ARWiFiCapability
_G = ARWiFiGeneration
_MB = ARWiFiMultiBand


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ("RT-AC66U", _G.WIFI_5),
        ("RT-AC5300", _G.WIFI_5),
        ("RT-AX88U", _G.WIFI_6),
        ("GT-AXE16000", _G.WIFI_6),
        ("GT-BE98", _G.WIFI_7),
        ("GT-BN98", _G.WIFI_8),
        ("GT-BN98 Pro", _G.WIFI_8),
        # No marker in the name
        ("ZenWiFi-XT8", _G.UNKNOWN),
        (None, _G.UNKNOWN),
        ("", _G.UNKNOWN),
    ],
)
def test_wifi_generation_from_model(
    model: str | None, expected: ARWiFiGeneration
) -> None:
    """The WiFi generation is read from the model name marker."""

    assert _wifi_generation_from_model(model) is expected


def _identity(
    *,
    model: str | None = None,
    bands: int = 0,
    generation: ARWiFiGeneration = _G.UNKNOWN,
    multiband: ARWiFiMultiBand = _MB.UNKNOWN,
    units: list[int] | None = None,
) -> ARDeviceIdentity:
    wifi = {
        band: unit for unit, band in enumerate(list(ARWiFiBand)[1 : bands + 1])
    }
    capabilities: dict[ARWiFiCapability, object] = {}
    if generation is not _G.UNKNOWN:
        capabilities[_C.GENERATION] = generation
    if multiband is not _MB.UNKNOWN:
        capabilities[_C.MULTIBAND] = multiband
    if units is not None:
        capabilities[_C.UNITS] = units
    return make_identity(
        model=model, wifi=wifi, support={_S.WIFI_CAPABILITIES: capabilities}
    )


class TestRecoverSupport:
    """Tests for recover_support."""

    def test_recovers_both_from_legacy_data(self) -> None:
        """A legacy device recovers generation from model and band count."""

        identity = _identity(model="RT-AC66U", bands=2)

        recover_support(identity)

        capabilities = identity.support[_S.WIFI_CAPABILITIES]
        assert capabilities[_C.GENERATION] is _G.WIFI_5
        assert capabilities[_C.MULTIBAND] is _MB.DUALBAND

    def test_keeps_fetched_values(self) -> None:
        """A real fetched value is never overwritten by recovery."""

        identity = _identity(
            model="RT-AC66U",
            bands=2,
            generation=_G.WIFI_7,
            multiband=_MB.TRIBAND,
        )

        recover_support(identity)

        capabilities = identity.support[_S.WIFI_CAPABILITIES]
        assert capabilities[_C.GENERATION] is _G.WIFI_7
        assert capabilities[_C.MULTIBAND] is _MB.TRIBAND

    def test_unrecoverable_stays_unknown(self) -> None:
        """No model marker and no bands leaves both unknown."""

        identity = _identity(model="ZenWiFi-XT8", bands=0)

        recover_support(identity)

        capabilities = identity.support[_S.WIFI_CAPABILITIES]
        assert _C.GENERATION not in capabilities
        assert _C.MULTIBAND not in capabilities

    @pytest.mark.parametrize(
        ("bands", "units", "expected"),
        [
            # The flags miss the 4th radio
            (4, [0, 1, 2], [0, 1, 2, 3]),
            (2, None, [0, 1]),
            # No band map keeps the flags
            (0, [0, 1], [0, 1]),
        ],
    )
    def test_units_from_bands(
        self, bands: int, units: list[int] | None, expected: list[int]
    ) -> None:
        """The WiFi units follow the band map when it is known."""

        identity = _identity(bands=bands, units=units)

        recover_support(identity)

        capabilities = identity.support[_S.WIFI_CAPABILITIES]
        assert capabilities[_C.UNITS] == expected
