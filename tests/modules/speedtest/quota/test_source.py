"""Tests for the speedtest quota source."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.endpoint.hooks import ARHook
from asusrouter.modules.speedtest import ARSpeedTestQuota
from asusrouter.modules.speedtest.quota import (
    ARSpeedTestQuotaSource,
    ARSpeedTestQuotaSourceUniversal,
    async_read_quota,
    fetch_state,
    translate_state,
)
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.registry import ARCallableRegistry as ARCallReg
from tests.helpers import make_identity

_HOOK = ARHook.OOKLA_SPEEDTEST_QUOTA.value
_QUOTA = {"remaining_cnt": 2, "reset_remaining": 3600}


def _identity(*, speedtest: bool = True) -> ARDeviceIdentity:
    """Build an identity with the SpeedTest support flag set."""

    return make_identity(support={ARSupportType.SPEEDTEST: speedtest})


class TestSource:
    """Tests for the quota source."""

    def test_equal_by_type(self) -> None:
        """Sources are equal by exact type."""

        assert ARSpeedTestQuotaSource() == ARSpeedTestQuotaSourceUniversal

    def test_registered(self) -> None:
        """The source resolves to the module callables."""

        source = ARSpeedTestQuotaSourceUniversal
        assert ARCallReg.get_callable(source, "fetch_state") is fetch_state
        assert (
            ARCallReg.get_callable(source, "translate_state")
            is translate_state
        )


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ({_HOOK: _QUOTA}, ARSpeedTestQuota(remaining=2, reset_in=3600)),
        ({}, ARSpeedTestQuota()),
        (None, ARSpeedTestQuota()),
    ],
)
async def test_async_read_quota(
    reply: dict | None, expected: ARSpeedTestQuota
) -> None:
    """The quota is read, empty on a firmware without it."""

    assert await async_read_quota(AsyncMock(return_value=reply)) == expected


class TestFetchState:
    """Tests for fetch_state."""

    @pytest.mark.parametrize(
        ("reply", "expected"), [({_HOOK: _QUOTA}, _QUOTA), (None, {})]
    )
    async def test_reads_hook(
        self, reply: dict | None, expected: dict
    ) -> None:
        """The raw quota is read from the hook."""

        callback = AsyncMock(return_value=reply)
        result = await fetch_state(
            callback, ARSpeedTestQuotaSourceUniversal, identity=_identity()
        )

        assert result == expected
        call = callback.await_args.kwargs
        assert call["endpoint"] == AREndpoint.FETCH_DATA
        assert _HOOK in call["request"]

    async def test_unsupported_skips_fetch(self) -> None:
        """Without SpeedTest support nothing is fetched."""

        callback = AsyncMock()
        result = await fetch_state(
            callback,
            ARSpeedTestQuotaSourceUniversal,
            identity=_identity(speedtest=False),
        )

        assert result == {}
        callback.assert_not_awaited()


def test_translate_state() -> None:
    """The raw quota is translated."""

    assert translate_state(_QUOTA) == ARSpeedTestQuota(
        remaining=2, reset_in=3600
    )
