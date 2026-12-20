"""Tests for the network source dispatch."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.const import AR_CALL_FETCH_STATE, AR_CALL_TRANSLATE_STATE
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.network.enums import ARNetworkField, ARNetworkType
from asusrouter.modules.network.source import (
    ARNetworkSource,
    ARNetworkSourceUniversal,
    _sdn_supported,
    fetch_state,
    translate_state,
)
from asusrouter.modules.nvram import (
    ARNvramIndexSource,
    ARNvramIndexType,
    ARNvramType,
)
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.registry import ARCallableRegistry as ARCallReg
from tests.helpers import encode_nvram_list as _enc, first_item, make_identity


def _identity(
    *, sdn: bool | None = None, wifi: dict | None = None
) -> ARDeviceIdentity:
    """Build an identity with a support map and wifi map."""

    support = {} if sdn is None else {ARSupportType.SDN: sdn}
    return make_identity(support=support, wifi=wifi)


class TestSdnSupported:
    """Tests for _sdn_supported."""

    @pytest.mark.parametrize(
        ("sdn", "expected"),
        [(True, True), (False, False), (None, False)],
    )
    def test_flag(self, sdn: bool | None, expected: bool) -> None:
        """The mtlancfg SDN flag drives SDN support."""

        assert _sdn_supported(_identity(sdn=sdn)) is expected

    def test_no_identity(self) -> None:
        """No identity means no SDN."""

        assert _sdn_supported(None) is False


class TestGetState:
    """Tests for fetch_state backend selection."""

    async def test_sdn_backend(self) -> None:
        """An SDN device fetches sdn_rl first, through the nvram module."""

        fetch_data_callback = AsyncMock(return_value={})
        result = await fetch_state(
            AsyncMock(),
            ARNetworkSourceUniversal,
            identity=_identity(sdn=True),
            fetch_data_callback=fetch_data_callback,
        )

        assert result == {}
        assert fetch_data_callback.call_args.args[0] is ARNvramType.SDN_RL

    async def test_legacy_backend(self) -> None:
        """A non-SDN device fetches per-band nvram."""

        fetch_data_callback = AsyncMock(return_value={})
        await fetch_state(
            AsyncMock(),
            ARNetworkSourceUniversal,
            identity=_identity(wifi={ARWiFiBand.BAND_2G1: 0}),
            fetch_data_callback=fetch_data_callback,
        )

        items = fetch_data_callback.call_args.args[0]
        assert ARNvramIndexSource(ARNvramIndexType.WL_SSID, 0) in items


class TestTranslateState:
    """Tests for translate_state backend selection."""

    @pytest.mark.parametrize("data", [None, "text", 42])
    def test_bad_data(self, data: Any) -> None:
        """Non-dict data yields an empty result."""

        assert translate_state(data) == {}

    def test_sdn_data(self) -> None:
        """Data with sdn_rl uses the SDN parser."""

        data = {
            ARNvramType.SDN_RL: _enc("<1>MAINFH>1>0>0>2"),
            ARNvramIndexSource(ARNvramIndexType.AP_SSID, "m2"): "Net",
        }
        result = translate_state(
            data, identity=_identity(wifi={ARWiFiBand.BAND_2G1: 0})
        )

        assert ARNetworkType.MAINFH in result

    def test_legacy_data(self) -> None:
        """Data without sdn_rl uses the legacy parser."""

        data = {
            ARNvramIndexSource(ARNvramIndexType.WL_SSID, 0): "Net",
            ARNvramIndexSource(ARNvramIndexType.WL_RADIO, 0): "1",
        }
        result = translate_state(
            data, identity=_identity(wifi={ARWiFiBand.BAND_2G1: 0})
        )

        net = first_item(result, ARNetworkType.MAINFH)
        assert net[ARNetworkField.SSID].value == "Net"


def test_source_is_registered() -> None:
    """The source registers fetch_state and translate_state."""

    assert (
        ARCallReg.get_callable(ARNetworkSourceUniversal, AR_CALL_FETCH_STATE)
        is fetch_state
    )
    assert (
        ARCallReg.get_callable(ARNetworkSource, AR_CALL_TRANSLATE_STATE)
        is translate_state
    )
