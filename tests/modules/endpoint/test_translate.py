"""Tests for asusrouter.modules.endpoint.translate."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.endpoint.translate import read_wan_lan_status


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (
            'get_wan_lan_status = {"portSpeed": {"WAN 0": "G"}};',
            {"portSpeed": {"WAN 0": "G"}},
        ),
        ("get_wan_lan_status = {};", {}),
        ('get_wan_lan_status = {"a": "b;c"};\n', {"a": "b;c"}),
        ("", {}),
    ],
    ids=["with_data", "empty_object", "inner_semicolon", "blank"],
)
def test_read_wan_lan_status(content: str, expected: dict[str, Any]) -> None:
    """read_wan_lan_status strips the JS prefix and parses the JSON."""

    assert read_wan_lan_status(content) == expected
