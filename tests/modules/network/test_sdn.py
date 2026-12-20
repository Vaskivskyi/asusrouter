"""Tests for the network SDN backend."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.modules.common.command import ARService
from asusrouter.modules.network import sdn
from asusrouter.modules.network.enums import (
    ARNetworkBackend,
    ARNetworkField,
    ARNetworkSchedule,
    ARNetworkType,
)
from asusrouter.modules.network.handle import ARNetworkHandle, ARNetworkKey
from asusrouter.modules.nvram import (
    ARNvramIndexSource,
    ARNvramIndexType,
    ARNvramType,
)
from asusrouter.modules.wifi import ARWiFiAuthMode, ARWiFiBand
from asusrouter.tools.identifiers import MacAddress, Password, Ssid
from tests.helpers import encode_nvram_list as _enc, first_item

_MAC = "AA:BB:CC:DD:EE:FF"
_BANDS = [ARWiFiBand.BAND_2G1, ARWiFiBand.BAND_5G1, ARWiFiBand.BAND_6G1]


# idx 0 (skipped), MAINFH -> apm2, Customized -> apg4
_SDN_RL = _enc("<0>DEFAULT>1>0>0>0<1>MAINFH>1>0>0>2<3>Customized>1>0>0>4")

# security: band 3 (2.4+5) psk2sae, band 16 (6G) sae
_SECURITY = _enc("<3>psk2sae>aes>secret>0<16>sae>aes>secret>0")

_MAIN_HANDLE = ARNetworkHandle(
    backend=ARNetworkBackend.SDN, sdn_idx=1, ap_prefix="apm", ap_idx=2
)
_GUEST_HANDLE = ARNetworkHandle(
    backend=ARNetworkBackend.SDN, sdn_idx=3, ap_prefix="apg", ap_idx=4
)


def _keyed(data: dict[str, Any]) -> dict[Any, Any]:
    """Re-key raw nvram values by the items the backend reads."""

    items: dict[str, Any] = {
        item.key: item
        for handle in (_MAIN_HANDLE, _GUEST_HANDLE)
        for item in sdn._ap_items(handle)
    }
    items[ARNvramType.SDN_RL.value] = ARNvramType.SDN_RL
    return {items[key]: value for key, value in data.items()}


_AP_DATA = {
    "sdn_rl": _SDN_RL,
    "apm2_enable": "1",
    "apm2_ssid": "MainNet",
    "apm2_hide_ssid": "0",
    "apm2_security": _SECURITY,
    "apm2_ap_isolate": "0",
    "apm2_macmode": "disabled",
    "apm2_mlo": "2",
    "apm2_maclist": _enc(f"<{_MAC}>"),
    "apm2_dut_list": _enc("<*>19>"),
    "apm2_11be": "1",
    "apm2_timesched": "1",
    "apm2_sched": "W1E2",
    "apg4_enable": "1",
    "apg4_ssid": "Guest",
    "apg4_security": _enc("<3>psk2>aes>guestpass>0"),
    "apg4_dut_list": _enc("<*>1>"),
    "apg4_bw_limit": _enc("<1>2048>5120"),
}


class TestParseSdnRl:
    """Tests for _parse_sdn_rl."""

    def test_profiles_and_prefix(self) -> None:
        """Profiles parse with prefix and enable; idx 0 is skipped."""

        assert sdn._parse_sdn_rl(_SDN_RL) == [
            (ARNetworkType.MAINFH, _MAIN_HANDLE, True),
            (ARNetworkType.CUSTOMIZED, _GUEST_HANDLE, True),
        ]

    @pytest.mark.parametrize("raw", [None, "", _enc("<1>X>1")])
    def test_bad_rows(self, raw: Any) -> None:
        """Short or empty rule-lists yield no profiles."""

        assert sdn._parse_sdn_rl(raw) == []

    def test_non_numeric_apg_idx(self) -> None:
        """A non-numeric apg index is skipped."""

        assert sdn._parse_sdn_rl(_enc("<1>X>1>0>0>z")) == []


class TestParseSecurity:
    """Tests for _parse_security."""

    def test_password_and_per_band(self) -> None:
        """Password is network-wide; auth is per-band (6G=SAE)."""

        password, per_band = sdn._parse_security(_SECURITY, _BANDS)

        assert password == Password("secret")
        assert (
            per_band[ARWiFiBand.BAND_2G1][ARNetworkField.AUTH]
            is ARWiFiAuthMode.PSK2SAE
        )
        assert (
            per_band[ARWiFiBand.BAND_6G1][ARNetworkField.AUTH]
            is ARWiFiAuthMode.SAE
        )
        assert per_band[ARWiFiBand.BAND_2G1][ARNetworkField.CIPHER] == "aes"
        assert ARNetworkField.PASSWORD not in per_band[ARWiFiBand.BAND_2G1]

    def test_band_without_entry(self) -> None:
        """A band with no matching entry is omitted; password still read."""

        password, per_band = sdn._parse_security(
            _SECURITY, [ARWiFiBand.BAND_5G2]
        )
        assert per_band == {}
        assert password == Password("secret")

    def test_no_password(self) -> None:
        """An empty passphrase yields no password."""

        password, _ = sdn._parse_security(_enc("<3>open>aes>>0"), _BANDS)
        assert password is None


class TestDutBands:
    """Tests for _dut_bands."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (_enc("<*>19>"), _BANDS),
            (_enc("<*>1>"), [ARWiFiBand.BAND_2G1]),
            ("", []),
        ],
        ids=["union", "partial", "empty"],
    )
    def test_bands(self, raw: str, expected: list[ARWiFiBand]) -> None:
        """The band bitmask union maps to the device bands."""

        assert sdn._dut_bands(raw, _BANDS) == expected


class TestSchedule:
    """Tests for _schedule."""

    def test_disabled(self) -> None:
        """No scheduling yields no fields."""

        assert sdn._schedule("0", "", "") == {}

    @pytest.mark.parametrize(
        ("args", "expected"),
        [
            (
                ("1", "W1E2", ""),
                {
                    ARNetworkField.SCHEDULE_MODE: ARNetworkSchedule.SCHEDULED,
                    ARNetworkField.SCHEDULE: "W1E2",
                },
            ),
            (
                ("2", "", "100,200"),
                {
                    ARNetworkField.SCHEDULE_MODE: ARNetworkSchedule.ONE_TIME,
                    ARNetworkField.EXPIRY: "100,200",
                },
            ),
        ],
        ids=["weekly", "one_time"],
    )
    def test_enabled(
        self, args: tuple[str, str, str], expected: dict[ARNetworkField, Any]
    ) -> None:
        """An active schedule keeps only its raw schedule or expiry."""

        assert sdn._schedule(*args) == expected


class TestBandwidth:
    """Tests for _bandwidth."""

    def test_enabled(self) -> None:
        """An enabled limiter yields both rates in bits/s."""

        assert sdn._bandwidth(_enc("<1>2048>5120")) == {
            ARNetworkField.BANDWIDTH_LIMIT_DOWNLOAD: 5120 * 1024,
            ARNetworkField.BANDWIDTH_LIMIT_UPLOAD: 2048 * 1024,
        }

    @pytest.mark.parametrize("raw", [_enc("<0>>"), "", None])
    def test_disabled(self, raw: Any) -> None:
        """A disabled or empty limiter yields no fields."""

        assert sdn._bandwidth(raw) == {}


class TestFetch:
    """Tests for the two-step SDN fetch."""

    async def test_two_step(self) -> None:
        """sdn_rl is fetched first, then the referenced AP groups."""

        ssid = ARNvramIndexSource(ARNvramIndexType.AP_SSID, "m2")
        callback = AsyncMock(
            side_effect=[{ARNvramType.SDN_RL: _SDN_RL}, {ssid: "MainNet"}]
        )

        result = await sdn.async_fetch(callback)

        assert result == {ARNvramType.SDN_RL: _SDN_RL, ssid: "MainNet"}
        assert callback.call_args_list[0].args[0] is ARNvramType.SDN_RL
        items = callback.call_args_list[1].args[0]
        assert ssid in items
        assert ARNvramIndexSource(ARNvramIndexType.AP_SSID, "g4") in items

    @pytest.mark.parametrize(
        ("response", "expected", "calls"),
        [
            ({}, {}, 1),
            ({ARNvramType.SDN_RL: ""}, {ARNvramType.SDN_RL: ""}, 1),
        ],
        ids=["no_sdn_rl", "no_profiles"],
    )
    async def test_single_step(
        self, response: dict[Any, Any], expected: dict[Any, Any], calls: int
    ) -> None:
        """Without referenced AP groups there is no second fetch."""

        callback = AsyncMock(return_value=response)

        assert await sdn.async_fetch(callback) == expected
        assert callback.call_count == calls


class TestBuildTogglePayload:
    """Tests for build_toggle_payload."""

    @pytest.mark.parametrize(
        ("handle", "state", "enable_key", "row"),
        [
            (_MAIN_HANDLE, False, "apm2_enable", "<1>MAINFH>0>0>0>2"),
            (_GUEST_HANDLE, True, "apg4_enable", "<3>Customized>1>0>0>4"),
        ],
        ids=["disable", "enable"],
    )
    def test_flips_target(
        self,
        handle: ARNetworkHandle,
        state: bool,
        enable_key: str,
        row: str,
    ) -> None:
        """The target profile's sdn_enable and AP enable follow the state."""

        payload = sdn.build_toggle_payload(_SDN_RL, handle, state)

        assert payload is not None
        services, arguments = payload
        assert services == [
            ARService.WIRELESS_RESTART,
            f"{ARService.SDN_RESTART} {handle.sdn_idx}",
        ]
        assert arguments[enable_key] == int(state)
        assert row in arguments["sdn_rl"]

    def test_unknown_idx(self) -> None:
        """A profile no longer in sdn_rl yields no payload."""

        handle = ARNetworkHandle(
            backend=ARNetworkBackend.SDN,
            sdn_idx=99,
            ap_prefix="apg",
            ap_idx=4,
        )

        assert sdn.build_toggle_payload(_SDN_RL, handle, True) is None


def test_toggled_items() -> None:
    """A toggle may change sdn_rl and every item of the AP group."""

    items = sdn.toggled_items(_MAIN_HANDLE)

    assert items[0] is ARNvramType.SDN_RL
    assert ARNvramIndexSource(ARNvramIndexType.AP_ENABLE, "m2") in items


class TestTranslate:
    """Tests for sdn.translate."""

    def test_grouped_by_type(self) -> None:
        """Networks are grouped by their SDN type."""

        result = sdn.translate(_keyed(_AP_DATA), _BANDS)
        assert set(result) == {
            ARNetworkType.MAINFH,
            ARNetworkType.CUSTOMIZED,
        }
        # Keyed by the SDN index
        assert list(result[ARNetworkType.MAINFH]) == [
            ARNetworkKey(backend=ARNetworkBackend.SDN, index=1)
        ]
        assert list(result[ARNetworkType.CUSTOMIZED]) == [
            ARNetworkKey(backend=ARNetworkBackend.SDN, index=3)
        ]

    def test_main_network(self) -> None:
        """The main network maps every field."""

        main = first_item(
            sdn.translate(_keyed(_AP_DATA), _BANDS), ARNetworkType.MAINFH
        )

        assert main[ARNetworkField.SSID] == Ssid("MainNet")
        assert main[ARNetworkField.ENABLED] is True
        assert main[ARNetworkField.HIDDEN] is False
        assert main[ARNetworkField.WIFI7] is True
        assert main[ARNetworkField.AP_ISOLATE] is False
        assert main[ARNetworkField.MLO] == 2
        assert (
            main[ARNetworkField.SCHEDULE_MODE] is ARNetworkSchedule.SCHEDULED
        )
        assert main[ARNetworkField.SCHEDULE] == "W1E2"
        assert main[ARNetworkField.MAC_FILTER_LIST] == [MacAddress(_MAC)]
        assert main[ARNetworkField.BANDS] == _BANDS
        assert main[ARNetworkField.PASSWORD] == Password("secret")
        assert main[ARNetworkField.HANDLE] == _MAIN_HANDLE
        assert ARNetworkField.BANDWIDTH_LIMIT_DOWNLOAD not in main
        security = main[ARNetworkField.SECURITY]
        assert (
            security[ARWiFiBand.BAND_6G1][ARNetworkField.AUTH]
            is ARWiFiAuthMode.SAE
        )

    def test_security_limited_to_bound_bands(self) -> None:
        """Security covers only the bands the network is bound to."""

        guest = first_item(
            sdn.translate(_keyed(_AP_DATA), _BANDS), ARNetworkType.CUSTOMIZED
        )

        assert guest[ARNetworkField.BANDS] == [ARWiFiBand.BAND_2G1]
        assert set(guest[ARNetworkField.SECURITY]) == {ARWiFiBand.BAND_2G1}
        assert ARNetworkField.SCHEDULE_MODE not in guest
        assert guest[ARNetworkField.BANDWIDTH_LIMIT_DOWNLOAD] == 5120 * 1024
        assert guest[ARNetworkField.BANDWIDTH_LIMIT_UPLOAD] == 2048 * 1024

    def test_enabled_requires_sdn_enable(self) -> None:
        """A network off at the SDN level is not enabled."""

        data = {"sdn_rl": _enc("<1>MAINFH>0>0>0>2"), "apm2_enable": "1"}
        net = first_item(
            sdn.translate(_keyed(data), _BANDS), ARNetworkType.MAINFH
        )
        assert net[ARNetworkField.ENABLED] is False

    def test_no_bands_without_identity(self) -> None:
        """With no device bands, band-derived fields are omitted."""

        main = first_item(
            sdn.translate(_keyed(_AP_DATA), []), ARNetworkType.MAINFH
        )
        assert main[ARNetworkField.SSID] == Ssid("MainNet")
        assert ARNetworkField.BANDS not in main
        assert ARNetworkField.SECURITY not in main
