"""Tests for the Aura action."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.modules.aura import legacy
from asusrouter.modules.aura.action import (
    ARAuraAction,
    _resolve_scheme,
    run_action,
)
from asusrouter.modules.aura.enums import (
    ARAuraCapability,
    ARAuraField,
    ARAuraScheme,
)
from asusrouter.modules.aura.ledg import REQUEST as AURA_REQUEST
from asusrouter.modules.aura.source import ARAuraSourceUniversal
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.nvram import ARNvramType
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.tools.color import Color
from tests.helpers import make_identity


def _identity(*, aura: bool = True) -> ARDeviceIdentity:
    """Build a fake identity exposing an Aura support map."""

    return make_identity(support={ARSupportType.AURA: aura})


# Default identity for an Aura-capable device
_ID = _identity()

# `set_ledg.cgi` reply when the request was applied
_OK = '{"statusCode":"200"}'


def _fetch(aura: dict[ARAuraField, Any]) -> AsyncMock:
    """Mock fetch_data_callback returning the source-keyed fetch result."""

    return AsyncMock(return_value={ARAuraSourceUniversal: aura})


def _query(callback: AsyncMock) -> str:
    """Return the request string from the last SET_AURA call."""

    return callback.await_args.kwargs["request"]


class TestResolveScheme:
    """Tests for _resolve_scheme."""

    def test_explicit(self) -> None:
        """An explicit scheme is used directly."""

        action = ARAuraAction(scheme=ARAuraScheme.BREATHING)
        assert _resolve_scheme(action, {}) is ARAuraScheme.BREATHING

    def test_none_uses_current(self) -> None:
        """No scheme falls back to the current one."""

        action = ARAuraAction()
        current = {ARAuraField.SCHEME: ARAuraScheme.MARQUEE}
        assert _resolve_scheme(action, current) is ARAuraScheme.MARQUEE

    def test_on_uses_previous(self) -> None:
        """ON restores the previous scheme."""

        action = ARAuraAction(scheme=ARAuraScheme.ON)
        current = {ARAuraField.SCHEME_PREV: ARAuraScheme.GRADIENT}
        assert _resolve_scheme(action, current) is ARAuraScheme.GRADIENT

    def test_off(self) -> None:
        """OFF stays OFF."""

        action = ARAuraAction(scheme=ARAuraScheme.OFF)
        assert _resolve_scheme(action, {}) is ARAuraScheme.OFF

    @pytest.mark.parametrize(
        "night_mode", [True, False, None], ids=["night", "day", "none"]
    )
    def test_none_keeps_off(self, night_mode: bool | None) -> None:
        """An action without a scheme leaves an off light off."""

        action = ARAuraAction(night_mode=night_mode)
        current = {ARAuraField.SCHEME: ARAuraScheme.OFF}
        assert _resolve_scheme(action, current) is ARAuraScheme.OFF

    @pytest.mark.parametrize(
        "previous", [ARAuraScheme.CUSTOM, ARAuraScheme.BLINKING]
    )
    def test_on_read_only_previous_falls_back_to_static(
        self, previous: ARAuraScheme
    ) -> None:
        """Turning on never restores a read-only scheme."""

        action = ARAuraAction(scheme=ARAuraScheme.ON)
        current = {ARAuraField.SCHEME_PREV: previous}
        assert _resolve_scheme(action, current) is ARAuraScheme.STATIC

    def test_unknown_falls_back_to_static(self) -> None:
        """An unresolved scheme falls back to static."""

        action = ARAuraAction()
        current = {ARAuraField.SCHEME: ARAuraScheme.UNKNOWN}
        assert _resolve_scheme(action, current) is ARAuraScheme.STATIC


class TestRunActionScheme:
    """Tests for scheme and night-mode changes."""

    async def test_scheme_only(self) -> None:
        """A scheme change posts just the scheme."""

        callback = AsyncMock(return_value=_OK)
        get_data = _fetch({})
        action = ARAuraAction(scheme=ARAuraScheme.STATIC)

        result = await run_action(
            callback, action, fetch_data_callback=get_data, identity=_ID
        )

        assert result.success is True
        assert callback.await_args.kwargs["endpoint"] is AREndpoint.SET_AURA
        assert "ledg_scheme=2" in _query(callback)
        assert "ledg_rgb" not in _query(callback)

    @pytest.mark.parametrize(
        ("current", "night_mode", "fragment", "sent"),
        [
            pytest.param(
                {ARAuraField.NIGHT_MODE: False},
                True,
                "ledg_night_mode=1",
                True,
                id="on",
            ),
            pytest.param(
                {ARAuraField.NIGHT_MODE: True},
                False,
                "ledg_night_mode=0",
                True,
                id="off",
            ),
            pytest.param(
                {ARAuraField.NIGHT_MODE: True},
                None,
                "ledg_night_mode",
                False,
                id="unchanged",
            ),
            pytest.param(
                {},
                True,
                "ledg_night_mode",
                False,
                id="unsupported",
            ),
        ],
    )
    async def test_night_mode(
        self,
        current: dict[ARAuraField, Any],
        night_mode: bool | None,
        fragment: str,
        sent: bool,
    ) -> None:
        """night_mode is sent only when requested and supported."""

        callback = AsyncMock(return_value=_OK)
        action = ARAuraAction(
            scheme=ARAuraScheme.STATIC, night_mode=night_mode
        )

        result = await run_action(
            callback, action, fetch_data_callback=_fetch(current), identity=_ID
        )
        assert result.success is True
        assert (fragment in _query(callback)) is sent

    @pytest.mark.parametrize(
        "get_data",
        [
            pytest.param(None, id="no_callback"),
            pytest.param(AsyncMock(return_value=None), id="fetch_failed"),
        ],
    )
    async def test_unknown_scheme_refused(
        self, get_data: AsyncMock | None
    ) -> None:
        """Without a scheme and a known state, nothing is written."""

        callback = AsyncMock(return_value=_OK)
        action = ARAuraAction(night_mode=False)

        result = await run_action(
            callback, action, fetch_data_callback=get_data, identity=_ID
        )
        assert result.success is False
        callback.assert_not_awaited()

    @pytest.mark.parametrize(
        ("zone", "color", "success"),
        [
            pytest.param(1, Color(255, 0, 0), True, id="in_range"),
            pytest.param(4, Color(255, 0, 0), False, id="out_of_range"),
            pytest.param(-1, Color(255, 0, 0), False, id="negative"),
            pytest.param(0, [Color(255, 0, 0)], False, id="list_with_zone"),
        ],
    )
    async def test_zone(
        self, zone: int, color: Color | list[Color], success: bool
    ) -> None:
        """A zone must exist and takes a single color only."""

        callback = AsyncMock(return_value=_OK)
        get_data = _fetch(
            {ARAuraField.SCHEME: ARAuraScheme.STATIC, ARAuraField.ZONES: 3}
        )
        action = ARAuraAction(color=color, zone=zone)

        result = await run_action(
            callback, action, fetch_data_callback=get_data, identity=_ID
        )
        assert result.success is success
        assert callback.await_count == int(success)

    async def test_failure_when_raw_none(self) -> None:
        """A None from the raw poster (404/unavailable) is a failure."""

        callback = AsyncMock(return_value=_OK)
        raw = AsyncMock(return_value=None)
        action = ARAuraAction(scheme=ARAuraScheme.STATIC)
        result = await run_action(
            callback, action, fetch_raw_callback=raw, identity=_ID
        )
        assert result.success is False

    @pytest.mark.parametrize(
        ("reply", "success"),
        [
            pytest.param(_OK, True, id="applied"),
            pytest.param({"statusCode": "200"}, True, id="applied_dict"),
            pytest.param('{"statusCode":"4006"}', False, id="invalid_input"),
            pytest.param('{"statusCode":"0"}', False, id="not_handled"),
            pytest.param('{"error_status":"2"}', False, id="no_code"),
            pytest.param("", False, id="empty"),
            pytest.param("<html></html>", False, id="not_json"),
        ],
    )
    async def test_status_code(self, reply: Any, success: bool) -> None:
        """Only a `200` status code from the CGI means the change applied."""

        raw = AsyncMock(return_value=reply)
        action = ARAuraAction(scheme=ARAuraScheme.STATIC)
        result = await run_action(
            AsyncMock(), action, fetch_raw_callback=raw, identity=_ID
        )
        assert result.success is success
        assert "ledg_scheme=2" in raw.await_args.kwargs["request"]

    @pytest.mark.parametrize(
        ("scheme", "current"),
        [
            pytest.param(
                ARAuraScheme.CUSTOM, ARAuraScheme.STATIC, id="set_custom"
            ),
            pytest.param(
                ARAuraScheme.BLINKING, ARAuraScheme.STATIC, id="set_blinking"
            ),
            pytest.param(None, ARAuraScheme.CUSTOM, id="edit_on_custom"),
            pytest.param(None, ARAuraScheme.BLINKING, id="edit_on_blinking"),
        ],
    )
    async def test_read_only_scheme_refused(
        self, scheme: ARAuraScheme | None, current: ARAuraScheme
    ) -> None:
        """Read-only schemes are never set, nor rewritten by an edit."""

        callback = AsyncMock(return_value=_OK)
        action = ARAuraAction(scheme=scheme, night_mode=True)

        result = await run_action(
            callback,
            action,
            fetch_data_callback=_fetch(
                {ARAuraField.SCHEME: current, ARAuraField.NIGHT_MODE: False}
            ),
            identity=_ID,
        )

        assert result.success is False
        callback.assert_not_awaited()


class TestRunActionColor:
    """Tests for color changes."""

    async def test_color_on_color_scheme(self) -> None:
        """A color on a color scheme builds the ledg_rgb payload."""

        callback = AsyncMock(return_value=_OK)
        current = {
            ARAuraField.SCHEME: ARAuraScheme.STATIC,
            ARAuraField.ZONES: 1,
            ARAuraField.COLORS: {ARAuraScheme.STATIC: [Color(0, 0, 0, 100)]},
        }
        get_data = _fetch(current)
        action = ARAuraAction(color=Color(255, 0, 0))

        await run_action(
            callback, action, fetch_data_callback=get_data, identity=_ID
        )
        assert "ledg_rgb=" in _query(callback)

    async def test_color_skipped_without_zones(self) -> None:
        """Zero zones sends no ledg_rgb (avoids wiping stored colors)."""

        callback = AsyncMock(return_value=_OK)
        current = {
            ARAuraField.SCHEME: ARAuraScheme.STATIC,
            ARAuraField.ZONES: 0,
        }
        get_data = _fetch(current)
        action = ARAuraAction(color=Color(255, 0, 0))

        await run_action(
            callback, action, fetch_data_callback=get_data, identity=_ID
        )
        query = _query(callback)
        assert "ledg_scheme=2" in query
        assert "ledg_rgb" not in query

    async def test_color_ignored_on_non_color_scheme(self) -> None:
        """A color on a non-color scheme is ignored."""

        callback = AsyncMock(return_value=_OK)
        get_data = _fetch({ARAuraField.SCHEME: ARAuraScheme.RAINBOW})
        action = ARAuraAction(color=Color(255, 0, 0))

        await run_action(
            callback, action, fetch_data_callback=get_data, identity=_ID
        )
        assert "ledg_rgb" not in _query(callback)

    async def test_night_colors_never_written(self) -> None:
        """Color edits never write the firmware-dead night colors."""

        callback = AsyncMock(return_value=_OK)
        current = {
            ARAuraField.SCHEME: ARAuraScheme.STATIC,
            ARAuraField.ZONES: 1,
            ARAuraField.NIGHT_MODE: True,
            ARAuraField.COLORS: {ARAuraScheme.STATIC: [Color(0, 0, 0, 100)]},
        }
        get_data = _fetch(current)
        action = ARAuraAction(color=Color(0, 0, 255))

        await run_action(
            callback, action, fetch_data_callback=get_data, identity=_ID
        )
        query = _query(callback)
        assert "ledg_rgb=" in query
        assert "ledg_night_rgb" not in query


class TestRunActionUnsupported:
    """Tests for a device that does not expose Aura at all."""

    @pytest.mark.parametrize(
        "identity", [None, _identity(aura=False)], ids=["none", "no-aura"]
    )
    async def test_action_ignored(self, identity: object) -> None:
        """No request is made when the device lacks Aura support."""

        callback = AsyncMock()
        raw = AsyncMock()
        get_data = AsyncMock()
        action = ARAuraAction(scheme=ARAuraScheme.STATIC)

        result = await run_action(
            callback,
            action,
            fetch_data_callback=get_data,
            fetch_raw_callback=raw,
            identity=identity,
        )

        assert result.success is False
        callback.assert_not_awaited()
        raw.assert_not_awaited()
        get_data.assert_not_awaited()


class TestAction:
    """Tests for the action key."""

    def test_equal_by_fields(self) -> None:
        """Actions with the same changes are equal, list colors included."""

        colors = [Color(1, 2, 3), Color(4, 5, 6)]
        first = ARAuraAction(color=list(colors), zone=None, brightness=10)
        second = ARAuraAction(color=list(colors), brightness=10)
        assert first == second
        assert hash(first) == hash(second)

    @pytest.mark.parametrize(
        "other",
        [
            pytest.param({"scheme": ARAuraScheme.WAVE}, id="scheme"),
            pytest.param({"brightness": 50}, id="brightness"),
            pytest.param({"zone": 2}, id="zone"),
            pytest.param({"night_mode": True}, id="night_mode"),
            pytest.param({"color": Color(1, 2, 3)}, id="color"),
        ],
    )
    def test_not_equal(self, other: dict[str, Any]) -> None:
        """Any differing change makes actions unequal."""

        assert ARAuraAction() != ARAuraAction(**other)


class TestRunActionExpire:
    """Cache invalidation after an Aura action."""

    @pytest.mark.parametrize(
        ("reply", "expected"),
        [(_OK, [ARAuraSourceUniversal, *AURA_REQUEST]), (None, [])],
        ids=["success", "failure"],
    )
    async def test_expire(
        self, reply: str | None, expected: list[Any]
    ) -> None:
        """Only a successful action expires the source and nvram items."""

        expire = AsyncMock()
        await run_action(
            AsyncMock(),
            ARAuraAction(scheme=ARAuraScheme.STATIC),
            fetch_raw_callback=AsyncMock(return_value=reply),
            expire_callback=expire,
            identity=_ID,
        )

        assert [call.args[0] for call in expire.await_args_list] == expected


class TestRunActionLegacy:
    """Tests for run_action on the legacy backend."""

    _LEGACY = make_identity(
        support={
            ARSupportType.AURA: False,
            ARSupportType.AURA_CAPABILITIES: {ARAuraCapability.LEGACY: True},
        }
    )

    @pytest.mark.parametrize(
        ("reply", "success"),
        [('{"run_service":"start_aurargb"}', True), (None, False)],
        ids=["success", "failure"],
    )
    async def test_run(self, reply: str | None, success: bool) -> None:
        """The values are applied with the legacy service."""

        current = {
            ARAuraField.SCHEME: ARAuraScheme.STATIC,
            ARAuraField.ZONES: 1,
        }
        get_data = AsyncMock(
            side_effect=[
                {ARAuraSourceUniversal: current},
                {ARNvramType.AURA_LEGACY_VALUE: "255,0,0,1,0,0"},
            ]
        )
        raw = AsyncMock(return_value=reply)
        expire = AsyncMock()

        result = await run_action(
            AsyncMock(),
            ARAuraAction(scheme=ARAuraScheme.COMET),
            fetch_data_callback=get_data,
            fetch_raw_callback=raw,
            expire_callback=expire,
            identity=self._LEGACY,
        )

        assert result.success is success
        assert raw.await_args.kwargs["endpoint"] is AREndpoint.PUSH_DATA
        assert json.loads(raw.await_args.kwargs["request"]) == {
            "action_mode": "apply",
            "rc_service": "start_aurargb",
            "aurargb_enable": 1,
            "aurargb_val": "255,0,0,8,0,0",
        }
        expected = [ARAuraSourceUniversal, *legacy.REQUEST] if success else []
        assert [call.args[0] for call in expire.await_args_list] == expected

    async def test_ledg_scheme_refused(self) -> None:
        """A scheme of the other backend is not set."""

        raw = AsyncMock()
        result = await run_action(
            AsyncMock(),
            ARAuraAction(scheme=ARAuraScheme.GRADIENT),
            fetch_data_callback=_fetch({ARAuraField.SCHEME: ARAuraScheme.OFF}),
            fetch_raw_callback=raw,
            identity=self._LEGACY,
        )

        assert result.success is False
        raw.assert_not_awaited()


async def test_legacy_scheme_refused_on_ledg() -> None:
    """A legacy-only scheme is not set on a `ledg` device."""

    raw = AsyncMock()
    result = await run_action(
        AsyncMock(),
        ARAuraAction(scheme=ARAuraScheme.COMET),
        fetch_data_callback=_fetch({ARAuraField.SCHEME: ARAuraScheme.OFF}),
        fetch_raw_callback=raw,
        identity=_ID,
    )

    assert result.success is False
    raw.assert_not_awaited()
