"""Tests for the network action module."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.const import AR_CALL_RUN_ACTION
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.network import legacy, sdn
from asusrouter.modules.network.action import ARNetworkAction, run_action
from asusrouter.modules.network.enums import ARNetworkBackend
from asusrouter.modules.network.handle import ARNetworkHandle
from asusrouter.modules.network.source import ARNetworkSourceUniversal
from asusrouter.modules.nvram import ARNvramType
from asusrouter.modules.service.action import ARServiceResult
from asusrouter.modules.wifi.source import ARWiFiSourceUniversal
from asusrouter.registry import ARCallableRegistry as ARCallReg
from tests.helpers import encode_nvram_list as _enc

_SDN_RL = _enc("<1>MAINFH>1>0>0>2<3>Customized>1>0>0>4")

_SDN_HANDLE = ARNetworkHandle(
    backend=ARNetworkBackend.SDN, sdn_idx=3, ap_prefix="apg", ap_idx=4
)
_LEGACY_HANDLE = ARNetworkHandle(
    backend=ARNetworkBackend.LEGACY, units=((0, 1),)
)
_LEGACY_REPLY = {
    "run_service": "restart_wireless;restart_firewall;restart_qos"
}
# The guest page order of the services
_HIDDEN_REPLY = {
    "run_service": "restart_wireless;restart_qos;restart_firewall"
}


class TestARNetworkAction:
    """Tests for ARNetworkAction."""

    def test_stores_handle_and_state(self) -> None:
        """The handle and desired state are stored as given."""

        action = ARNetworkAction(handle=_LEGACY_HANDLE, state=True)
        assert action.handle is _LEGACY_HANDLE
        assert action.state is True

    def test_equality_and_hash(self) -> None:
        """Actions are equal by handle and state."""

        base = ARNetworkAction(handle=_LEGACY_HANDLE, state=True)
        assert base == ARNetworkAction(handle=_LEGACY_HANDLE, state=True)
        assert hash(base) == hash(
            ARNetworkAction(handle=_LEGACY_HANDLE, state=True)
        )
        assert base != ARNetworkAction(handle=_LEGACY_HANDLE, state=False)
        assert base != ARNetworkAction(handle=_SDN_HANDLE, state=True)
        assert base != object()

    def test_registered(self) -> None:
        """The action resolves a run_action callable via the registry."""

        assert (
            ARCallReg.get_callable(
                ARNetworkAction(handle=_LEGACY_HANDLE, state=True),
                AR_CALL_RUN_ACTION,
            )
            is run_action
        )


class TestRunAction:
    """Tests for network run_action."""

    async def test_sdn_reads_then_pushes(self) -> None:
        """SDN fetches sdn_rl, then pushes the toggled list and apg enable."""

        fetch_data_callback = AsyncMock(
            return_value={ARNvramType.SDN_RL: _SDN_RL}
        )
        fetch_raw_callback = AsyncMock(return_value="NOT MODIFIED")
        action = ARNetworkAction(handle=_SDN_HANDLE, state=True)

        result = await run_action(
            AsyncMock(),
            action,
            fetch_data_callback=fetch_data_callback,
            fetch_raw_callback=fetch_raw_callback,
        )

        assert result.success is True
        # sdn_rl fetched via the data pipeline
        fetch_data_callback.assert_awaited_once_with(ARNvramType.SDN_RL)
        # request pushed via the raw callback
        push = fetch_raw_callback.await_args.kwargs
        assert push["endpoint"] is AREndpoint.PUSH_DATA
        assert (
            '"rc_service":"restart_wireless;restart_sdn 3"'
            in (push["request"])
        )
        assert '"apg4_enable":1' in push["request"]

    @pytest.mark.parametrize(
        "fetch_data_callback",
        [AsyncMock(return_value={}), None, AsyncMock(return_value=None)],
        ids=["missing_list", "no_data_callback", "non_dict_read"],
    )
    async def test_sdn_read_fails(self, fetch_data_callback: Any) -> None:
        """An unreadable sdn_rl fails without a push."""

        fetch_raw_callback = AsyncMock()
        result = await run_action(
            AsyncMock(),
            ARNetworkAction(handle=_SDN_HANDLE, state=True),
            fetch_data_callback=fetch_data_callback,
            fetch_raw_callback=fetch_raw_callback,
        )

        assert result == ARServiceResult(success=False)
        fetch_raw_callback.assert_not_awaited()

    async def test_sdn_deleted_profile_fails(self) -> None:
        """A profile gone from sdn_rl fails without a push."""

        handle = ARNetworkHandle(
            backend=ARNetworkBackend.SDN, sdn_idx=99, ap_prefix="apg", ap_idx=4
        )
        fetch_raw_callback = AsyncMock()
        result = await run_action(
            AsyncMock(),
            ARNetworkAction(handle=handle, state=True),
            fetch_data_callback=AsyncMock(
                return_value={ARNvramType.SDN_RL: _SDN_RL}
            ),
            fetch_raw_callback=fetch_raw_callback,
        )

        assert result == ARServiceResult(success=False)
        fetch_raw_callback.assert_not_awaited()

    async def test_legacy_pushes_via_callback(self) -> None:
        """Legacy builds its payload and pushes via the plain callback."""

        callback = AsyncMock(return_value=_LEGACY_REPLY)
        action = ARNetworkAction(handle=_LEGACY_HANDLE, state=True)

        result = await run_action(callback, action)

        assert result.success is True
        push = callback.await_args.kwargs
        assert push["endpoint"] is AREndpoint.PUSH_DATA
        assert '"wl0.1_bss_enabled":1' in push["request"]
        assert '"wl0.1_expire":0' in push["request"]


class TestRunActionExpire:
    """Cache invalidation after a network action."""

    @pytest.mark.parametrize(
        ("reply", "expected"),
        [
            (
                "NOT MODIFIED",
                [
                    ARNetworkSourceUniversal,
                    ARWiFiSourceUniversal,
                    *sdn.toggled_items(_SDN_HANDLE),
                ],
            ),
            (None, []),
        ],
        ids=["success", "failure"],
    )
    async def test_expire_sdn(
        self, reply: str | None, expected: list[Any]
    ) -> None:
        """Only a successful action expires the sources and their nvram."""

        expire = AsyncMock()
        await run_action(
            AsyncMock(),
            ARNetworkAction(handle=_SDN_HANDLE, state=True),
            fetch_data_callback=AsyncMock(
                return_value={ARNvramType.SDN_RL: _SDN_RL}
            ),
            fetch_raw_callback=AsyncMock(return_value=reply),
            expire_callback=expire,
        )

        assert [call.args[0] for call in expire.await_args_list] == expected

    async def test_expire_legacy(self) -> None:
        """A legacy toggle expires the sources and the bands' nvram."""

        expire = AsyncMock()
        await run_action(
            AsyncMock(return_value=_LEGACY_REPLY),
            ARNetworkAction(handle=_LEGACY_HANDLE, state=True),
            expire_callback=expire,
        )

        assert [call.args[0] for call in expire.await_args_list] == [
            ARNetworkSourceUniversal,
            ARWiFiSourceUniversal,
            *legacy.toggled_items(_LEGACY_HANDLE),
        ]


class TestHidden:
    """Hiding the SSID, alone and together with the state."""

    def test_equality_includes_hidden(self) -> None:
        """Actions differ by the hidden setting."""

        base = ARNetworkAction(handle=_LEGACY_HANDLE, hidden=True)
        assert base == ARNetworkAction(handle=_LEGACY_HANDLE, hidden=True)
        assert base != ARNetworkAction(handle=_LEGACY_HANDLE, hidden=False)
        assert base != ARNetworkAction(
            handle=_LEGACY_HANDLE, state=True, hidden=True
        )

    async def test_nothing_to_change_fails(self) -> None:
        """An action without settings fails without a push."""

        callback = AsyncMock()
        result = await run_action(
            callback, ARNetworkAction(handle=_LEGACY_HANDLE)
        )

        assert result == ARServiceResult(success=False)
        callback.assert_not_awaited()

    @pytest.mark.parametrize(("hidden", "expected"), [(True, 1), (False, 0)])
    async def test_legacy_guest(self, hidden: bool, expected: int) -> None:
        """A guest network writes closed and restarts as the guest page."""

        callback = AsyncMock(return_value=_HIDDEN_REPLY)
        result = await run_action(
            callback, ARNetworkAction(handle=_LEGACY_HANDLE, hidden=hidden)
        )

        assert result.success is True
        request = callback.await_args.kwargs["request"]
        assert f'"wl0.1_closed":{expected}' in request
        assert (
            '"rc_service":"restart_wireless;restart_qos;restart_firewall"'
            in request
        )
        assert "bss_enabled" not in request

    async def test_legacy_main(self) -> None:
        """A main network writes closed on every band, wireless only."""

        handle = ARNetworkHandle(
            backend=ARNetworkBackend.LEGACY, units=((0, None), (1, None))
        )
        callback = AsyncMock(return_value={"run_service": "restart_wireless"})
        await run_action(callback, ARNetworkAction(handle=handle, hidden=True))

        request = callback.await_args.kwargs["request"]
        assert '"wl0_closed":1' in request
        assert '"wl1_closed":1' in request
        assert '"rc_service":"restart_wireless"' in request

    async def test_sdn_needs_no_list(self) -> None:
        """An SDN profile writes hide_ssid without reading sdn_rl."""

        fetch_data_callback = AsyncMock()
        fetch_raw_callback = AsyncMock(return_value="NOT MODIFIED")
        result = await run_action(
            AsyncMock(),
            ARNetworkAction(handle=_SDN_HANDLE, hidden=True),
            fetch_data_callback=fetch_data_callback,
            fetch_raw_callback=fetch_raw_callback,
        )

        assert result.success is True
        fetch_data_callback.assert_not_awaited()
        request = fetch_raw_callback.await_args.kwargs["request"]
        assert '"apg4_hide_ssid":1' in request
        assert '"rc_service":"restart_wireless;restart_sdn 3"' in request
        assert "sdn_rl" not in request

    async def test_sdn_both_in_one_request(self) -> None:
        """State and hidden go in one request with shared services once."""

        fetch_raw_callback = AsyncMock(return_value="NOT MODIFIED")
        expire = AsyncMock()
        await run_action(
            AsyncMock(),
            ARNetworkAction(handle=_SDN_HANDLE, state=False, hidden=True),
            fetch_data_callback=AsyncMock(
                return_value={ARNvramType.SDN_RL: _SDN_RL}
            ),
            fetch_raw_callback=fetch_raw_callback,
            expire_callback=expire,
        )

        fetch_raw_callback.assert_awaited_once()
        request = fetch_raw_callback.await_args.kwargs["request"]
        assert '"apg4_enable":0' in request
        assert '"apg4_hide_ssid":1' in request
        assert '"rc_service":"restart_wireless;restart_sdn 3"' in request
        assert [call.args[0] for call in expire.await_args_list] == [
            ARNetworkSourceUniversal,
            ARWiFiSourceUniversal,
            *sdn.toggled_items(_SDN_HANDLE),
            *sdn.hidden_items(_SDN_HANDLE),
        ]

    async def test_legacy_both_merges_services(self) -> None:
        """Guest state and hidden merge their services without repeats."""

        callback = AsyncMock(return_value=_LEGACY_REPLY)
        await run_action(
            callback,
            ARNetworkAction(handle=_LEGACY_HANDLE, state=True, hidden=False),
        )

        request = callback.await_args.kwargs["request"]
        assert '"wl0.1_bss_enabled":1' in request
        assert '"wl0.1_closed":0' in request
        assert (
            '"rc_service":"restart_wireless;restart_firewall;restart_qos"'
            in request
        )

    async def test_expire_hidden_only(self) -> None:
        """Hiding alone keeps the wifi source and expires its own items."""

        expire = AsyncMock()
        await run_action(
            AsyncMock(return_value=_HIDDEN_REPLY),
            ARNetworkAction(handle=_LEGACY_HANDLE, hidden=True),
            expire_callback=expire,
        )

        assert [call.args[0] for call in expire.await_args_list] == [
            ARNetworkSourceUniversal,
            *legacy.hidden_items(_LEGACY_HANDLE),
        ]
