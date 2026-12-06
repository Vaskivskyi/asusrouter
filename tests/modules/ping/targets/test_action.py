"""Tests for the ping targets action."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.const import AR_CALL_RUN_ACTION
from asusrouter.modules.action import ARActionType
from asusrouter.modules.common.status import MODIFY_KEY
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.nvram import ARNvramType
from asusrouter.modules.ping.targets import (
    ARPingTarget,
    ARPingTargetsAction,
    run_action,
)
from asusrouter.modules.ping.targets.action import _add, _normalize, _remove
from asusrouter.modules.ping.targets.source import ARPingTargetsSourceUniversal
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.identifiers.ip import IpAddress
from tests.modules.ping.targets import RAW, ip, list_callback, target


class TestNormalize:
    """Tests for _normalize."""

    @pytest.mark.parametrize("name", ["a<b", "a>b"])
    def test_replaces_unencodable_name(self, name: str) -> None:
        """A name carrying a delimiter falls back to the default name."""

        assert _normalize(target(name, "1.1.1.1")) == target(
            "target", "1.1.1.1"
        )

    def test_keeps_target_name_and_ip(self) -> None:
        """An existing target keeps its name and IP."""

        assert _normalize(target("X", "1.1.1.1")) == target("X", "1.1.1.1")

    def test_coerces_target_string_ip(self) -> None:
        """A target built with a string IP is coerced to IpAddress."""

        normalized = _normalize(ARPingTarget("X", "1.1.1.1"))  # type: ignore[arg-type]
        assert normalized == target("X", "1.1.1.1")
        assert isinstance(normalized.ip, IpAddress)

    def test_drops_target_invalid_ip(self) -> None:
        """A target with an invalid IP is dropped."""

        assert _normalize(ARPingTarget("X", "nope")) is None  # type: ignore[arg-type]

    def test_wraps_bare_ip(self) -> None:
        """A bare IP becomes a target with the default name."""

        assert _normalize(ip("9.9.9.9")) == target("target", "9.9.9.9")

    def test_wraps_ip_string(self) -> None:
        """A valid IP string is parsed into a target."""

        assert _normalize("9.9.9.9") == target("target", "9.9.9.9")

    def test_drops_invalid_string(self) -> None:
        """An invalid IP string is dropped."""

        assert _normalize("not-an-ip") is None


class TestAddRemove:
    """Tests for _add and _remove."""

    def test_add_appends_new_ip(self) -> None:
        """Add appends targets whose IP is new."""

        current = [target("A", "1.1.1.1")]
        new = [target("B", "8.8.8.8")]

        assert _add(current, new) == [
            target("A", "1.1.1.1"),
            target("B", "8.8.8.8"),
        ]

    def test_add_updates_name_on_ip_match(self) -> None:
        """Add updates the name when the IP already exists."""

        current = [target("A", "1.1.1.1")]
        new = [target("renamed", "1.1.1.1")]

        assert _add(current, new) == [target("renamed", "1.1.1.1")]

    def test_add_same_target_unchanged(self) -> None:
        """Adding an identical target leaves the list unchanged."""

        current = [target("A", "1.1.1.1")]

        assert _add(current, [target("A", "1.1.1.1")]) == current

    def test_remove_matches_ip_only(self) -> None:
        """Remove drops by IP, ignoring the name."""

        current = [target("A", "1.1.1.1"), target("B", "8.8.8.8")]
        drop = [target("whatever", "1.1.1.1")]

        assert _remove(current, drop) == [target("B", "8.8.8.8")]

    def test_add_collapses_duplicate_ips(self) -> None:
        """Add collapses pre-existing duplicate IPs (last name wins)."""

        current = [target("A", "1.1.1.1"), target("B", "1.1.1.1")]

        assert _add(current, []) == [target("B", "1.1.1.1")]

    def test_remove_collapses_duplicate_ips(self) -> None:
        """Remove collapses pre-existing duplicate IPs (last name wins)."""

        current = [target("A", "1.1.1.1"), target("B", "1.1.1.1")]

        assert _remove(current, [target("x", "8.8.8.8")]) == [
            target("B", "1.1.1.1")
        ]


class TestAction:
    """Tests for the targets action."""

    def test_normalizes_targets(self) -> None:
        """Targets, bare IPs and IP strings normalize; invalids drop."""

        action = ARPingTargetsAction(
            op=ARActionType.ADD,
            targets=[ip("9.9.9.9"), target("X", "1.1.1.1"), "8.8.8.8", "nope"],
        )
        assert action.op is ARActionType.ADD
        assert action.targets == [
            target("target", "9.9.9.9"),
            target("X", "1.1.1.1"),
            target("target", "8.8.8.8"),
        ]

    def test_accepts_single_string(self) -> None:
        """A bare IP string is treated as one target, not iterated."""

        action = ARPingTargetsAction(
            op=ARActionType.ADD, targets="192.168.55.21"
        )
        assert action.targets == [target("target", "192.168.55.21")]

    def test_accepts_single_ip(self) -> None:
        """A bare IP is treated as one target."""

        action = ARPingTargetsAction(
            op=ARActionType.ADD, targets=ip("9.9.9.9")
        )
        assert action.targets == [target("target", "9.9.9.9")]

    def test_accepts_single_target(self) -> None:
        """A bare target is treated as one target."""

        single = target("X", "1.1.1.1")
        assert ARPingTargetsAction(
            op=ARActionType.ADD, targets=single
        ).targets == [single]

    def test_defaults_to_empty(self) -> None:
        """Without targets the action carries an empty list."""

        assert ARPingTargetsAction(op=ARActionType.CLEAN).targets == []

    def test_registered(self) -> None:
        """The action resolves to the module run_action callable."""

        assert (
            ARCallReg.get_callable(
                ARPingTargetsAction(op=ARActionType.CLEAN), AR_CALL_RUN_ACTION
            )
            is run_action
        )


class TestRunAction:
    """Tests for run_action."""

    async def test_clean_skips_fetch(self) -> None:
        """Clean applies an empty list without reading the current one."""

        callback = AsyncMock(return_value={MODIFY_KEY: "1"})
        fetch_data_callback = list_callback(RAW)

        result = await run_action(
            callback,
            ARPingTargetsAction(op=ARActionType.CLEAN),
            fetch_data_callback=fetch_data_callback,
        )

        assert result.success is True
        fetch_data_callback.assert_not_awaited()
        call = callback.await_args.kwargs
        assert call["endpoint"] == AREndpoint.PUSH_DATA
        assert "action_mode" in call["request"]

    async def test_add_reads_and_applies(self) -> None:
        """Add fetches the current list, appends, then writes."""

        callback = AsyncMock(return_value={MODIFY_KEY: "1"})
        fetch_data_callback = list_callback("<A>1.1.1.1")

        result = await run_action(
            callback,
            ARPingTargetsAction(op=ARActionType.ADD, targets=[ip("8.8.8.8")]),
            fetch_data_callback=fetch_data_callback,
        )

        assert result.success is True
        fetch_data_callback.assert_awaited_once_with(
            ARNvramType.DNS_PING_LIST, force=True
        )
        request = callback.await_args.kwargs["request"]
        assert "1.1.1.1" in request
        assert "8.8.8.8" in request

    async def test_remove_reads_and_applies(self) -> None:
        """Remove fetches the current list and drops by IP."""

        callback = AsyncMock(return_value={MODIFY_KEY: "1"})
        fetch_data_callback = list_callback("<A>1.1.1.1<B>8.8.8.8")

        result = await run_action(
            callback,
            ARPingTargetsAction(
                op=ARActionType.REMOVE, targets=[ip("1.1.1.1")]
            ),
            fetch_data_callback=fetch_data_callback,
        )

        assert result.success is True
        request = callback.await_args.kwargs["request"]
        assert "1.1.1.1" not in request
        assert "8.8.8.8" in request

    async def test_add_unchanged_skips_write(self) -> None:
        """Adding an already-present target reads but does not write."""

        callback = AsyncMock()
        fetch_data_callback = list_callback("<target>9.9.9.9")

        result = await run_action(
            callback,
            ARPingTargetsAction(op=ARActionType.ADD, targets="9.9.9.9"),
            fetch_data_callback=fetch_data_callback,
        )

        assert result.success is True
        fetch_data_callback.assert_awaited_once()
        callback.assert_not_awaited()

    async def test_remove_absent_skips_write(self) -> None:
        """Removing a target that is not present does not write."""

        callback = AsyncMock()
        fetch_data_callback = list_callback("<A>1.1.1.1")

        result = await run_action(
            callback,
            ARPingTargetsAction(op=ARActionType.REMOVE, targets="8.8.8.8"),
            fetch_data_callback=fetch_data_callback,
        )

        assert result.success is True
        callback.assert_not_awaited()

    async def test_add_without_targets(self) -> None:
        """Add with no valid target skips both requests."""

        callback = AsyncMock()
        fetch_data_callback = list_callback(RAW)

        result = await run_action(
            callback,
            ARPingTargetsAction(op=ARActionType.ADD, targets=["not-an-ip"]),
            fetch_data_callback=fetch_data_callback,
        )

        assert result.success is False
        callback.assert_not_awaited()
        fetch_data_callback.assert_not_awaited()

    async def test_add_without_data_callback(self) -> None:
        """Add without a data callback fails without writing."""

        callback = AsyncMock()
        result = await run_action(
            callback,
            ARPingTargetsAction(op=ARActionType.ADD, targets=[ip("1.1.1.1")]),
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_unknown_op(self) -> None:
        """An unknown operation fails without writing."""

        callback = AsyncMock()
        result = await run_action(
            callback,
            ARPingTargetsAction(op=ARActionType.UNKNOWN),
            fetch_data_callback=list_callback(RAW),
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_modify_false(self) -> None:
        """A falsy modify flag reports failure."""

        callback = AsyncMock(return_value={MODIFY_KEY: "0"})
        result = await run_action(
            callback,
            ARPingTargetsAction(op=ARActionType.CLEAN),
        )

        assert result.success is False

    async def test_non_dict_response(self) -> None:
        """A non-dict applyapp reply reports failure."""

        callback = AsyncMock(return_value=None)
        result = await run_action(
            callback,
            ARPingTargetsAction(op=ARActionType.CLEAN),
        )

        assert result.success is False


class TestRunActionExpire:
    """Cache invalidation after a ping targets action."""

    @pytest.mark.parametrize(
        ("modified", "expected"),
        [
            (
                "1",
                [ARPingTargetsSourceUniversal, ARNvramType.DNS_PING_LIST],
            ),
            ("0", []),
        ],
        ids=["success", "failure"],
    )
    async def test_expire(self, modified: str, expected: list[Any]) -> None:
        """Only a successful write expires the targets and their list."""

        expire = AsyncMock()
        await run_action(
            AsyncMock(return_value={MODIFY_KEY: modified}),
            ARPingTargetsAction(op=ARActionType.CLEAN),
            expire_callback=expire,
        )

        assert [call.args[0] for call in expire.await_args_list] == expected


class TestActionKey:
    """Tests for the action key."""

    def test_equal_by_op_and_targets(self) -> None:
        """Actions are equal by operation and targets."""

        first = ARPingTargetsAction(op=ARActionType.ADD, targets="1.1.1.1")
        second = ARPingTargetsAction(
            op=ARActionType.ADD, targets=ip("1.1.1.1")
        )
        assert first == second
        assert hash(first) == hash(second)

    @pytest.mark.parametrize(
        "other",
        [
            pytest.param(
                {"op": ARActionType.REMOVE, "targets": "1.1.1.1"}, id="op"
            ),
            pytest.param(
                {"op": ARActionType.ADD, "targets": "8.8.8.8"}, id="ip"
            ),
            pytest.param(
                {"op": ARActionType.ADD, "targets": target("X", "1.1.1.1")},
                id="name",
            ),
        ],
    )
    def test_not_equal(self, other: dict[str, Any]) -> None:
        """A differing operation, IP or name makes actions unequal."""

        action = ARPingTargetsAction(op=ARActionType.ADD, targets="1.1.1.1")
        assert action != ARPingTargetsAction(**other)

    def test_repr_redacts_names(self) -> None:
        """Target names do not show in the repr."""

        action = ARPingTargetsAction(
            op=ARActionType.ADD, targets=target("Home NAS", "1.1.1.1")
        )
        assert "Home NAS" not in repr(action)
