"""Tests for the legacy Aura backend."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.aura.action import ARAuraAction
from asusrouter.modules.aura.enums import ARAuraField, ARAuraScheme
from asusrouter.modules.aura.legacy import build_payload, schemes, translate
from asusrouter.modules.nvram import ARNvramType
from asusrouter.tools.color import Color
from tests.helpers import make_identity

_STATE = ARNvramType.AURA_LEGACY
_VALUE = ARNvramType.AURA_LEGACY_VALUE


@pytest.mark.parametrize(
    ("model", "event"),
    [
        pytest.param("GT-AC2900", True, id="event_model"),
        pytest.param("GT-AX11000", False, id="other_model"),
        pytest.param(None, False, id="no_model"),
    ],
)
def test_schemes(model: str | None, event: bool) -> None:
    """The event scheme is offered only on the model the web panel shows."""

    identity = make_identity(model=model) if model else None
    result = schemes(identity)
    assert (ARAuraScheme.EVENT in result) is event
    assert ARAuraScheme.STATIC in result
    assert ARAuraScheme.STARRY_NIGHT in result


class TestTranslate:
    """Tests for translate."""

    def test_on_color_scheme(self) -> None:
        """An enabled color scheme shows its color."""

        result = translate({_STATE: "1", _VALUE: "0,128,255,2,0,1"}, None)

        color = Color.from_asus(0, 128, 255, scale=255)
        assert result[ARAuraField.STATE] is True
        assert result[ARAuraField.SCHEME] is ARAuraScheme.BREATHING
        assert result[ARAuraField.SCHEME_PREV] is ARAuraScheme.BREATHING
        assert result[ARAuraField.ZONES] == 1
        assert result[ARAuraField.ZONE_COLORS] == [color]
        assert result[ARAuraField.COLOR] == color
        assert result[ARAuraField.BRIGHTNESS] == 255
        assert result[ARAuraField.COLORS][ARAuraScheme.FLASH] == [color]

    def test_on_effect_scheme(self) -> None:
        """A scheme not showing the color has no active color."""

        result = translate({_STATE: "1", _VALUE: "255,0,0,5,0,0"}, None)

        assert result[ARAuraField.SCHEME] is ARAuraScheme.RAINBOW
        assert result[ARAuraField.ZONE_COLORS] == [None]
        assert ARAuraField.COLOR not in result

    def test_off(self) -> None:
        """A disabled light is off and keeps the stored scheme as previous."""

        result = translate({_STATE: "0", _VALUE: "255,0,0,1,0,0"}, None)

        assert result[ARAuraField.STATE] is False
        assert result[ARAuraField.SCHEME] is ARAuraScheme.OFF
        assert result[ARAuraField.SCHEME_PREV] is ARAuraScheme.STATIC
        assert result[ARAuraField.ZONE_COLORS] == [None]

    @pytest.mark.parametrize(
        "value",
        [
            pytest.param(None, id="missing"),
            pytest.param("1,2,3", id="short"),
            pytest.param("a,0,0,1,0,0", id="not_int"),
        ],
    )
    def test_malformed_value(self, value: str | None) -> None:
        """A malformed value gives an unknown scheme and no colors."""

        result = translate({_STATE: "1", _VALUE: value}, None)

        assert result[ARAuraField.SCHEME] is ARAuraScheme.UNKNOWN
        assert result[ARAuraField.COLORS] == {}

    def test_unknown_mode(self) -> None:
        """A mode the web panel does not set is unknown."""

        result = translate({_STATE: "1", _VALUE: "255,0,0,7,0,0"}, None)
        assert result[ARAuraField.SCHEME] is ARAuraScheme.UNKNOWN


class TestBuildPayload:
    """Tests for build_payload."""

    def test_off(self) -> None:
        """Off only disables the light."""

        payload = build_payload(
            ARAuraAction(), "255,0,0,1,0,0", ARAuraScheme.OFF
        )
        assert payload == {_STATE: 0}

    @pytest.mark.parametrize(
        ("scheme", "expected"),
        [
            pytest.param(ARAuraScheme.RAINBOW, "0,0,255,5,0,2", id="effect"),
            pytest.param(
                ARAuraScheme.COLOR_CYCLE, "0,0,255,4,2,2", id="speed"
            ),
        ],
    )
    def test_scheme(self, scheme: ARAuraScheme, expected: str) -> None:
        """A scheme keeps the stored color and direction."""

        payload = build_payload(ARAuraAction(), "0,0,255,1,1,2", scheme)
        assert payload == {_STATE: 1, _VALUE: expected}

    def test_color(self) -> None:
        """A color scheme takes the new color and brightness."""

        action = ARAuraAction(color=Color(0, 255, 0), brightness=128)
        payload = build_payload(action, "255,0,0,1,0,0", ARAuraScheme.STATIC)
        assert payload == {_STATE: 1, _VALUE: "0,128,0,1,0,0"}

    def test_color_ignored(self) -> None:
        """A scheme not showing the color keeps the stored one."""

        action = ARAuraAction(color=Color(0, 255, 0))
        payload = build_payload(action, "255,0,0,1,0,0", ARAuraScheme.WAVE)
        assert payload == {_STATE: 1, _VALUE: "255,0,0,11,0,0"}

    @pytest.mark.parametrize("raw", [None, "bad"], ids=["missing", "bad"])
    def test_default(self, raw: Any) -> None:
        """Without a stored value the panel's red is used."""

        payload = build_payload(ARAuraAction(), raw, ARAuraScheme.STATIC)
        assert payload == {_STATE: 1, _VALUE: "255,0,0,1,0,0"}
