"""Tests for the device identity module."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from asusrouter.const import DEFAULT_IDENTITY_BRAND
from asusrouter.modules.aimesh.topology import ARAiMeshTopology
from asusrouter.modules.common.device import AROperationMode
from asusrouter.modules.device.identity import (
    ARDeviceIdentity,
    _translate_firmware,
    _translate_identity_base,
    _translate_operation_mode,
    _translate_wifi,
)
from asusrouter.modules.firmware import ARFirmware
from asusrouter.modules.nvram import (
    ARNvramIndexSource,
    ARNvramIndexType,
    ARNvramType,
)
from asusrouter.modules.support import ARSupportSourceUniversal
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.wifi import ARWiFiBand, ARWiFiCapability
from asusrouter.tools.identifiers import Serial, Username


class TestTranslateFirmware:
    """Tests for _translate_firmware."""

    @pytest.mark.parametrize(
        ("data", "expected_major", "expected_minor", "expected_build"),
        [
            (
                {
                    ARNvramType.FW_MAJOR: "3.0.0.4",
                    ARNvramType.FW_MINOR: 388,
                    ARNvramType.FW_BUILD: "40456_g8178ee0",
                },
                (3, 0, 0, 4),
                388,
                40456,
            ),
            (
                {
                    ARNvramType.FW_MAJOR: "9.0.0.6",
                    ARNvramType.FW_MINOR: "102",
                    ARNvramType.FW_BUILD: "4856_g8178ee0",
                },
                (9, 0, 0, 6),
                102,
                4856,
            ),
            ({}, None, None, None),
        ],
    )
    def test_translate_firmware(
        self,
        data: dict[Any, Any],
        expected_major: tuple[int, ...] | None,
        expected_minor: int | None,
        expected_build: int | None,
    ) -> None:
        """Reads FW_MAJOR/MINOR/BUILD keys and builds ARFirmware."""

        fw = _translate_firmware(data)
        assert isinstance(fw, ARFirmware)
        assert fw.major == expected_major
        assert fw.minor == expected_minor
        assert fw.build == expected_build


class TestTranslateWifi:
    """Tests for _translate_wifi."""

    @pytest.mark.parametrize(
        ("data", "support", "expected"),
        [
            (
                {ARNvramType.WIRELESS_BANDS: "2g1&#605g1"},
                {
                    ARSupportType.WIFI_CAPABILITIES: {
                        ARWiFiCapability.UNITS: (0, 1)
                    }
                },
                {ARWiFiBand.BAND_2G1: 0, ARWiFiBand.BAND_5G1: 1},
            ),
            (
                {ARNvramType.WIRELESS_BANDS: "2g1&#605g1&#605g2"},
                {
                    ARSupportType.WIFI_CAPABILITIES: {
                        ARWiFiCapability.UNITS: (0, 1, 2)
                    }
                },
                {
                    ARWiFiBand.BAND_2G1: 0,
                    ARWiFiBand.BAND_5G1: 1,
                    ARWiFiBand.BAND_5G2: 2,
                },
            ),
            # Invalid band string raises ValueError in ARWiFiBand → skipped
            (
                {ARNvramType.WIRELESS_BANDS: "2g1&#60invalid_band&#605g1"},
                {
                    ARSupportType.WIFI_CAPABILITIES: {
                        ARWiFiCapability.UNITS: (0, 1, 2)
                    }
                },
                {ARWiFiBand.BAND_2G1: 0, ARWiFiBand.BAND_5G1: 2},
            ),
            # No WIFI_UNITS → zip stops immediately
            (
                {ARNvramType.WIRELESS_BANDS: "2g1&#605g1"},
                {},
                {},
            ),
            # Empty band string
            (
                {ARNvramType.WIRELESS_BANDS: ""},
                {
                    ARSupportType.WIFI_CAPABILITIES: {
                        ARWiFiCapability.UNITS: (0, 1)
                    }
                },
                {},
            ),
            # Missing WIRELESS_BANDS key
            (
                {},
                {
                    ARSupportType.WIFI_CAPABILITIES: {
                        ARWiFiCapability.UNITS: (0, 1)
                    }
                },
                {},
            ),
            # Fewer ids than bands → zip stops early
            (
                {ARNvramType.WIRELESS_BANDS: "2g1&#605g1&#605g2"},
                {
                    ARSupportType.WIFI_CAPABILITIES: {
                        ARWiFiCapability.UNITS: (0,)
                    }
                },
                {ARWiFiBand.BAND_2G1: 0},
            ),
            # ARWiFiBand.UNKNOWN is a valid member ("unknown")
            # but must be skipped
            (
                {ARNvramType.WIRELESS_BANDS: "2g1&#60unknown&#605g1"},
                {
                    ARSupportType.WIFI_CAPABILITIES: {
                        ARWiFiCapability.UNITS: (0, 1, 2)
                    }
                },
                {ARWiFiBand.BAND_2G1: 0, ARWiFiBand.BAND_5G1: 2},
            ),
        ],
    )
    def test_translate_wifi(
        self,
        data: dict[Any, Any],
        support: dict[ARSupportType, Any],
        expected: dict[ARWiFiBand, int],
    ) -> None:
        """Parses bands string and WIFI_UNITS into ARWiFiBand dict."""

        assert _translate_wifi(data, support) == expected

    def _nband(self, **units: str) -> dict[Any, Any]:
        """Build a payload with `wl{}_nband` values keyed by unit."""

        return {
            ARNvramIndexSource(ARNvramIndexType.WL_NBAND, int(unit)): value
            for unit, value in units.items()
        }

    def test_nband_fallback(self) -> None:
        """With no WIRELESS_BANDS, bands come from per-radio nband."""

        # RT-AC66U: 2.4GHz (nband 2) + 5GHz (nband 1)
        data = self._nband(**{"0": "2", "1": "1"})
        assert _translate_wifi(data, {}) == {
            ARWiFiBand.BAND_2G1: 0,
            ARWiFiBand.BAND_5G1: 1,
        }

    def test_nband_first_unit_wins(self) -> None:
        """A repeated band keeps the first unit."""

        data = self._nband(**{"0": "1", "1": "1"})
        assert _translate_wifi(data, {}) == {ARWiFiBand.BAND_5G1: 0}

    def test_nband_unknown_skipped(self) -> None:
        """An unknown nband code is skipped."""

        data = self._nband(**{"0": "99"})
        assert _translate_wifi(data, {}) == {}

    def test_bands_preferred_over_nband(self) -> None:
        """WIRELESS_BANDS wins when present, ignoring nband."""

        data = {
            ARNvramType.WIRELESS_BANDS: "2g1",
            **self._nband(**{"0": "1"}),
        }
        assert _translate_wifi(
            data,
            {ARSupportType.WIFI_CAPABILITIES: {ARWiFiCapability.UNITS: (0,)}},
        ) == {
            ARWiFiBand.BAND_2G1: 0,
        }


class TestTranslateIdentityBase:
    """Tests for _translate_identity_base."""

    @pytest.mark.parametrize(
        (
            "data",
            "expected_mac_asus",
            "expected_model",
            "expected_original",
            "expected_serial",
        ),
        [
            (
                {
                    ARNvramType.MAC: "AA:BB:CC:11:22:33",
                    ARNvramType.MODEL: "RT-AX88U",
                    ARNvramType.MODEL_ORIGINAL: "RT-AX88U_V2",
                    ARNvramType.SERIAL: "ABC123XYZ",
                },
                "AA:BB:CC:11:22:33",
                "RT-AX88U",
                "RT-AX88U_V2",
                "ABC123XYZ",
            ),
            # Lowercase MAC is parsed and can round-trip as_asus()
            (
                {
                    ARNvramType.MAC: "aa:bb:cc:11:22:33",
                    ARNvramType.MODEL: "RT-AX56U",
                    ARNvramType.MODEL_ORIGINAL: None,
                    ARNvramType.SERIAL: None,
                },
                "AA:BB:CC:11:22:33",
                "RT-AX56U",
                None,
                None,
            ),
            # Blank label MAC falls back to the LAN hardware address
            (
                {
                    ARNvramType.MAC: "",
                    ARNvramType.MAC_LAN: "AA:BB:CC:11:22:33",
                    ARNvramType.MODEL: "RT-AC66U",
                },
                "AA:BB:CC:11:22:33",
                "RT-AC66U",
                None,
                None,
            ),
            # Blank label and LAN MAC fall back to the WAN hardware address
            (
                {
                    ARNvramType.MAC: "",
                    ARNvramType.MAC_LAN: "",
                    ARNvramType.MAC_WAN: "AA:BB:CC:11:22:44",
                },
                "AA:BB:CC:11:22:44",
                None,
                None,
                None,
            ),
            # All missing → all None
            ({}, None, None, None, None),
        ],
    )
    def test_translate_identity_base(
        self,
        data: dict[Any, Any],
        expected_mac_asus: str | None,
        expected_model: str | None,
        expected_original: str | None,
        expected_serial: str | None,
    ) -> None:
        """Extracts MAC, model, model_original, serial from data."""

        mac, model, model_original, serial = _translate_identity_base(data)
        if expected_mac_asus is None:
            assert mac is None
        else:
            assert mac is not None
            assert mac.as_asus() == expected_mac_asus
        assert model == expected_model
        assert model_original == expected_original
        assert serial == expected_serial


class TestARDeviceIdentityInit:
    """Tests for ARDeviceIdentity.__init__ defaults."""

    def test_defaults(self) -> None:
        """Fresh instance has expected default values for all attributes."""

        identity = ARDeviceIdentity()
        assert identity.brand == DEFAULT_IDENTITY_BRAND
        assert isinstance(identity.firmware, ARFirmware)
        assert identity.firmware == ARFirmware()
        assert identity.mac is None
        assert identity.model is None
        assert identity.model_original is None
        assert identity.serial is None
        assert identity.support == {}
        assert identity.wifi == {}


class TestARDeviceIdentityProperties:
    """Tests for ARDeviceIdentity property accessors."""

    def test_brand(self) -> None:
        """Brand returns the internal _brand value."""

        identity = ARDeviceIdentity()
        assert identity.brand == DEFAULT_IDENTITY_BRAND

    def test_firmware(self) -> None:
        """Firmware returns the internal _firmware value."""

        identity = ARDeviceIdentity()
        fw = ARFirmware((3, 0, 0, 4), 388, 8)
        identity._firmware = fw
        assert identity.firmware is fw

    def test_mac(self) -> None:
        """Mac returns None by default and the set value after assignment."""

        identity = ARDeviceIdentity()
        assert identity.mac is None

    def test_model(self) -> None:
        """Model returns None by default."""

        identity = ARDeviceIdentity()
        assert identity.model is None

    def test_model_original(self) -> None:
        """model_original returns None by default."""

        identity = ARDeviceIdentity()
        assert identity.model_original is None

    def test_serial(self) -> None:
        """Serial returns None by default."""

        identity = ARDeviceIdentity()
        assert identity.serial is None

    def test_support(self) -> None:
        """Support returns empty dict by default."""

        identity = ARDeviceIdentity()
        assert identity.support == {}

    def test_wifi(self) -> None:
        """Wifi returns empty dict by default."""

        identity = ARDeviceIdentity()
        assert identity.wifi == {}

    def test_wifi_by_unit(self) -> None:
        """wifi_by_unit inverts the band -> unit map."""

        identity = ARDeviceIdentity()
        identity._wifi = {ARWiFiBand.BAND_2G1: 0, ARWiFiBand.BAND_5G1: 1}
        assert identity.wifi_by_unit == {
            0: ARWiFiBand.BAND_2G1,
            1: ARWiFiBand.BAND_5G1,
        }


class TestARDeviceIdentityBuild:
    """Tests for ARDeviceIdentity.build classmethod."""

    def test_build_full_data(self) -> None:
        """Build populates all fields from a complete data dict."""

        support_data = {
            ARSupportType.WIFI_CAPABILITIES: {ARWiFiCapability.UNITS: (0, 1)}
        }
        data: dict[Any, Any] = {
            ARSupportSourceUniversal: support_data,
            ARNvramType.FW_MAJOR: "3.0.0.4",
            ARNvramType.FW_MINOR: 388,
            ARNvramType.FW_BUILD: "40456_g8178ee0",
            ARNvramType.MAC: "AA:BB:CC:11:22:33",
            ARNvramType.MODEL: "RT-AX88U",
            ARNvramType.MODEL_ORIGINAL: "RT-AX88U_V2",
            ARNvramType.SERIAL: "ABC123XYZ",
            ARNvramType.WIRELESS_BANDS: "2g1&#605g1",
        }
        identity = ARDeviceIdentity.build(data)

        assert isinstance(identity, ARDeviceIdentity)
        # Recovery fills the identity copy, the cached support is untouched
        assert identity.support is not support_data
        assert identity.support[ARSupportType.WIFI_CAPABILITIES][
            ARWiFiCapability.UNITS
        ] == (0, 1)
        assert support_data == {
            ARSupportType.WIFI_CAPABILITIES: {ARWiFiCapability.UNITS: (0, 1)}
        }
        assert identity.firmware.major == (3, 0, 0, 4)
        assert identity.firmware.minor == 388
        assert identity.firmware.build == 40456
        assert identity.mac is not None
        assert identity.mac.as_asus() == "AA:BB:CC:11:22:33"
        assert identity.model == "RT-AX88U"
        assert identity.model_original == "RT-AX88U_V2"
        assert identity.serial == Serial("ABC123XYZ")
        assert isinstance(identity.serial, Serial)
        assert identity.wifi == {
            ARWiFiBand.BAND_2G1: 0,
            ARWiFiBand.BAND_5G1: 1,
        }

    def test_build_support_not_dict_falls_back_to_empty(self) -> None:
        """Build treats non-dict support value as empty dict."""

        data: dict[Any, Any] = {ARSupportSourceUniversal: "not_a_dict"}
        identity = ARDeviceIdentity.build(data)
        assert identity.support == {}

    def test_build_support_none_falls_back_to_empty(self) -> None:
        """Build treats None support value as empty dict."""

        data: dict[Any, Any] = {ARSupportSourceUniversal: None}
        identity = ARDeviceIdentity.build(data)
        assert identity.support == {}

    def test_build_empty_data(self) -> None:
        """Build with empty data produces all-default identity."""

        identity = ARDeviceIdentity.build({})
        assert identity.support == {}
        assert identity.firmware == ARFirmware()
        assert identity.mac is None
        assert identity.model is None
        assert identity.model_original is None
        assert identity.serial is None
        assert identity.wifi == {}


class TestAimesh:
    """Tests for the live AiMesh topology on the identity."""

    def test_default_is_empty_topology(self) -> None:
        """A fresh identity carries an empty topology."""

        aimesh = ARDeviceIdentity().aimesh

        assert isinstance(aimesh, ARAiMeshTopology)
        assert aimesh.nodes == {}

    def test_update_swaps_snapshot(self) -> None:
        """update_aimesh replaces the whole snapshot."""

        identity = ARDeviceIdentity()
        topology = ARAiMeshTopology()

        identity.update_aimesh(topology)

        assert identity.aimesh is topology


class TestBoottime:
    """Tests for the live boot time on the identity."""

    def test_default_is_none(self) -> None:
        """A fresh identity carries no boot time."""

        assert ARDeviceIdentity().boottime is None

    def test_update_sets_boottime(self) -> None:
        """update_boottime stores the value."""

        identity = ARDeviceIdentity()
        boottime = datetime(2026, 1, 1, tzinfo=UTC)

        identity.update_boottime(boottime)

        assert identity.boottime == boottime

    def test_moved_boottime_is_not_a_reboot(self) -> None:
        """The device's clock steps, so a moved boot time proves nothing."""

        identity = ARDeviceIdentity()
        identity.update_boottime(datetime(2026, 1, 1, tzinfo=UTC))

        identity.update_boottime(datetime(2026, 1, 2, tzinfo=UTC))

        assert identity.rebooted is False

    def test_mark_reboot_flags_reboot(self) -> None:
        """mark_reboot flags a reboot without reading the uptime."""

        identity = ARDeviceIdentity()

        identity.mark_reboot()

        assert identity.rebooted is True


class TestDeviceTime:
    """Tests for the device's own clock on the identity."""

    def test_default_is_none(self) -> None:
        """A fresh identity carries no device time."""

        assert ARDeviceIdentity().device_time is None

    def test_update_sets_device_time(self) -> None:
        """update_device_time stores the value."""

        identity = ARDeviceIdentity()
        device_time = datetime(2026, 7, 31, 10, 24, 4, tzinfo=UTC)

        identity.update_device_time(device_time)

        assert identity.device_time == device_time

    def test_update_does_not_flag_a_reboot(self) -> None:
        """The clock moves on its own; only the uptime says anything."""

        identity = ARDeviceIdentity()
        identity.update_device_time(datetime(2026, 1, 1, tzinfo=UTC))

        identity.update_device_time(datetime(2027, 1, 1, tzinfo=UTC))

        assert identity.rebooted is False


class TestUptime:
    """Tests for the live uptime, which is what detects a reboot."""

    def test_default_is_none(self) -> None:
        """A fresh identity carries no uptime."""

        assert ARDeviceIdentity().uptime is None

    def test_update_sets_uptime(self) -> None:
        """update_uptime stores the value."""

        identity = ARDeviceIdentity()

        identity.update_uptime(2131043)

        assert identity.uptime == 2131043

    @pytest.mark.parametrize(
        ("first", "second"),
        [(None, 100), (100, 100), (100, 200), (100, None)],
        ids=["first_read", "unchanged", "counting_up", "gone"],
    )
    def test_not_a_reboot(self, first: int | None, second: int | None) -> None:
        """Only a count that falls back says the device restarted."""

        identity = ARDeviceIdentity()
        identity.update_uptime(first)

        identity.update_uptime(second)

        assert identity.rebooted is False

    def test_falling_uptime_flags_reboot(self) -> None:
        """A count that drops is a boot in between; clearing resets it."""

        identity = ARDeviceIdentity()
        identity.update_uptime(2131043)

        identity.update_uptime(12)
        assert identity.rebooted is True

        identity.clear_rebooted()
        assert identity.rebooted is False


class TestTranslateOperationMode:
    """Tests for _translate_operation_mode."""

    @pytest.mark.parametrize(
        ("data", "expected"),
        [
            # No data -> unknown
            ({}, AROperationMode.UNKNOWN),
            # Plain sw_mode values
            ({ARNvramType.SW_MODE: 1}, AROperationMode.ROUTER),
            ({ARNvramType.SW_MODE: 2}, AROperationMode.REPEATER),
            ({ARNvramType.SW_MODE: 3}, AROperationMode.ACCESS_POINT),
            ({ARNvramType.SW_MODE: 4}, AROperationMode.MEDIA_BRIDGE),
            ({ARNvramType.SW_MODE: 99}, AROperationMode.UNKNOWN),
            # Proxy-STA repurposes the hardware
            (
                {ARNvramType.SW_MODE: 2, ARNvramType.WLC_PROXY_STA: 1},
                AROperationMode.MEDIA_BRIDGE,
            ),
            (
                {ARNvramType.SW_MODE: 3, ARNvramType.WLC_PROXY_STA: 1},
                AROperationMode.MEDIA_BRIDGE,
            ),
            (
                {ARNvramType.SW_MODE: 3, ARNvramType.WLC_PROXY_STA: 3},
                AROperationMode.MEDIA_BRIDGE,
            ),
            (
                {ARNvramType.SW_MODE: 3, ARNvramType.WLC_PROXY_STA: 2},
                AROperationMode.REPEATER,
            ),
            # psta=3 only applies to an AP base, not a repeater base
            (
                {ARNvramType.SW_MODE: 2, ARNvramType.WLC_PROXY_STA: 3},
                AROperationMode.REPEATER,
            ),
            # String values from the device are handled
            (
                {ARNvramType.SW_MODE: "3", ARNvramType.WLC_PROXY_STA: "2"},
                AROperationMode.REPEATER,
            ),
            # An AiMesh node runs as a repeater but re_mode overrides it
            (
                {
                    ARNvramType.SW_MODE: 2,
                    ARNvramType.RE_MODE: 1,
                },
                AROperationMode.AIMESH_NODE,
            ),
            (
                {
                    ARNvramType.SW_MODE: 3,
                    ARNvramType.WLC_PROXY_STA: 2,
                    ARNvramType.RE_MODE: 1,
                },
                AROperationMode.AIMESH_NODE,
            ),
            # re_mode 0 does not override
            (
                {ARNvramType.SW_MODE: 1, ARNvramType.RE_MODE: 0},
                AROperationMode.ROUTER,
            ),
        ],
    )
    def test_translate(
        self, data: dict[Any, Any], expected: AROperationMode
    ) -> None:
        """The raw sw_mode and wlc_psta resolve to the active mode."""

        assert _translate_operation_mode(data) == expected

    def test_default_is_unknown(self) -> None:
        """A fresh identity reports an unknown operation mode."""

        assert ARDeviceIdentity().operation_mode is AROperationMode.UNKNOWN

    def test_build_sets_operation_mode(self) -> None:
        """build() resolves the operation mode onto the identity."""

        identity = ARDeviceIdentity.build({ARNvramType.SW_MODE: 3})

        assert identity.operation_mode is AROperationMode.ACCESS_POINT


class TestUsername:
    """The login name injected into the identity after it is built."""

    def test_absent_by_default(self) -> None:
        """An identity built from device data knows no login name."""

        assert ARDeviceIdentity().username is None

    def test_updated(self) -> None:
        """The name is injected the way the boot time is."""

        identity = ARDeviceIdentity()
        identity.update_username(Username("fakeadmin"))

        assert identity.username == "fakeadmin"

    def test_cleared(self) -> None:
        """It can be taken away again."""

        identity = ARDeviceIdentity()
        identity.update_username(Username("fakeadmin"))
        identity.update_username(None)

        assert identity.username is None


class TestApi:
    """The API values injected into the identity after login."""

    def test_absent_by_default(self) -> None:
        """An identity built from device data knows no API values."""

        identity = ARDeviceIdentity()

        assert identity.api_level is None
        assert identity.httpd_version is None

    def test_updated(self) -> None:
        """Both values are injected together."""

        identity = ARDeviceIdentity()
        identity.update_api(23, 0)

        assert identity.api_level == 23
        assert identity.httpd_version == 0
