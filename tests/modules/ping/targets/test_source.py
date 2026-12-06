"""Tests for the ping targets source."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from asusrouter.modules.ping.targets import (
    ARPingTargetsSource,
    ARPingTargetsSourceUniversal,
    fetch_state,
    translate_state,
)
from asusrouter.modules.ping.targets.source import (
    encode_targets,
    parse_targets,
    valid_target_name,
)
from asusrouter.registry import ARCallableRegistry as ARCallReg
from tests.modules.ping.targets import RAW, list_callback, target


class TestEncodeTargets:
    """Tests for encode_targets."""

    def test_roundtrip(self) -> None:
        """Encoding parsed targets reproduces the raw value."""

        assert encode_targets(parse_targets(RAW)) == RAW

    def test_empty(self) -> None:
        """No targets encode to an empty string."""

        assert encode_targets([]) == ""


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Cloudflare", True),
        ("", True),
        ("a<b", False),
        ("a>b", False),
    ],
)
def test_valid_target_name(name: str, expected: bool) -> None:
    """Names carrying a delimiter do not survive the encoding."""

    assert valid_target_name(name) is expected


class TestParseTargets:
    """Tests for parse_targets."""

    def test_parses_entries(self) -> None:
        """A raw value parses into ordered targets."""

        assert parse_targets(RAW) == [
            target("Cloudflare", "1.1.1.1"),
            target("Cloudflare", "1.0.0.1"),
            target("Google", "8.8.8.8"),
        ]

    def test_decodes_html_entities(self) -> None:
        """A value fetched HTML-entity encoded parses correctly."""

        encoded = "&#60Cloudflare&#621.1.1.1&#60Google&#628.8.8.8"
        assert parse_targets(encoded) == [
            target("Cloudflare", "1.1.1.1"),
            target("Google", "8.8.8.8"),
        ]

    def test_empty(self) -> None:
        """An empty value parses to no targets."""

        assert parse_targets("") == []

    def test_skips_malformed(self) -> None:
        """Entries without a valid IP are skipped."""

        assert parse_targets("<NoIp><Bad>not-an-ip<Ok>1.1.1.1") == [
            target("Ok", "1.1.1.1")
        ]


class TestSource:
    """Tests for the targets source."""

    def test_equal_by_type(self) -> None:
        """Sources are equal by exact type."""

        assert ARPingTargetsSource() == ARPingTargetsSourceUniversal

    def test_registered(self) -> None:
        """The source resolves to the module fetch_state callable."""

        assert (
            ARCallReg.get_callable(ARPingTargetsSourceUniversal, "fetch_state")
            is fetch_state
        )


class TestGetState:
    """Tests for fetch_state."""

    async def test_no_data_callback(self) -> None:
        """Without a data callback nothing is fetched."""

        assert (
            await fetch_state(AsyncMock(), ARPingTargetsSourceUniversal) == {}
        )

    async def test_returns_raw(self) -> None:
        """The raw dns_ping_list value is returned."""

        result = await fetch_state(
            AsyncMock(),
            ARPingTargetsSourceUniversal,
            fetch_data_callback=list_callback(RAW),
        )
        assert result == RAW

    async def test_non_dict_values(self) -> None:
        """A non-dict nvram reply yields no data."""

        result = await fetch_state(
            AsyncMock(),
            ARPingTargetsSourceUniversal,
            fetch_data_callback=AsyncMock(return_value=None),
        )
        assert result == {}


class TestTranslateState:
    """Tests for translate_state."""

    def test_parses_string(self) -> None:
        """A raw string translates into targets."""

        assert translate_state(RAW) == parse_targets(RAW)

    def test_non_string(self) -> None:
        """A non-string yields an empty list."""

        assert translate_state(None) == []
