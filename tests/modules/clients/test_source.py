"""Tests for the clients source."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import importlib
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from asusrouter.modules.clients import (
    ARClient,
    ARClientConnection,
    ARClientsSource,
    fetch_state,
    source as clients_source,
    translate_state,
)
from asusrouter.modules.common.parental_control import ARParentalControlType
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.endpoint.hooks import ARHook
from asusrouter.modules.source import ARDataSource
from asusrouter.tools.identifiers import MacAddress
from tests.helpers import make_identity

_ROUTER = "AA:BB:CC:00:00:01"
_C1 = "AA:BB:CC:00:00:11"
_C2 = "AA:BB:CC:00:00:22"
_C3 = "AA:BB:CC:00:00:33"
_SINCE = datetime(2026, 12, 29, 8, tzinfo=UTC)
_RAW = {"get_clientlist": {_C1: {"mac": _C1, "isOnline": "1", "isWL": "0"}}}


class TestSource:
    """Tests for ARClientsSource."""

    def test_is_data_source_all_equal(self) -> None:
        """Instances subclass ARDataSource and compare equal."""

        assert issubclass(ARClientsSource, ARDataSource)
        assert ARClientsSource() == ARClientsSource()
        assert hash(ARClientsSource()) == hash(ARClientsSource())

    def test_not_equal_other_type(self) -> None:
        """Comparison to a non-source is not equal."""

        assert ARClientsSource() != "x"

    def test_repr(self) -> None:
        """Repr identifies the source."""

        assert repr(ARClientsSource()) == "<ARClientsSource>"


class TestFetchState:
    """Tests for fetch_state."""

    async def test_fetches_hooks_and_rules(self) -> None:
        """The two hooks and the rule lists come in one request."""

        raw = {"get_clientlist": {}}
        callback = AsyncMock(return_value=raw)

        result = await fetch_state(callback, ARClientsSource())

        assert result is raw
        assert callback.await_args is not None
        kwargs = callback.await_args.kwargs
        assert kwargs["endpoint"] == AREndpoint.FETCH_DATA
        assert kwargs["request"] == (
            "hook=get_clientlist();get_clientlist_from_json_database();"
            "nvram_get(MULTIFILTER_MAC);nvram_get(MULTIFILTER_ENABLE)"
        )


class TestTranslateState:
    """Tests for translate_state."""

    def test_builds_clients(self) -> None:
        """The raw reply is built into clients."""

        result = translate_state(_RAW, identity=make_identity(mac=_ROUTER))

        assert result[MacAddress(_C1)].online is True

    def test_without_identity(self) -> None:
        """Builds even without an identity (no router to exclude)."""

        assert MacAddress(_C1) in translate_state(_RAW)

    def test_vanished_client_kept_offline(self) -> None:
        """A client of the previous result that vanished is kept, offline."""

        previous = {
            MacAddress(_C2): ARClient(
                mac=MacAddress(_C2),
                online=True,
                connection=ARClientConnection(),
            )
        }

        result = translate_state(_RAW, previous=previous)

        kept = result[MacAddress(_C2)]
        assert kept.online is False
        assert kept.connection is None
        assert kept.reported is False
        assert previous[MacAddress(_C2)].online is True

    def test_current_client_wins_over_previous(self) -> None:
        """A client in the reply replaces its previous state."""

        previous = {
            MacAddress(_C1): ARClient(mac=MacAddress(_C1), reported=False)
        }

        result = translate_state(_RAW, previous=previous)

        assert result[MacAddress(_C1)].online is True
        assert result[MacAddress(_C1)].reported is True

    @pytest.mark.parametrize(
        "data",
        [
            pytest.param(None, id="no_reply"),
            pytest.param({}, id="no_live_list"),
            pytest.param({ARHook.CLIENTLIST: "broken"}, id="broken_live_list"),
        ],
    )
    def test_failed_read_keeps_previous(self, data: Any) -> None:
        """A reply without the live list keeps the previous clients."""

        previous = {
            MacAddress(_C1): ARClient(mac=MacAddress(_C1), online=True)
        }

        assert translate_state(data, previous=previous) is previous

    def test_empty_live_list_marks_offline(self) -> None:
        """An empty live list is a real reply, clients go offline."""

        previous = {
            MacAddress(_C1): ARClient(mac=MacAddress(_C1), online=True)
        }

        result = translate_state({ARHook.CLIENTLIST: {}}, previous=previous)

        assert result[MacAddress(_C1)].online is False

    def test_non_dict_previous_ignored(self) -> None:
        """A missing previous result adds nothing."""

        assert list(translate_state(_RAW, previous=None)) == [MacAddress(_C1)]

    @pytest.mark.parametrize(
        ("old", "new", "kept"),
        [
            pytest.param(60, 90, True, id="grown"),
            pytest.param(60, 60, True, id="stands still"),
            pytest.param(60, 51, True, id="jitter"),
            pytest.param(60, 50, False, id="reconnected"),
            pytest.param(None, 60, False, id="first"),
            pytest.param(60, None, False, id="gone"),
        ],
    )
    def test_connected_since_kept(
        self,
        monkeypatch: pytest.MonkeyPatch,
        old: int | None,
        new: int | None,
        kept: bool,
    ) -> None:
        """The start is kept until the connection duration starts over."""

        mac = MacAddress(_C1)

        def _clients(
            since: datetime, seconds: int | None
        ) -> dict[MacAddress, ARClient]:
            """Create an online client with the reported duration."""

            connection = ARClientConnection(
                connected_since=since,
                duration=(
                    None if seconds is None else timedelta(seconds=seconds)
                ),
            )
            return {mac: ARClient(mac=mac, connection=connection)}

        later = _SINCE + timedelta(seconds=30)
        monkeypatch.setattr(
            clients_source, "build_clients", lambda *_: _clients(later, new)
        )

        connection = translate_state(_RAW, previous=_clients(_SINCE, old))[
            mac
        ].connection

        assert connection is not None
        assert connection.connected_since == (_SINCE if kept else later)

    @pytest.mark.parametrize(
        ("old", "new"),
        [(None, ARClientConnection()), (ARClientConnection(), None)],
        ids=["came online", "went offline"],
    )
    def test_connected_since_without_connection(
        self,
        monkeypatch: pytest.MonkeyPatch,
        old: ARClientConnection | None,
        new: ARClientConnection | None,
    ) -> None:
        """A client without a connection on either read is left as is."""

        mac = MacAddress(_C1)
        monkeypatch.setattr(
            clients_source,
            "build_clients",
            lambda *_: {mac: ARClient(mac=mac, connection=new)},
        )

        result = translate_state(
            _RAW, previous={mac: ARClient(mac=mac, connection=old)}
        )

        assert result[mac].connection == new

    def test_parental_control_rule_types(self) -> None:
        """Each client gets its configured rule type, None without a rule."""

        raw = {
            "get_clientlist": {
                _C1: {"mac": _C1, "isOnline": "1", "isWL": "0"},
            },
            "get_clientlist_from_json_database": {
                _C2: {"mac": _C2, "amesh_isRe": "0"},
                _C3: {"mac": _C3, "amesh_isRe": "0"},
            },
            "MULTIFILTER_MAC": f"{_C1}&#62{_C2}",
            "MULTIFILTER_ENABLE": "2&#620",
        }

        result = translate_state(raw, identity=make_identity(mac=_ROUTER))

        assert result[MacAddress(_C1)].parental_control is (
            ARParentalControlType.BLOCK
        )
        assert result[MacAddress(_C2)].parental_control is (
            ARParentalControlType.DISABLE
        )
        assert result[MacAddress(_C3)].parental_control is None

    @pytest.mark.parametrize(
        ("rules", "expected"),
        [
            ({}, None),
            (
                {"MULTIFILTER_MAC": _C2, "MULTIFILTER_ENABLE": "1"},
                ARParentalControlType.TIME,
            ),
        ],
        ids=["removed", "changed"],
    )
    def test_kept_client_rule_refreshed(
        self, rules: dict[str, str], expected: ARParentalControlType | None
    ) -> None:
        """A kept offline client takes its rule from the current reply."""

        previous = {
            MacAddress(_C2): ARClient(
                mac=MacAddress(_C2),
                parental_control=ARParentalControlType.BLOCK,
            )
        }

        result = translate_state({**_RAW, **rules}, previous=previous)

        assert result[MacAddress(_C2)].parental_control is expected


def test_registers_callable(monkeypatch: pytest.MonkeyPatch) -> None:
    """Importing the module registers the clients source."""

    mock_register = Mock()
    monkeypatch.setattr(
        "asusrouter.registry.ARCallableRegistry.register_source",
        mock_register,
    )

    module = importlib.reload(clients_source)

    mock_register.assert_called_once_with(
        module.ARClientsSource,
        fetch_state=module.fetch_state,
        translate_state=module.translate_state,
    )
