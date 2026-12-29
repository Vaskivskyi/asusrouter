"""Tests for the export tools."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import Enum, IntEnum, StrEnum
import json
from typing import Any

import pytest

from asusrouter.tools.export import (
    _plain_enum,
    _plain_items,
    _plain_scalar,
    _plain_sensitive,
    to_json,
    to_plain,
)
from asusrouter.tools.identifiers import MacAddress, Password, Ssid
from asusrouter.tools.security import REDACTED_STR, ARSecurityLevel, Sensitive
from tests.tools.security import MAC, PASSWORD, SSID


class _Color(Enum):
    """Plain enum."""

    DARK_RED = 1


class _Level(IntEnum):
    """Number enum."""

    HIGH = 5


class _Mode(StrEnum):
    """String enum."""

    AUTO = "auto_mode"


@dataclass(frozen=True, slots=True)
class _Item:
    """Nested dataclass."""

    mac: MacAddress
    mode: _Mode


class TestPlainEnum:
    """Tests for `_plain_enum`."""

    @pytest.mark.parametrize(
        ("member", "expected"),
        [
            (_Mode.AUTO, "auto_mode"),
            (_Level.HIGH, "high"),
            (_Color.DARK_RED, "dark_red"),
        ],
    )
    def test_member(self, member: Enum, expected: str) -> None:
        """String members give the value, others the name."""

        assert _plain_enum(member) == expected


class TestPlainItems:
    """Tests for `_plain_items`."""

    def test_dataclass(self) -> None:
        """A dataclass converts to a dict of its fields."""

        mac = MacAddress(MAC)
        assert _plain_items(
            _Item(mac=mac, mode=_Mode.AUTO), ARSecurityLevel.SANITIZED
        ) == {"mac": str(mac.mask()), "mode": "auto_mode"}

    def test_dict(self) -> None:
        """Dict keys convert and become strings."""

        assert _plain_items(
            {_Level.HIGH: 2, 3: 4}, ARSecurityLevel.SANITIZED
        ) == {"high": 2, "3": 4}

    def test_sequence(self) -> None:
        """Tuples convert to lists."""

        assert _plain_items((_Mode.AUTO,), ARSecurityLevel.SANITIZED) == [
            "auto_mode"
        ]

    def test_set(self) -> None:
        """Sets convert to sorted lists."""

        assert _plain_items({"b", "a"}, ARSecurityLevel.SANITIZED) == [
            "a",
            "b",
        ]


class TestPlainScalar:
    """Tests for `_plain_scalar`."""

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (None, None),
            (True, True),
            (3, 3),
            (1.5, 1.5),
            ("text", "text"),
            (
                datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
                "2026-01-02T03:04:05+00:00",
            ),
            (date(2026, 1, 2), "2026-01-02"),
            (time(3, 4, 5), "03:04:05"),
            (timedelta(minutes=1, seconds=30), 90.0),
            (b"raw", "b'raw'"),
        ],
    )
    def test_value(self, value: Any, expected: Any) -> None:
        """Scalars convert to JSON types, the rest to strings."""

        assert _plain_scalar(value) == expected


class TestPlainSensitive:
    """Tests for `_plain_sensitive`."""

    def test_masked(self) -> None:
        """A maskable value is masked by default level."""

        mac = MacAddress(MAC)
        assert _plain_sensitive(mac, ARSecurityLevel.SANITIZED) == str(
            mac.mask()
        )

    def test_redacted(self) -> None:
        """A value that cannot be masked is redacted."""

        assert (
            _plain_sensitive(Ssid(SSID), ARSecurityLevel.STRICT)
            == REDACTED_STR
        )

    def test_revealed(self) -> None:
        """A revealed value gives its raw string."""

        assert _plain_sensitive(
            MacAddress(MAC), ARSecurityLevel.REASONABLE
        ) == str(MacAddress(MAC))

    def test_revealed_password(self) -> None:
        """A revealed password gives its raw value."""

        assert (
            _plain_sensitive(Password(PASSWORD), ARSecurityLevel.UNSAFE)
            == PASSWORD
        )

    def test_revealed_wrapper(self) -> None:
        """A revealed wrapper converts its content."""

        value = Sensitive({_Mode.AUTO: 1}, ARSecurityLevel.REASONABLE)
        assert _plain_sensitive(value, ARSecurityLevel.REASONABLE) == {
            "auto_mode": 1
        }


class TestToJson:
    """Tests for `to_json`."""

    def test_dumps(self) -> None:
        """The plain data is dumped with the given arguments."""

        text = to_json({_Level.HIGH: [_Mode.AUTO]}, indent=2)
        assert json.loads(text) == {"high": ["auto_mode"]}
        assert "\n" in text

    def test_level(self) -> None:
        """The security level reaches the conversion."""

        assert to_json(
            Password(PASSWORD), level=ARSecurityLevel.UNSAFE
        ) == json.dumps(PASSWORD)


class TestToPlain:
    """Tests for `to_plain`."""

    def test_dataclass(self) -> None:
        """A dataclass converts to a dict of its fields."""

        mac = MacAddress(MAC)
        assert to_plain(_Item(mac=mac, mode=_Mode.AUTO)) == {
            "mac": str(mac.mask()),
            "mode": "auto_mode",
        }

    def test_dataclass_type(self) -> None:
        """A dataclass type is not an instance."""

        assert to_plain(_Item) == str(_Item)

    def test_dict_keys(self) -> None:
        """Dict keys convert and become strings."""

        mac = MacAddress(MAC)
        assert to_plain({mac: 1, _Level.HIGH: 2, 3: 4}) == {
            str(mac.mask()): 1,
            "high": 2,
            "3": 4,
        }

    def test_level(self) -> None:
        """The security level reaches nested values."""

        mac = MacAddress(MAC)
        assert to_plain([mac], level=ARSecurityLevel.REASONABLE) == [str(mac)]

    def test_sequences(self) -> None:
        """Lists and tuples convert to lists."""

        assert to_plain((_Mode.AUTO, [_Level.HIGH])) == [
            "auto_mode",
            ["high"],
        ]

    def test_sets(self) -> None:
        """Sets convert to sorted lists."""

        assert to_plain({"b", "a"}) == ["a", "b"]
        assert to_plain(frozenset({2, 1})) == [1, 2]

    def test_serializable(self) -> None:
        """The result always dumps to JSON."""

        data = {
            MacAddress(MAC): _Item(mac=MacAddress(MAC), mode=_Mode.AUTO),
            "when": timedelta(seconds=1),
            "tags": {_Level.HIGH},
        }
        json.dumps(to_plain(data))
