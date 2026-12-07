"""Tests for the identity module."""

from http import HTTPStatus
from typing import Any

import pytest

from asusrouter.modules.endpoint import Endpoint, EndpointType
from asusrouter.modules.identity import _check_endpoints

STUB = 'originData = {fromNetworkmapd : [httpApi.hookGet("get_clientlist")]}'


@pytest.mark.parametrize(
    ("content", "client_list_hook"),
    [
        (STUB, True),
        ("originData = {fromNetworkmapd : [{}]}", False),
    ],
)
@pytest.mark.asyncio
async def test_check_endpoints_client_list_hook(
    content: str, client_list_hook: bool
) -> None:
    """Test detecting the client list loaded via hook."""

    async def api_query(endpoint: EndpointType) -> tuple[int, dict, Any]:
        if endpoint == Endpoint.UPDATE_CLIENTS:
            return (HTTPStatus.OK, {}, content)
        return (HTTPStatus.OK, {}, "<html></html>")

    endpoints, _, result = await _check_endpoints(api_query)

    assert result is client_list_hook
    assert endpoints[Endpoint.UPDATE_CLIENTS] is not client_list_hook
