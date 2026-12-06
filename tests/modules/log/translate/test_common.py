"""Tests for the shared log translation regex fragments."""

from __future__ import annotations

import re
from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.common import (
    CLIENT_CONVERT,
    MAC_PATTERN,
    RADIO_CONVERT,
    RADIO_PATTERN,
    WL_PATTERN,
)
from asusrouter.tools.identifiers import MacAddress, WiFiInterface


class TestMacPattern:
    """The MAC address fragment."""

    @pytest.mark.parametrize(
        "value",
        [
            "00:11:22:33:44:55",
            # The firmware prints octets unpadded
            "0:1a:2b:3c:4d:5e",
            "AA:bb:CC:dd:EE:ff",
        ],
    )
    def test_matches(self, value: str) -> None:
        """A MAC as the firmware prints it matches in full."""

        assert re.fullmatch(MAC_PATTERN, value) is not None

    @pytest.mark.parametrize("value", ["zz:zz:zz:zz:zz:zz", "not-a-mac", ""])
    def test_rejects(self, value: str) -> None:
        """Non-hex text does not match."""

        assert re.fullmatch(MAC_PATTERN, value) is None

    def test_carries_no_group(self) -> None:
        """The fragment is unnamed, so callers name the group themselves."""

        assert re.compile(MAC_PATTERN).groupindex == {}


class TestWlPattern:
    """The `wl<unit>[.<subunit>]` fragment."""

    @pytest.mark.parametrize(
        ("value", "expected"),
        [("wl0", "wl0"), ("wl1.1", "wl1.1"), ("wl2.10", "wl2.10")],
    )
    def test_reads_wl_id(self, value: str, expected: str) -> None:
        """A radio token is captured as `wl_id`."""

        match = re.fullmatch(WL_PATTERN, value)

        assert match is not None
        assert match.group("wl_id") == expected

    @pytest.mark.parametrize("value", ["eth5", "wlan0", "wl"])
    def test_rejects(self, value: str) -> None:
        """Anything but `wl` followed by digits and dots does not match."""

        assert re.fullmatch(WL_PATTERN, value) is None


class TestRadioPattern:
    """The either-way radio fragment."""

    def test_reads_wl_id(self) -> None:
        """A `wl` token fills `wl_id` and leaves `interface` empty."""

        match = re.fullmatch(RADIO_PATTERN, "wl1.1")

        assert match is not None
        assert match.groupdict() == {"wl_id": "wl1.1", "interface": None}

    def test_reads_interface(self) -> None:
        """An `eth` token fills `interface` and leaves `wl_id` empty."""

        match = re.fullmatch(RADIO_PATTERN, "eth5")

        assert match is not None
        assert match.groupdict() == {"wl_id": None, "interface": "eth5"}

    @pytest.mark.parametrize("value", ["br0", "eth", "vlan1"])
    def test_rejects(self, value: str) -> None:
        """Other interface names match neither alternative."""

        assert re.fullmatch(RADIO_PATTERN, value) is None

    def test_groups_are_named_after_keys(self) -> None:
        """Both alternatives name the event key they fill."""

        assert set(re.compile(RADIO_PATTERN).groupindex) == {
            "wl_id",
            "interface",
        }


@pytest.mark.parametrize(
    ("table", "key", "raw", "expected"),
    [
        pytest.param(
            CLIENT_CONVERT,
            AREventKey.CLIENT_MAC,
            "00:1a:2b:3c:4d:5e",
            MacAddress("00:1a:2b:3c:4d:5e"),
            id="client",
        ),
        pytest.param(
            RADIO_CONVERT,
            AREventKey.WL_ID,
            "wl1.1",
            WiFiInterface.from_value_safe("wl1.1"),
            id="radio",
        ),
    ],
)
def test_convert_tables(
    table: dict[AREventKey, Any], key: AREventKey, raw: str, expected: Any
) -> None:
    """Each table converts exactly the field its fragment reads."""

    assert list(table) == [key]
    assert table[key](raw) == expected
