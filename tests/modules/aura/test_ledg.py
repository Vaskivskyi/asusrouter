"""Tests for the ledg Aura backend."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.modules.aura import ARAuraCapability
from asusrouter.modules.aura.action import ARAuraAction
from asusrouter.modules.aura.enums import ARAuraField, ARAuraScheme
from asusrouter.modules.aura.ledg import (
    REQUEST,
    SCHEMES,
    async_apply,
    build_payload,
    translate,
)
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.nvram import (
    ARNvramIndexSource,
    ARNvramIndexType,
    ARNvramType,
)
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.tools.color import Color
from tests.helpers import make_identity

_RED = Color(255, 0, 0)
_GREEN = Color(0, 255, 0)
_OK = '{"statusCode":"200"}'

# Current state with two red zones stored for the static scheme
_CURRENT: dict[ARAuraField, Any] = {
    ARAuraField.ZONES: 2,
    ARAuraField.COLORS: {ARAuraScheme.STATIC: [_RED, _RED]},
}


def _rgb(scheme: ARAuraScheme) -> ARNvramIndexSource:
    """Build the color source of a scheme."""

    return ARNvramIndexSource(ARNvramIndexType.AURA_RGB, int(scheme))


def _identity(
    capabilities: dict[ARAuraCapability, Any],
) -> ARDeviceIdentity:
    """Build a fake identity with Aura capabilities."""

    return make_identity(
        support={
            ARSupportType.AURA: True,
            ARSupportType.AURA_CAPABILITIES: capabilities,
        }
    )


def test_request() -> None:
    """The request holds the state keys and a color key per scheme."""

    assert REQUEST[:5] == (
        ARNvramType.AURA,
        ARNvramType.AURA_SCHEME,
        ARNvramType.AURA_SCHEME_PREV,
        ARNvramType.AURA_COUNT,
        ARNvramType.AURA_NIGHT_MODE,
    )
    assert REQUEST[5:] == tuple(
        _rgb(scheme)
        for scheme in ARAuraScheme
        if ARAuraScheme.OFF <= scheme <= ARAuraScheme.BLINKING
    )


def test_schemes() -> None:
    """Only schemes the device can be set to are offered."""

    assert SCHEMES == (
        ARAuraScheme.GRADIENT,
        ARAuraScheme.STATIC,
        ARAuraScheme.BREATHING,
        ARAuraScheme.EVOLUTION,
        ARAuraScheme.RAINBOW,
        ARAuraScheme.WAVE,
        ARAuraScheme.MARQUEE,
    )


class TestTranslate:
    """Tests for translate."""

    def test_color_scheme(self) -> None:
        """A color scheme shows its stored colors."""

        data = {
            ARNvramType.AURA: "1",
            ARNvramType.AURA_SCHEME: "2",
            ARNvramType.AURA_SCHEME_PREV: "3",
            ARNvramType.AURA_COUNT: "2",
            _rgb(ARAuraScheme.STATIC): "128,0,0,0,128,0",
        }

        result = translate(data, None)

        assert result[ARAuraField.STATE] is True
        assert result[ARAuraField.SCHEME] is ARAuraScheme.STATIC
        assert result[ARAuraField.SCHEME_PREV] is ARAuraScheme.BREATHING
        assert result[ARAuraField.ZONES] == 2
        assert result[ARAuraField.COLORS] == {
            ARAuraScheme.STATIC: [_RED, _GREEN]
        }
        assert result[ARAuraField.ZONE_COLORS] == [_RED, _GREEN]
        assert result[ARAuraField.COLOR] == Color.blend([_RED, _GREEN])
        assert ARAuraField.NIGHT_MODE not in result

    def test_effect_scheme(self) -> None:
        """A scheme not showing colors has no active color."""

        data = {
            ARNvramType.AURA: "1",
            ARNvramType.AURA_SCHEME: "5",
            ARNvramType.AURA_COUNT: "1",
            _rgb(ARAuraScheme.RAINBOW): "128,0,0",
        }

        result = translate(data, None)

        assert result[ARAuraField.SCHEME] is ARAuraScheme.RAINBOW
        assert result[ARAuraField.ZONE_COLORS] == [None]
        assert ARAuraField.COLOR not in result

    def test_off_scheme(self) -> None:
        """The off scheme turns the state off."""

        data = {ARNvramType.AURA: "1", ARNvramType.AURA_SCHEME: "0"}

        result = translate(data, None)

        assert result[ARAuraField.STATE] is False
        assert result[ARAuraField.SCHEME] is ARAuraScheme.OFF

    @pytest.mark.parametrize(
        "raw",
        [
            pytest.param(None, id="missing"),
            pytest.param("100", id="legacy_only"),
        ],
    )
    def test_unknown_scheme(self, raw: str | None) -> None:
        """A missing or legacy-only scheme code is unknown."""

        result = translate({ARNvramType.AURA_SCHEME: raw}, None)

        assert result[ARAuraField.STATE] is False
        assert result[ARAuraField.SCHEME] is ARAuraScheme.UNKNOWN
        assert result[ARAuraField.SCHEME_PREV] is ARAuraScheme.UNKNOWN

    def test_empty_colors_skipped(self) -> None:
        """A scheme without stored colors is not listed."""

        data = {
            _rgb(ARAuraScheme.STATIC): "",
            _rgb(ARAuraScheme.GRADIENT): "128,0,0",
        }

        result = translate(data, None)

        assert result[ARAuraField.COLORS] == {ARAuraScheme.GRADIENT: [_RED]}

    @pytest.mark.parametrize(
        ("count", "identity", "expected"),
        [
            pytest.param("4", None, 4, id="nvram"),
            pytest.param(
                None, _identity({ARAuraCapability.ZONE: 3}), 3, id="identity"
            ),
            pytest.param(None, None, 2, id="static_colors"),
        ],
    )
    def test_zones(
        self,
        count: str | None,
        identity: ARDeviceIdentity | None,
        expected: int,
    ) -> None:
        """The zone count falls back to the identity, then stored colors."""

        data = {
            ARNvramType.AURA_COUNT: count,
            _rgb(ARAuraScheme.STATIC): "128,0,0,0,128,0",
        }

        assert translate(data, identity)[ARAuraField.ZONES] == expected

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            pytest.param("1", True, id="on"),
            pytest.param("0", False, id="off"),
            pytest.param(None, False, id="missing"),
        ],
    )
    def test_night_mode(self, raw: str | None, expected: bool) -> None:
        """Night mode is read when the device supports it."""

        identity = _identity({ARAuraCapability.NIGHT_MODE: True})

        result = translate({ARNvramType.AURA_NIGHT_MODE: raw}, identity)

        assert result[ARAuraField.NIGHT_MODE] is expected


class TestBuildPayload:
    """Tests for build_payload."""

    def test_scheme(self) -> None:
        """A scheme alone only sets the scheme code."""

        payload = build_payload(ARAuraAction(), {}, ARAuraScheme.RAINBOW)

        assert payload == {ARNvramType.AURA_SCHEME: 5}

    @pytest.mark.parametrize(
        ("current", "expected"),
        [
            pytest.param(
                {ARAuraField.NIGHT_MODE: False},
                {ARNvramType.AURA_NIGHT_MODE: True},
                id="supported",
            ),
            pytest.param({}, {}, id="unsupported"),
        ],
    )
    def test_night_mode(
        self, current: dict[ARAuraField, Any], expected: dict[Any, Any]
    ) -> None:
        """Night mode is written only when the device reports it."""

        action = ARAuraAction(night_mode=True)

        payload = build_payload(action, current, ARAuraScheme.RAINBOW)

        assert payload == {ARNvramType.AURA_SCHEME: 5, **expected}

    @pytest.mark.parametrize(
        ("action", "expected"),
        [
            pytest.param(
                ARAuraAction(color=_GREEN), "0,128,0,0,128,0", id="color"
            ),
            pytest.param(
                ARAuraAction(color=_GREEN, zone=1),
                "128,0,0,0,128,0",
                id="color_zone",
            ),
            pytest.param(
                ARAuraAction(brightness=64), "32,0,0,32,0,0", id="brightness"
            ),
        ],
    )
    def test_colors(self, action: ARAuraAction, expected: str) -> None:
        """A color scheme writes the edited stored colors."""

        payload = build_payload(action, _CURRENT, ARAuraScheme.STATIC)

        assert payload == {
            ARNvramType.AURA_SCHEME: 2,
            ARNvramType.AURA_RGB: expected,
        }

    @pytest.mark.parametrize(
        ("current", "expected"),
        [
            pytest.param(
                {ARAuraField.ZONES: 2}, "20,0,128,128,0,116", id="defaults"
            ),
            pytest.param(
                {
                    ARAuraField.ZONES: 3,
                    ARAuraField.COLORS: {ARAuraScheme.STATIC: [_RED, _RED]},
                },
                "128,0,0,128,0,0,128,0,80",
                id="padded",
            ),
        ],
    )
    def test_colors_filled(
        self, current: dict[ARAuraField, Any], expected: str
    ) -> None:
        """Missing stored colors are filled from the defaults."""

        action = ARAuraAction(brightness=255)

        payload = build_payload(action, current, ARAuraScheme.STATIC)

        assert payload[ARNvramType.AURA_RGB] == expected

    @pytest.mark.parametrize(
        ("action", "current", "scheme"),
        [
            pytest.param(
                ARAuraAction(color=_GREEN),
                _CURRENT,
                ARAuraScheme.RAINBOW,
                id="effect_scheme",
            ),
            pytest.param(
                ARAuraAction(), _CURRENT, ARAuraScheme.STATIC, id="no_edit"
            ),
            pytest.param(
                ARAuraAction(color=_GREEN),
                {ARAuraField.ZONES: 0},
                ARAuraScheme.STATIC,
                id="no_zones",
            ),
        ],
    )
    def test_colors_not_written(
        self,
        action: ARAuraAction,
        current: dict[ARAuraField, Any],
        scheme: ARAuraScheme,
    ) -> None:
        """Colors are not written when nothing would be applied."""

        payload = build_payload(action, current, scheme)

        assert ARNvramType.AURA_RGB not in payload


class TestAsyncApply:
    """Tests for async_apply."""

    @pytest.mark.parametrize(
        ("reply", "expected"),
        [
            pytest.param(_OK, True, id="applied"),
            pytest.param('{"statusCode":"400"}', False, id="refused"),
            pytest.param(None, False, id="failed"),
        ],
    )
    async def test_status(self, reply: str | None, expected: bool) -> None:
        """Only the OK status code means applied."""

        callback = AsyncMock(return_value=reply)

        result = await async_apply(callback, {ARNvramType.AURA_SCHEME: 2})

        assert result is expected
        kwargs = callback.await_args.kwargs
        assert kwargs["endpoint"] is AREndpoint.SET_AURA
        assert "ledg_scheme=2" in kwargs["request"]

    async def test_raw_callback(self) -> None:
        """The raw callback is used when given."""

        callback = AsyncMock()
        raw = AsyncMock(return_value=_OK)

        result = await async_apply(
            callback, {ARNvramType.AURA_SCHEME: 2}, fetch_raw_callback=raw
        )

        assert result is True
        callback.assert_not_awaited()
        raw.assert_awaited_once()
