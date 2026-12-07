"""Tests for the asusrouter module / Part 3 / Data state."""

import asyncio
import contextlib
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

import pytest

from asusrouter.asusrouter import AsusRouter, _resolve_alias
from asusrouter.error import AsusRouterConnectionError
from asusrouter.modules.data import AsusData, AsusDataState
from asusrouter.modules.data_finder import ASUSDATA_MAP
from asusrouter.modules.endpoint import Endpoint

from .test_asusrouter_00_common import get_asusrouter_instance

# Data returned by one request for CPU and its aliases
FETCHED = {
    AsusData.CPU: {"total": {"usage": 1.0}},
    AsusData.NETWORK: {"wan": {"rx": 1}},
    AsusData.RAM: {"usage": 2.0},
}


def make_router(load: AsyncMock) -> AsusRouter:
    """Get a router with the fetch path mocked."""

    router = get_asusrouter_instance()
    router._identity = Mock(endpoints={}, services=[])
    router.async_api_load = load  # type: ignore[method-assign]
    router._check_prerequisites = AsyncMock()  # type: ignore[method-assign]
    router._check_flags = AsyncMock()  # type: ignore[method-assign]
    router._check_postrequisites = AsyncMock()  # type: ignore[method-assign]
    return router


async def slow_load(*args: Any) -> dict[str, Any]:
    """Return after giving other tasks a chance to run."""

    await asyncio.sleep(0.01)
    return {}


def test_data_state_events_not_shared() -> None:
    """Test that each data state has its own event."""

    first = AsusDataState()
    second = AsusDataState()

    first.start()
    second.stop()

    assert first.inactive_event is not second.inactive_event
    assert not first.inactive_event.is_set()


@pytest.mark.parametrize(
    ("datatype", "expected"),
    [
        (AsusData.CPU, AsusData.CPU),
        (AsusData.NETWORK, AsusData.CPU),
        (AsusData.RAM, AsusData.CPU),
        (AsusData.WAN, AsusData.WAN),
    ],
)
def test_resolve_alias(datatype: AsusData, expected: AsusData) -> None:
    """Test resolving a datatype alias."""

    assert _resolve_alias(datatype) == expected


@patch("asusrouter.asusrouter.process", return_value=dict(FETCHED))
@pytest.mark.asyncio
async def test_async_get_data_aliases_share_request(
    mock_process: Mock,
) -> None:
    """Test that parallel alias calls send one request."""

    load = AsyncMock(side_effect=slow_load)
    router = make_router(load)

    results = await asyncio.gather(
        router.async_get_data(AsusData.CPU),
        router.async_get_data(AsusData.RAM),
        router.async_get_data(AsusData.NETWORK),
    )

    load.assert_awaited_once()
    assert results == [
        FETCHED[AsusData.CPU],
        FETCHED[AsusData.RAM],
        FETCHED[AsusData.NETWORK],
    ]
    assert not router._state[AsusData.CPU].active


@patch("asusrouter.asusrouter.process", return_value=dict(FETCHED))
@pytest.mark.asyncio
async def test_async_get_data_alias_uses_cache(mock_process: Mock) -> None:
    """Test that an alias uses the data cached by its target."""

    load = AsyncMock(return_value={})
    router = make_router(load)

    await router.async_get_data(AsusData.CPU)
    result = await router.async_get_data(AsusData.RAM)

    load.assert_awaited_once()
    assert result == FETCHED[AsusData.RAM]


@pytest.mark.parametrize(
    "error",
    [
        AsusRouterConnectionError("test"),
        asyncio.CancelledError(),
        ValueError("test"),
    ],
)
@pytest.mark.asyncio
async def test_async_get_data_state_stopped_on_error(
    error: BaseException,
) -> None:
    """Test that the state is not left active when fetching fails."""

    load = AsyncMock(side_effect=error)
    router = make_router(load)

    with contextlib.suppress(asyncio.CancelledError, ValueError):
        await router.async_get_data(AsusData.WAN)

    assert not router._state[AsusData.WAN].active
    assert router._state[AsusData.WAN].inactive_event.is_set()


@pytest.mark.parametrize(
    "fetched",
    [
        # No data finder
        None,
        # Fetched, but without the requested datatype
        {AsusData.CPU: {}},
    ],
)
@pytest.mark.asyncio
async def test_async_get_data_state_stopped_without_data(
    fetched: dict[AsusData, Any] | None,
) -> None:
    """Test that the state is not left active when no data is found."""

    router = make_router(AsyncMock(return_value={}))
    if fetched is None:
        router._where_to_get_data = Mock(  # type: ignore[method-assign]
            return_value=None
        )

    with patch("asusrouter.asusrouter.process", return_value=fetched or {}):
        await router.async_get_data(AsusData.WAN)

    assert not router._state[AsusData.WAN].active


def test_where_to_get_data_keeps_map() -> None:
    """Test that unavailable endpoints are skipped without changing the map."""

    data_map = ASUSDATA_MAP[AsusData.CLIENTS]
    endpoints = list(data_map.endpoint)  # type: ignore[union-attr]
    router = get_asusrouter_instance()
    router._identity = Mock(
        endpoints={Endpoint.ONBOARDING: False, Endpoint.UPDATE_CLIENTS: True}
    )

    finder = router._where_to_get_data(AsusData.CLIENTS)

    assert finder is not None
    assert finder.endpoint == [Endpoint.UPDATE_CLIENTS]
    assert data_map.endpoint == endpoints  # type: ignore[union-attr]
