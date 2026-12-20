"""Tests for the network legacy backend."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.modules.common.command import ARService
from asusrouter.modules.network import legacy
from asusrouter.modules.network.enums import (
    ARNetworkBackend,
    ARNetworkField,
    ARNetworkType,
)
from asusrouter.modules.network.handle import ARNetworkHandle, ARNetworkKey
from asusrouter.modules.nvram import ARNvramIndexSource, ARNvramIndexType
from asusrouter.modules.wifi import ARWiFiAuthMode, ARWiFiBand
from asusrouter.tools.identifiers import MacAddress, Password, Ssid
from tests.helpers import first_item

_MAC = "AA:BB:CC:DD:EE:FF"
_WIFI = {ARWiFiBand.BAND_2G1: 0, ARWiFiBand.BAND_5G1: 1}

# Main "HomeNet" shared across both bands (smart connect); one 2.4G guest
_DATA = {
    "wl0_vifnames": "wl0.1 wl0.2 wl0.3",
    "wl1_vifnames": "wl1.1 wl1.2 wl1.3",
    "wl0_ssid": "HomeNet",
    "wl0_wpa_psk": "pass1234",
    "wl0_auth_mode_x": "psk2",
    "wl0_crypto": "aes",
    "wl0_closed": "1",
    "wl0_radio": "1",
    "wl0_macmode": "disabled",
    "wl0_maclist_x": f"&#60{_MAC}&#62",
    "wl0_ap_isolate": "0",
    "wl1_ssid": "HomeNet",
    "wl1_wpa_psk": "pass1234",
    "wl1_auth_mode_x": "psk2",
    "wl1_crypto": "aes",
    "wl1_radio": "1",
    "wl1.1_ssid": "",
    "wl0.1_ssid": "Guest",
    "wl0.1_wpa_psk": "guestpw",
    "wl0.1_auth_mode_x": "open",
    "wl0.1_bss_enabled": "1",
    "wl0.1_lanaccess": "off",
    "wl0.1_maclist_x": f"&#60{_MAC}&#62",
    "wl0.1_expire": "3600",
    "wl0.1_expire_tmp": "1200",
    "wl0.1_bw_enabled": "1",
    "wl0.1_bw_dl": "5120",
    "wl0.1_bw_ul": "2048",
}


def _keyed(data: dict[str, Any]) -> dict[ARNvramIndexSource, Any]:
    """Re-key raw nvram values by the items the backend reads."""

    items = {
        item.key: item
        for unit in _WIFI.values()
        for slot in (None, 1, 2, 3)
        for item in legacy._band_items(unit, slot)
    }
    items.update(
        {
            item.key: item
            for item in (legacy._vifnames(unit) for unit in _WIFI.values())
        }
    )
    return {items[key]: value for key, value in data.items()}


class TestFetch:
    """Tests for the legacy fetch."""

    async def test_no_wifi(self) -> None:
        """No wifi map returns nothing without a fetch."""

        callback = AsyncMock()
        assert await legacy.async_fetch(callback, {}) == {}
        callback.assert_not_called()

    async def test_request(self) -> None:
        """Guest keys are fetched only for the slots each band lists."""

        vifnames = {
            legacy._vifnames(0): "wl0.1 wl0.2",
            legacy._vifnames(1): "",
        }
        ssid = ARNvramIndexSource(ARNvramIndexType.WL_SSID, 0)
        callback = AsyncMock(side_effect=[vifnames, {ssid: "X"}])

        assert await legacy.async_fetch(callback, _WIFI) == {
            **vifnames,
            ssid: "X",
        }
        assert callback.call_args_list[0].args[0] == [
            legacy._vifnames(0),
            legacy._vifnames(1),
        ]
        items = callback.call_args_list[1].args[0]
        assert ssid in items
        assert ARNvramIndexSource(ARNvramIndexType.WL_SSID, 1) in items
        assert ARNvramIndexSource(ARNvramIndexType.WL_SSID, "0.2") in items
        assert ARNvramIndexSource(ARNvramIndexType.WL_SSID, "0.3") not in items
        assert ARNvramIndexSource(ARNvramIndexType.WL_SSID, "1.1") not in items


@pytest.mark.parametrize(
    ("vifnames", "expected"),
    [
        ("wl0.1 wl0.2 wl0.3", [1, 2, 3]),
        ("wl0.1 wl0.2 wl0.3 wl0.4", [1, 2, 3]),
        ("wl0.1 wl0.2", [1, 2]),
        ("wl1.1 wl0.2 wl0.x wl0", [2]),
        ("", []),
        (None, []),
    ],
)
def test_guest_slots(vifnames: str | None, expected: list[int]) -> None:
    """Guest slots follow `vifnames` of the band, first 3 only."""

    data = {legacy._vifnames(0): vifnames}
    assert legacy._guest_slots(data, 0) == expected


class TestTranslate:
    """Tests for legacy.translate."""

    def test_main_grouped_by_ssid(self) -> None:
        """The shared main SSID groups both bands into one network."""

        main = legacy.translate(_keyed(_DATA), _WIFI)[ARNetworkType.MAINFH]

        assert len(main) == 1
        [net] = main.values()
        assert net[ARNetworkField.SSID] == Ssid("HomeNet")
        assert net[ARNetworkField.ENABLED] is True
        assert net[ARNetworkField.HIDDEN] is True
        assert net[ARNetworkField.PASSWORD] == Password("pass1234")
        assert net[ARNetworkField.BANDS] == [
            ARWiFiBand.BAND_2G1,
            ARWiFiBand.BAND_5G1,
        ]
        assert net[ARNetworkField.MAC_FILTER_LIST] == [MacAddress(_MAC)]
        security = net[ARNetworkField.SECURITY]
        assert (
            security[ARWiFiBand.BAND_2G1][ARNetworkField.AUTH]
            is ARWiFiAuthMode.PSK2
        )
        assert security[ARWiFiBand.BAND_5G1][ARNetworkField.CIPHER] == "aes"

    def test_guest(self) -> None:
        """A guest slot becomes a GUEST network on its band."""

        guests = legacy.translate(_keyed(_DATA), _WIFI)[ARNetworkType.GUEST]

        assert len(guests) == 1
        [guest] = guests.values()
        assert guest[ARNetworkField.SSID] == Ssid("Guest")
        assert guest[ARNetworkField.ENABLED] is True
        assert guest[ARNetworkField.BANDS] == [ARWiFiBand.BAND_2G1]
        assert guest[ARNetworkField.LAN_ACCESS] is False
        assert guest[ARNetworkField.EXPIRE] == 3600
        assert guest[ARNetworkField.EXPIRE_REMAINING] == 1200
        assert guest[ARNetworkField.BANDWIDTH_LIMIT_DOWNLOAD] == 5120 * 1024
        assert guest[ARNetworkField.BANDWIDTH_LIMIT_UPLOAD] == 2048 * 1024
        # Guests read the web UI list `maclist_x`, as the main network
        assert guest[ARNetworkField.MAC_FILTER_LIST] == [MacAddress(_MAC)]
        assert (
            guest[ARNetworkField.SECURITY][ARWiFiBand.BAND_2G1][
                ARNetworkField.AUTH
            ]
            is ARWiFiAuthMode.OPEN
        )

    def test_main_has_no_guest_fields(self) -> None:
        """Guest-only nvram is absent on the main network."""

        main = first_item(
            legacy.translate(_keyed(_DATA), _WIFI), ARNetworkType.MAINFH
        )

        assert ARNetworkField.LAN_ACCESS not in main
        assert ARNetworkField.EXPIRE not in main
        assert ARNetworkField.EXPIRE_REMAINING not in main
        assert ARNetworkField.BANDWIDTH_LIMIT_DOWNLOAD not in main

    def test_main_enabled_if_any_band_on(self) -> None:
        """A shared main stays enabled while any band radio is on."""

        data = dict(_DATA)
        data["wl0_radio"] = "0"  # 2.4G off, 5G still on
        net = first_item(
            legacy.translate(_keyed(data), _WIFI), ARNetworkType.MAINFH
        )

        assert net[ARNetworkField.ENABLED] is True

    def test_main_disabled_if_all_bands_off(self) -> None:
        """A shared main is disabled only when every band radio is off."""

        data = dict(_DATA)
        data["wl0_radio"] = "0"
        data["wl1_radio"] = "0"
        net = first_item(
            legacy.translate(_keyed(data), _WIFI), ARNetworkType.MAINFH
        )

        assert net[ARNetworkField.ENABLED] is False

    def test_split_ssid(self) -> None:
        """Different per-band SSIDs become separate networks."""

        data = {
            "wl0_ssid": "Net2G",
            "wl0_radio": "1",
            "wl1_ssid": "Net5G",
            "wl1_radio": "1",
        }
        main = legacy.translate(_keyed(data), _WIFI)[ARNetworkType.MAINFH]

        assert {n[ARNetworkField.SSID] for n in main.values()} == {
            Ssid("Net2G"),
            Ssid("Net5G"),
        }

    def test_guest_not_listed(self) -> None:
        """A slot missing from `vifnames` is not a guest network."""

        data = {**_DATA, "wl0_vifnames": "wl0.2 wl0.3"}
        assert ARNetworkType.GUEST not in legacy.translate(_keyed(data), _WIFI)

    def test_no_networks(self) -> None:
        """No configured SSIDs yield an empty result."""

        assert legacy.translate({}, _WIFI) == {}

    def test_main_handle(self) -> None:
        """The main network carries a legacy handle with per-band units."""

        main = first_item(
            legacy.translate(_keyed(_DATA), _WIFI), ARNetworkType.MAINFH
        )
        assert main[ARNetworkField.HANDLE] == ARNetworkHandle(
            backend=ARNetworkBackend.LEGACY, units=((0, None), (1, None))
        )

    def test_keys(self) -> None:
        """Networks are keyed by their first band and guest slot."""

        result = legacy.translate(_keyed(_DATA), _WIFI)
        assert list(result[ARNetworkType.MAINFH]) == [
            ARNetworkKey(backend=ARNetworkBackend.LEGACY, index=0)
        ]
        assert list(result[ARNetworkType.GUEST]) == [
            ARNetworkKey(backend=ARNetworkBackend.LEGACY, index=0, slot=1)
        ]

    def test_guest_handle(self) -> None:
        """The guest network carries a legacy handle with its unit and slot."""

        guest = first_item(
            legacy.translate(_keyed(_DATA), _WIFI), ARNetworkType.GUEST
        )
        assert guest[ARNetworkField.HANDLE] == ARNetworkHandle(
            backend=ARNetworkBackend.LEGACY, units=((0, 1),)
        )


class TestBuildTogglePayload:
    """Tests for build_toggle_payload."""

    def test_main_toggles_radio(self) -> None:
        """A main handle toggles the per-band radio, wireless restart only."""

        handle = ARNetworkHandle(
            backend=ARNetworkBackend.LEGACY, units=((0, None), (1, None))
        )
        services, arguments = legacy.build_toggle_payload(handle, False)

        assert services == [ARService.WIRELESS_RESTART]
        assert arguments == {"wl0_radio": 0, "wl1_radio": 0}

    def test_guest_enable_clears_expire(self) -> None:
        """Enabling a guest sets bss_enabled and clears the time limit."""

        handle = ARNetworkHandle(
            backend=ARNetworkBackend.LEGACY, units=((0, 1),)
        )
        services, arguments = legacy.build_toggle_payload(handle, True)

        assert services == [
            ARService.WIRELESS_RESTART,
            ARService.FIREWALL_RESTART,
            ARService.QOS_RESTART,
        ]
        assert arguments == {
            "wl0.1_bss_enabled": 1,
            "wl0.1_expire": 0,
        }

    def test_guest_disable_keeps_expire_untouched(self) -> None:
        """Disabling a guest clears bss_enabled without touching expire."""

        handle = ARNetworkHandle(
            backend=ARNetworkBackend.LEGACY, units=((0, 1),)
        )
        services, arguments = legacy.build_toggle_payload(handle, False)

        assert services == [
            ARService.WIRELESS_RESTART,
            ARService.FIREWALL_RESTART,
        ]
        assert arguments == {"wl0.1_bss_enabled": 0}


def test_toggled_items() -> None:
    """A toggle may change every nvram item of the handle's bands."""

    handle = ARNetworkHandle(
        backend=ARNetworkBackend.LEGACY, units=((0, None), (0, 1))
    )

    items = legacy.toggled_items(handle)

    assert ARNvramIndexSource(ARNvramIndexType.WL_RADIO, 0) in items
    assert ARNvramIndexSource(ARNvramIndexType.WL_BSS_ENABLED, "0.1") in items
