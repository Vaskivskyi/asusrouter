"""Tests for the update clients endpoint module."""

from typing import Any

import pytest

from asusrouter.modules.data import AsusData
from asusrouter.modules.endpoint.update_clients import (
    is_hook_stub,
    process_hook,
    read,
)

MAC_LIVE = "00:00:00:00:00:01"
MAC_HISTORIC = "00:00:00:00:00:02"

# Page of newer FW, loading the client list via hook
STUB = (
    "originDataTmp = originData;\n"
    "originData = {\n"
    'fromNetworkmapd : [httpApi.hookGet("get_clientlist")],\n'
    'nmpClient : [httpApi.hookGet("get_clientlist_from_json_database")],\n'
    "}\n"
    "networkmap_fullscan = '2';\n"
)


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (STUB, True),
        ("originData = {fromNetworkmapd : [{}]}", False),
        ("", False),
        (None, False),
    ],
)
def test_is_hook_stub(content: Any, expected: bool) -> None:
    """Test detecting a page without data."""

    assert is_hook_stub(content) is expected


def test_read_hook_stub(caplog: pytest.LogCaptureFixture) -> None:
    """Test that a page without data is read quietly."""

    assert read(STUB) == {}
    assert "Unable to decode json" not in caplog.text


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (
            {
                "get_clientlist": {
                    MAC_LIVE: {"name": "live"},
                    "maclist": [MAC_LIVE],
                },
                "get_clientlist_from_json_database": {
                    MAC_HISTORIC: {"name": "historic"},
                },
            },
            {MAC_LIVE: {"name": "live"}, MAC_HISTORIC: {"name": "historic"}},
        ),
        # Missing or broken parts
        (
            {"get_clientlist": {MAC_LIVE: {"name": "live"}}},
            {MAC_LIVE: {"name": "live"}},
        ),
        ({"get_clientlist": "", "get_clientlist_from_json_database": []}, {}),
    ],
)
def test_process_hook(data: dict[str, Any], expected: dict[str, Any]) -> None:
    """Test processing the client list received via hook."""

    assert process_hook(data) == {AsusData.CLIENTS: expected}
