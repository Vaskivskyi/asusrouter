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
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.endpoint.hooks import ARHook
from asusrouter.modules.source import ARDataSource
from asusrouter.modules.support.flag import ARSupportType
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

    @pytest.mark.parametrize(
        ("identity", "radio"),
        [
            pytest.param(None, True, id="no_identity"),
            pytest.param(make_identity(), True, id="unknown"),
            pytest.param(
                make_identity(support={ARSupportType.AIMESH: True}),
                True,
                id="aimesh",
            ),
            pytest.param(
                make_identity(support={ARSupportType.AIMESH: False}),
                False,
                id="no_aimesh",
            ),
        ],
    )
    async def test_fetches_hooks_and_rules(
        self, identity: ARDeviceIdentity | None, radio: bool
    ) -> None:
        """One request for all, the radio list only with AiMesh."""

        raw = {"get_clientlist": {}}
        callback = AsyncMock(return_value=raw)

        result = await fetch_state(
            callback, ARClientsSource(), identity=identity
        )

        assert result is raw
        assert callback.await_args is not None
        kwargs = callback.await_args.kwargs
        assert kwargs["endpoint"] == AREndpoint.FETCH_DATA
        assert kwargs["request"] == (
            "hook=get_clientlist();get_clientlist_from_json_database();"
            "nvram_get(MULTIFILTER_MAC);nvram_get(MULTIFILTER_ENABLE)"
            + (";get_allclientlist()" if radio else "")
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


class TestOfflineSince:
    """Tests for the start of the offline state."""

    def _read(self, online: bool, previous: Any) -> dict[MacAddress, ARClient]:
        """Translate one read of a wired client."""

        raw = {ARHook.CLIENTLIST: {_C1: {"isOnline": online, "isWL": "0"}}}
        return translate_state(raw, previous=previous)

    def test_set_once_and_cleared(self) -> None:
        """The first offline read sets it, later ones keep it."""

        mac = MacAddress(_C1)
        online = self._read(True, None)
        left = self._read(False, online)
        later = self._read(False, left)
        back = self._read(True, later)

        assert online[mac].offline_since is None
        assert left[mac].offline_since is not None
        assert later[mac].offline_since == left[mac].offline_since
        assert back[mac].offline_since is None

    def test_unknown_on_first_read(self) -> None:
        """A client that was never seen online has no start."""

        first = self._read(False, None)

        assert first[MacAddress(_C1)].offline_since is None
        assert self._read(False, first)[MacAddress(_C1)].offline_since is None

    def test_vanished_client(self) -> None:
        """A client missing in the reply is offline from then on."""

        previous = self._read(True, None)
        result = translate_state({ARHook.CLIENTLIST: {}}, previous=previous)

        assert result[MacAddress(_C1)].offline_since is not None


class TestStaleClient:
    """Tests for clients the firmware marks online after they left."""

    def _return(
        self,
        radio: Any,
        *,
        minutes: float | None = 2,
        live: dict[str, Any] | None = None,
        database: dict[str, Any] | None = None,
    ) -> ARClient:
        """Read a client as online some minutes after it left."""

        mac = MacAddress(_C1)
        since = (
            None
            if minutes is None
            else datetime.now(UTC) - timedelta(minutes=minutes)
        )
        raw = {
            ARHook.CLIENTLIST: {
                _C1: {"isOnline": "1", "isWL": "2", **(live or {})}
            },
            ARHook.CLIENTLIST_DATABASE: {_C1: database or {}},
            ARHook.ALLCLIENTLIST: radio,
        }
        client = translate_state(
            raw, previous={mac: ARClient(mac=mac, offline_since=since)}
        )[mac]
        assert client.online is (client.connection is not None)
        assert client.offline_since == (None if client.online else since)
        return client

    def test_not_on_a_radio_stays_offline(self) -> None:
        """A client no radio lists did not come back."""

        assert self._return({_ROUTER: {"5G": {_C2: {}}}}).online is False

    @pytest.mark.parametrize("radio", ["2G", "5G", "5G_1", "6G_1"])
    def test_on_a_radio_is_back(self, radio: str) -> None:
        """A client on any radio of any node is back at once."""

        listed = {_ROUTER: {"2G": {_C2: {}}}, _C3: {radio: {_C1: {}}}}

        assert self._return(listed).online is True

    def test_wired_list_is_no_radio(self) -> None:
        """The wired clients of a node do not count."""

        listed = {_ROUTER: {"2G": {_C2: {}}, "wired_mac": {_C1: {}}}}

        assert self._return(listed).online is False

    @pytest.mark.parametrize(
        ("live", "database"),
        [
            ({"mlo_links": {"5G1": {"mac": _C3}}}, {}),
            ({}, {"mlo": "0", "mlo_5G_mac": _C3}),
        ],
        ids=["live", "database"],
    )
    def test_mlo_link_on_a_radio_is_back(
        self, live: dict[str, Any], database: dict[str, Any]
    ) -> None:
        """An MLO client is listed with the MACs of its links."""

        listed = {_ROUTER: {"5G_1": {_C3: {}}}}

        assert (
            self._return(listed, live=live, database=database).online is True
        )

    @pytest.mark.parametrize(
        "radio",
        [
            None,
            "broken",
            {},
            {_ROUTER: "broken"},
            {_ROUTER: {"5G": "broken"}},
            {_ROUTER: {"5G": {}}},
            {_ROUTER: {"5G": {"broken": {}}}},
        ],
    )
    def test_no_radio_data_changes_nothing(self, radio: Any) -> None:
        """Without a usable radio list the online flag decides."""

        assert self._return(radio).online is True

    @pytest.mark.parametrize(
        ("minutes", "online"), [(5.9, False), (6.1, True), (None, True)]
    )
    def test_only_shortly_after_leaving(
        self, minutes: float | None, online: bool
    ) -> None:
        """A later return counts at once."""

        listed = {_ROUTER: {"5G": {_C2: {}}}}

        assert self._return(listed, minutes=minutes).online is online

    def test_wired_client_is_back(self) -> None:
        """A wired client is on no radio."""

        listed = {_ROUTER: {"5G": {_C2: {}}}}

        assert self._return(listed, live={"isWL": "0"}).online is True

    def test_online_client_is_never_marked_offline(self) -> None:
        """A client missing in the radio list stays online."""

        mac = MacAddress(_C1)
        raw = {
            ARHook.CLIENTLIST: {_C1: {"isOnline": "1", "isWL": "2"}},
            ARHook.ALLCLIENTLIST: {_ROUTER: {"5G": {_C2: {}}}},
        }

        result = translate_state(
            raw, previous={mac: ARClient(mac=mac, online=True)}
        )

        assert result[mac].online is True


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
