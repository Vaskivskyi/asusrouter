"""Tests for the firmware source."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.const import AR_CALL_FETCH_STATE, AR_CALL_TRANSLATE_STATE
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.firmware import (
    ARFirmware,
    ARFirmwareSignature,
    ARFirmwareSource,
    ARFirmwareSourceUniversal,
    ARFirmwareState,
    ARFirmwareSync,
    ARFirmwareSyncState,
    ARFirmwareWeb,
    ARFirmwareWebError,
    ARFirmwareWebFetch,
    ARFirmwareWebNotify,
    ARFirmwareWebUpgrade,
    fetch_state,
    translate_state,
)
from asusrouter.modules.firmware.source import (
    _available,
    _fetch_note,
    _FetchKey,
)
from asusrouter.registry import ARCallableRegistry as ARCallReg
from tests.helpers import make_identity

# Firmware version strings reused across cases
_OLDER = "3004_388_24000-g1a2b3c4"
_NEWER = "3004_388_24668-g5d6e7f8"

# A fully populated firmware detection payload
_FULL_UPDATE: dict[str, Any] = {
    "webs_state_update": "1",
    "webs_state_upgrade": "",
    "webs_state_error": "0",
    "webs_state_info": _NEWER,
    "webs_state_info_beta": "",
    "webs_state_REQinfo": "",
    "webs_state_flag": "1",
    "webs_state_level": "0",
    "sig_ver": "2.380",
    "sig_state_update": "0",
    "sig_state_upgrade": "1",
    "sig_state_error": "0",
    "sig_state_flag": "1",
    "cfg_check": "",
    "cfg_upgrade": "",
}


def _identity(fw: str | None = None) -> ARDeviceIdentity:
    """Build a device identity exposing a firmware version."""

    return make_identity(firmware=ARFirmware.from_string(fw))


class TestDataclassDefaults:
    """Tests for the firmware dataclass defaults."""

    def test_web_defaults(self) -> None:
        """A bare web state is all-unknown / empty."""

        web = ARFirmwareWeb()
        assert web.fetch is ARFirmwareWebFetch.UNKNOWN
        assert web.upgrade is ARFirmwareWebUpgrade.UNKNOWN
        assert web.error is ARFirmwareWebError.UNKNOWN
        assert web.notify is ARFirmwareWebNotify.UNKNOWN
        assert web.available is None
        assert web.state is False
        assert web.release_note is None

    def test_state_defaults(self) -> None:
        """A bare firmware state carries empty sub-structures."""

        state = ARFirmwareState()
        assert state.current is None
        assert isinstance(state.web, ARFirmwareWeb)
        assert isinstance(state.signature, ARFirmwareSignature)
        assert isinstance(state.sync, ARFirmwareSync)


class TestARFirmwareSource:
    """Tests for ARFirmwareSource."""

    def test_equality_and_hash(self) -> None:
        """All firmware sources are equal and share a hash."""

        assert ARFirmwareSource() == ARFirmwareSource()
        assert hash(ARFirmwareSource()) == hash(ARFirmwareSourceUniversal)

    def test_equality_other_type(self) -> None:
        """Comparison with a non-source returns NotImplemented / False."""

        assert ARFirmwareSource().__eq__("x") is NotImplemented
        assert (ARFirmwareSource() == "x") is False

    def test_repr(self) -> None:
        """The repr is stable."""

        assert repr(ARFirmwareSource()) == "<ARFirmwareSource>"


class TestAvailable:
    """Tests for _available."""

    def test_valid(self) -> None:
        """A parsable version string yields an ARFirmware."""

        firmware = _available(_NEWER)
        assert firmware is not None
        assert firmware.major == (3, 0, 0, 4)

    @pytest.mark.parametrize("raw", [None, "", "garbage"])
    def test_none(self, raw: Any) -> None:
        """Empty or unparsable input yields None."""

        assert _available(raw) is None


class TestFetchNote:
    """Tests for _fetch_note."""

    @pytest.mark.asyncio
    async def test_first_endpoint(self) -> None:
        """The first endpoint returning a note wins."""

        callback = AsyncMock(return_value="Release Note\n- Fix A\n")
        assert await _fetch_note(callback) == "- Fix A"
        callback.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_fallback_to_second(self) -> None:
        """An empty first endpoint falls through to the second."""

        callback = AsyncMock(side_effect=["", "Release Note\n- Fix B\n"])
        assert await _fetch_note(callback) == "- Fix B"
        assert callback.await_count == 2

    @pytest.mark.asyncio
    async def test_none_when_all_empty(self) -> None:
        """No content anywhere yields None."""

        callback = AsyncMock(return_value="")
        assert await _fetch_note(callback) is None
        assert callback.await_count == 2

    @pytest.mark.asyncio
    async def test_none_when_only_headers(self) -> None:
        """A header-only note is treated as empty."""

        callback = AsyncMock(return_value="Firmware version 1\nRelease Note\n")
        assert await _fetch_note(callback) is None
        assert callback.await_count == 2


class TestGetState:
    """Tests for fetch_state."""

    @pytest.mark.asyncio
    async def test_stable_update_fetches_note(self) -> None:
        """An offered newer firmware triggers the release-note fetch."""

        update = {"webs_state_info": _NEWER, "webs_state_flag": "1"}
        callback = AsyncMock(return_value=update)
        fetch_raw_callback = AsyncMock(return_value="Release Note\n- Fix\n")
        result = await fetch_state(
            callback,
            ARFirmwareSourceUniversal,
            identity=_identity(_OLDER),
            fetch_raw_callback=fetch_raw_callback,
        )
        assert result[_FetchKey.UPDATE] == update
        assert result[_FetchKey.NOTE] == "- Fix"
        assert result[_FetchKey.AVAILABLE] is not None
        fetch_raw_callback.assert_awaited()

    @pytest.mark.asyncio
    async def test_not_offered_skips_note(self) -> None:
        """A newer firmware the device does not offer skips the note fetch."""

        callback = AsyncMock(
            return_value={"webs_state_info": _NEWER, "webs_state_flag": "0"}
        )
        fetch_raw_callback = AsyncMock()
        result = await fetch_state(
            callback,
            ARFirmwareSourceUniversal,
            identity=_identity(_OLDER),
            fetch_raw_callback=fetch_raw_callback,
        )
        assert result[_FetchKey.NOTE] is None
        fetch_raw_callback.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_no_stable_update_skips_note(self) -> None:
        """An older available firmware skips the note fetch."""

        callback = AsyncMock(return_value={"webs_state_info": _OLDER})
        fetch_raw_callback = AsyncMock()
        result = await fetch_state(
            callback,
            ARFirmwareSourceUniversal,
            identity=_identity(_NEWER),
            fetch_raw_callback=fetch_raw_callback,
        )
        assert result[_FetchKey.NOTE] is None
        fetch_raw_callback.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_no_raw_callback(self) -> None:
        """Without a raw callback the note is never fetched."""

        callback = AsyncMock(return_value={"webs_state_info": _NEWER})
        result = await fetch_state(
            callback,
            ARFirmwareSourceUniversal,
            identity=_identity(_OLDER),
        )
        assert result[_FetchKey.NOTE] is None

    @pytest.mark.asyncio
    async def test_non_dict_update(self) -> None:
        """A non-dict response degrades to an empty update."""

        callback = AsyncMock(return_value=None)
        result = await fetch_state(
            callback,
            ARFirmwareSourceUniversal,
            identity=_identity(),
            fetch_raw_callback=AsyncMock(),
        )
        assert result == {
            _FetchKey.UPDATE: {},
            _FetchKey.NOTE: None,
            _FetchKey.AVAILABLE: None,
        }


class TestTranslateState:
    """Tests for translate_state."""

    def test_non_dict(self) -> None:
        """A non-dict payload yields a default state."""

        assert translate_state(None, identity=_identity()) == ARFirmwareState()

    def test_full(self) -> None:
        """A full payload maps every sub-structure."""

        data = {_FetchKey.UPDATE: _FULL_UPDATE, _FetchKey.NOTE: "- Fix"}
        state = translate_state(data, identity=_identity(_OLDER))

        assert state.current is not None
        assert state.web.fetch is ARFirmwareWebFetch.INACTIVE
        assert state.web.upgrade is ARFirmwareWebUpgrade.UNKNOWN
        assert state.web.error is ARFirmwareWebError.NONE
        assert state.web.notify is ARFirmwareWebNotify.AVAILABLE
        assert state.web.level == 0
        assert state.web.available is not None
        assert state.web.required is None
        assert state.web.state is True
        assert state.web.state_beta is False
        assert state.web.release_note == "- Fix"
        assert [line.text for line in state.web.release_note_lines] == ["Fix"]

        assert state.signature.version == "2.380"
        assert state.signature.update == 0
        assert state.signature.upgrade == 1
        assert state.signature.error == 0
        assert state.signature.flag == 1

        assert state.sync.check is ARFirmwareSyncState.UNKNOWN
        assert state.sync.upgrade is ARFirmwareSyncState.UNKNOWN

    def test_sync(self) -> None:
        """The AiMesh group states are read as enums."""

        update = {"cfg_check": "7", "cfg_upgrade": "0"}
        state = translate_state(
            {_FetchKey.UPDATE: update}, identity=_identity()
        )

        assert state.sync.check is ARFirmwareSyncState.CHECKED
        assert state.sync.upgrade is ARFirmwareSyncState.NONE

    def test_available_gated_out_when_not_newer(self) -> None:
        """An older available firmware is dropped and state is False."""

        data = {_FetchKey.UPDATE: {"webs_state_info": _OLDER}}
        state = translate_state(data, identity=_identity(_NEWER))
        assert state.web.available is None
        assert state.web.state is False

    @pytest.mark.parametrize(
        ("flag", "info", "expected"),
        [
            ("1", _NEWER, True),
            ("2", _NEWER, True),
            ("0", _NEWER, False),
            (None, _NEWER, False),
            ("1", _OLDER, False),
        ],
        ids=["available", "force", "not_offered", "no_flag", "stale_flag"],
    )
    def test_follows_device_flag(
        self, flag: str | None, info: str, *, expected: bool
    ) -> None:
        """An update is offered only on the device flag and a newer version."""

        update = {"webs_state_info": info, "webs_state_flag": flag}
        state = translate_state(
            {_FetchKey.UPDATE: update}, identity=_identity(_OLDER)
        )
        assert state.web.state is expected
        assert (state.web.available is not None) is expected

    def test_beta_newer(self) -> None:
        """A reported beta newer than the installed firmware is available."""

        data = {
            _FetchKey.UPDATE: {
                "webs_state_info_beta": "3004_388_25000-g9a8b7c6"
            }
        }
        state = translate_state(data, identity=_identity(_OLDER))
        assert state.web.available_beta is not None
        assert state.web.state_beta is True

    def test_beta_prefix_newer(self) -> None:
        """A `9`-prefixed beta with a newer build is available."""

        data = {
            _FetchKey.UPDATE: {
                "webs_state_info_beta": "9004_388_25000-g9a8b7c6"
            }
        }
        state = translate_state(data, identity=_identity(_OLDER))
        assert state.web.available_beta is not None
        assert state.web.state_beta is True

    def test_beta_gated_out_when_not_newer(self) -> None:
        """A reported beta older than the installed firmware is dropped."""

        # Beta builds carry the `9` prefix, compared without it
        data = {
            _FetchKey.UPDATE: {
                "webs_state_info_beta": "9004_388_23000-g9a8b7c6"
            }
        }
        state = translate_state(data, identity=_identity(_NEWER))
        assert state.web.available_beta is None
        assert state.web.state_beta is False

    def test_empty_update(self) -> None:
        """A missing update section yields all-unknown defaults."""

        state = translate_state({}, identity=_identity())
        assert state.web.fetch is ARFirmwareWebFetch.UNKNOWN
        assert state.web.available is None
        assert state.signature.version is None


class TestLatest:
    """Tests for ARFirmwareState.latest and latest_beta."""

    @pytest.mark.parametrize(
        ("available", "current", "expected"),
        [
            (_NEWER, _OLDER, _NEWER),
            (None, _OLDER, _OLDER),
            (None, None, None),
        ],
        ids=["update", "up_to_date", "unknown"],
    )
    def test_latest(
        self,
        available: str | None,
        current: str | None,
        expected: str | None,
    ) -> None:
        """The available firmware wins, else the installed one."""

        def parse(value: str | None) -> ARFirmware | None:
            return ARFirmware.from_string(value) if value else None

        state = ARFirmwareState(
            current=parse(current),
            web=ARFirmwareWeb(
                available=parse(available), available_beta=parse(available)
            ),
        )

        assert state.latest == parse(expected)
        assert state.latest_beta == parse(expected)


def test_module_registers_source() -> None:
    """The firmware source resolves to the module callables."""

    assert (
        ARCallReg.get_callable(ARFirmwareSourceUniversal, AR_CALL_FETCH_STATE)
        is fetch_state
    )
    assert (
        ARCallReg.get_callable(
            ARFirmwareSourceUniversal, AR_CALL_TRANSLATE_STATE
        )
        is translate_state
    )
    assert (
        ARCallReg.get_callable_flag(
            ARFirmwareSourceUniversal, AR_CALL_FETCH_STATE
        )
        is False
    )
