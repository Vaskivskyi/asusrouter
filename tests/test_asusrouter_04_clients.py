"""Tests for the asusrouter module / Part 4 / Clients via hook."""

from collections.abc import Iterator
from unittest.mock import AsyncMock, Mock, patch

import pytest

from asusrouter.modules.data import AsusData
from asusrouter.modules.data_finder import (
    ASUSDATA_MAP,
    AsusDataFinder,
    AsusDataMerge,
)
from asusrouter.modules.endpoint import Endpoint
from asusrouter.modules.firmware import Firmware
from asusrouter.modules.identity import AsusDevice

from .test_asusrouter_00_common import get_asusrouter_instance


@pytest.fixture
def keep_data_map() -> Iterator[None]:
    """Restore the shared data map after the test."""

    saved = dict(ASUSDATA_MAP)
    yield
    ASUSDATA_MAP.clear()
    ASUSDATA_MAP.update(saved)


@pytest.mark.parametrize("client_list_hook", [True, False])
@pytest.mark.asyncio
@pytest.mark.usefixtures("keep_data_map")
async def test_async_get_identity_client_list_hook(
    client_list_hook: bool,
) -> None:
    """Test that clients are fetched via hook when the page has no data."""

    identity = AsusDevice(
        firmware=Firmware(major="3.0.0.6", minor=102, build=40717),
        dsl=True,
        ookla=True,
        client_list_hook=client_list_hook,
    )
    router = get_asusrouter_instance()

    with patch(
        "asusrouter.asusrouter.collect_identity",
        AsyncMock(return_value=identity),
    ):
        await router.async_get_identity()

    finder = ASUSDATA_MAP[AsusData.CLIENTS]
    assert isinstance(finder, AsusDataFinder)
    assert (Endpoint.HOOK in finder.endpoint) is client_list_hook


@pytest.mark.asyncio
async def test_async_get_data_request_to_hook_only() -> None:
    """Test that the hook request is not sent to other endpoints."""

    router = get_asusrouter_instance()
    router._identity = Mock(endpoints={}, services=[])
    router._where_to_get_data = Mock(  # type: ignore[method-assign]
        return_value=AsusDataFinder(
            [Endpoint.ONBOARDING, Endpoint.HOOK],
            AsusDataMerge.ALL,
            request=[("get_clientlist", "")],
        )
    )
    router.async_api_load = AsyncMock(return_value={})  # type: ignore[method-assign]
    router._check_prerequisites = AsyncMock()  # type: ignore[method-assign]
    router._check_flags = AsyncMock()  # type: ignore[method-assign]
    router._check_postrequisites = AsyncMock()  # type: ignore[method-assign]

    with patch("asusrouter.asusrouter.process", return_value={}):
        await router.async_get_data(AsusData.CLIENTS)

    assert [call.args for call in router.async_api_load.await_args_list] == [
        (Endpoint.ONBOARDING, ""),
        (Endpoint.HOOK, "hook=get_clientlist()"),
    ]
