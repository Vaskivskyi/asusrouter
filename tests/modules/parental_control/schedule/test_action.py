"""Tests for the parental control action."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.const import AR_CALL_RUN_ACTION
from asusrouter.modules.clients.source import ARClientsSourceUniversal
from asusrouter.modules.parental_control.enums import (
    ARParentalControlCapability,
    ARParentalControlCommand,
    ARParentalControlField,
    ARParentalControlScheduleMode,
    ARParentalControlType,
)
from asusrouter.modules.parental_control.schedule.action import (
    DEFAULT_MAX_ENTRIES,
    DEFAULT_MAX_RULES,
    ARParentalControlAction,
    _max_entries,
    _max_rules,
    _spec_matches,
    run_action,
)
from asusrouter.modules.parental_control.schedule.source import (
    PC_REQUEST,
    ARParentalControlSourceUniversal,
)
from asusrouter.modules.parental_control.schedule.timemap import (
    DEFAULT_TIMEMAP,
    WEEKDAYS,
    ARScheduleEntry,
)
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.identifiers import MacAddress
from tests.helpers import pushed_payload, service_poster

_F = ARParentalControlField
_T = ARParentalControlType
_C = ARParentalControlCommand


def _rule(mac: str, name: str, type_: ARParentalControlType) -> dict[Any, Any]:
    """Build a complete rule dict."""

    return {
        _F.MAC: MacAddress.from_value(mac),
        _F.NAME: name,
        _F.TYPE: type_,
        _F.TIMEMAP: "W01E21000700",
    }


RULE_A = _rule("AA:AA:AA:AA:AA:AA", "A", _T.BLOCK)
RULE_B = _rule("BB:BB:BB:BB:BB:BB", "B", _T.TIME)
# Same MAC as RULE_A, different name - a duplicate as far as the device cares
RULE_A_DUP = _rule("AA:AA:AA:AA:AA:AA", "A-again", _T.DISABLE)


def _data(rules: list[dict[Any, Any]] | None) -> AsyncMock:
    """Build a get-data callback for the given current rules."""

    # The action reads the rules, not their keys
    payload = None if rules is None else {_F.RULES: dict(enumerate(rules))}
    return AsyncMock(return_value={ARParentalControlSourceUniversal: payload})


def _capability_identity(
    capability: ARParentalControlCapability, value: Any
) -> Any:
    """Build a stand-in identity exposing one parental control capability."""

    return SimpleNamespace(
        support={
            ARSupportType.PARENTAL_CONTROL_CAPABILITIES: {capability: value}
        }
    )


class TestState:
    """Rules-engine master toggle."""

    @pytest.mark.parametrize(("state", "expected"), [(True, 1), (False, 0)])
    async def test_toggle(self, state: bool, expected: int) -> None:
        """A STATE command sets MULTIFILTER_ALL and restarts the firewall."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(command=_C.STATE, state=state)
        result = await run_action(callback, action)

        payload = pushed_payload(callback)
        assert payload["rc_service"] == "restart_firewall"
        assert payload["MULTIFILTER_ALL"] == expected
        assert result.success is True

    async def test_missing_state(self) -> None:
        """A STATE command without a state does nothing."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(command=_C.STATE)
        result = await run_action(callback, action)

        assert result.success is False
        callback.assert_not_awaited()


class TestRules:
    """Rule mutation commands."""

    async def test_unknown_command(self) -> None:
        """An unknown command is rejected without a push."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(command=_C.UNKNOWN)
        result = await run_action(callback, action)

        assert result.success is False
        callback.assert_not_awaited()

    async def test_add(self) -> None:
        """ADD prepends the new rule to the fetched rules."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(command=_C.ADD, rules=[RULE_B])
        result = await run_action(
            callback, action, fetch_data_callback=_data([RULE_A])
        )

        assert pushed_payload(callback)["MULTIFILTER_MAC"] == (
            "BB:BB:BB:BB:BB:BB>AA:AA:AA:AA:AA:AA"
        )
        assert result.success is True

    async def test_add_replaces_existing_mac(self) -> None:
        """An added rule wins over an existing rule for the same MAC."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(command=_C.ADD, rules=[RULE_A_DUP])
        await run_action(callback, action, fetch_data_callback=_data([RULE_A]))

        payload = pushed_payload(callback)
        assert payload["MULTIFILTER_MAC"] == "AA:AA:AA:AA:AA:AA"
        assert payload["MULTIFILTER_DEVICENAME"] == "A-again"

    async def test_add_without_data_callback(self) -> None:
        """ADD needs the current rules; missing callback fails."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(command=_C.ADD, rules=[RULE_A])
        result = await run_action(callback, action)

        assert result.success is False
        callback.assert_not_awaited()

    async def test_add_bad_fetch(self) -> None:
        """A non-dict fetch result fails the action."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(command=_C.ADD, rules=[RULE_A])
        result = await run_action(
            callback, action, fetch_data_callback=AsyncMock(return_value="x")
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_add_none_data(self) -> None:
        """A None source payload refuses, never overwriting unread rules."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(command=_C.ADD, rules=[RULE_A])
        result = await run_action(
            callback, action, fetch_data_callback=_data(None)
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_add_empty_noop(self) -> None:
        """ADD with no rules is a no-op."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(command=_C.ADD)
        result = await run_action(
            callback, action, fetch_data_callback=_data([])
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_add_incomplete_rejected(self) -> None:
        """ADD refuses a rule without a valid MAC or type."""

        callback = service_poster("restart_firewall")
        data = _data([])
        action = ARParentalControlAction(
            command=_C.ADD, rules=[{_F.NAME: "nope"}]
        )
        result = await run_action(callback, action, fetch_data_callback=data)

        assert result.success is False
        callback.assert_not_awaited()
        data.assert_not_awaited()

    async def test_add_unknown_type_rejected(self) -> None:
        """ADD refuses a rule whose type does not resolve."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(
            command=_C.ADD,
            rules=[{_F.MAC: MacAddress.from_value("AA:AA:AA:AA:AA:AA")}],
        )
        result = await run_action(
            callback, action, fetch_data_callback=_data([])
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_set(self) -> None:
        """SET writes exactly the given rules."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(
            command=_C.SET, rules=[RULE_A, RULE_B]
        )
        result = await run_action(callback, action)

        assert pushed_payload(callback)["MULTIFILTER_MAC"] == (
            "AA:AA:AA:AA:AA:AA>BB:BB:BB:BB:BB:BB"
        )
        assert result.success is True

    async def test_set_empty_clears(self) -> None:
        """SET with no rules clears the lists."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(command=_C.SET)
        result = await run_action(callback, action)

        assert pushed_payload(callback)["MULTIFILTER_MAC"] == ""
        assert result.success is True

    async def test_set_incomplete_rejected(self) -> None:
        """SET refuses a list containing an incomplete rule."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(
            command=_C.SET, rules=[RULE_A, {_F.NAME: "bad"}]
        )
        result = await run_action(callback, action)

        assert result.success is False
        callback.assert_not_awaited()

    async def test_remove(self) -> None:
        """REMOVE drops rules matching a MAC-only spec."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(
            command=_C.REMOVE,
            rules=[{_F.MAC: MacAddress.from_value("AA:AA:AA:AA:AA:AA")}],
        )
        result = await run_action(
            callback, action, fetch_data_callback=_data([RULE_A, RULE_B])
        )

        assert (
            pushed_payload(callback)["MULTIFILTER_MAC"] == "BB:BB:BB:BB:BB:BB"
        )
        assert result.success is True

    async def test_remove_no_specs(self) -> None:
        """REMOVE with only empty specs fails without fetching."""

        callback = service_poster("restart_firewall")
        data = _data([RULE_A])
        action = ARParentalControlAction(command=_C.REMOVE, rules=[{}])
        result = await run_action(callback, action, fetch_data_callback=data)

        assert result.success is False
        callback.assert_not_awaited()
        data.assert_not_awaited()

    async def test_remove_without_data_callback(self) -> None:
        """REMOVE needs the current rules; missing callback fails."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(
            command=_C.REMOVE,
            rules=[{_F.MAC: MacAddress.from_value("AA:AA:AA:AA:AA:AA")}],
        )
        result = await run_action(callback, action)

        assert result.success is False
        callback.assert_not_awaited()


_MAC_C = "CC:CC:CC:CC:CC:CC"
_MAC_D = "DD:DD:DD:DD:DD:DD"


def _spec(mac: str, type_: Any, name: str | None = None) -> dict[Any, Any]:
    """Build a MODE spec."""

    spec: dict[Any, Any] = {_F.MAC: mac, _F.TYPE: type_}
    if name is not None:
        spec[_F.NAME] = name
    return spec


async def _run_mode(
    specs: list[dict[Any, Any]], current: list[dict[Any, Any]] | None
) -> tuple[AsyncMock, Any]:
    """Run a MODE action against the given current rules."""

    callback = service_poster("restart_firewall")
    action = ARParentalControlAction(command=_C.MODE, rules=specs)
    result = await run_action(
        callback, action, fetch_data_callback=_data(current)
    )
    return callback, result


class TestMode:
    """MODE command: set the rule type of the given MACs."""

    async def test_existing_rule_keeps_name_and_schedule(self) -> None:
        """Only the type of an existing rule changes."""

        callback, result = await _run_mode(
            [_spec("AA:AA:AA:AA:AA:AA", _T.DISABLE)], [RULE_A, RULE_B]
        )

        payload = pushed_payload(callback)
        assert payload["MULTIFILTER_MAC"] == (
            "AA:AA:AA:AA:AA:AA>BB:BB:BB:BB:BB:BB"
        )
        assert payload["MULTIFILTER_DEVICENAME"] == "A>B"
        assert payload["MULTIFILTER_ENABLE"] == "0>1"
        assert payload["MULTIFILTER_MACFILTER_DAYTIME_V2"] == (
            "W01E21000700>W01E21000700"
        )
        assert result.success is True

    async def test_new_rule_appended_with_default_schedule(self) -> None:
        """A MAC without a rule gets one with the firmware schedule."""

        callback, _ = await _run_mode(
            [_spec(_MAC_C, _T.BLOCK, "Tablet")], [RULE_A]
        )

        payload = pushed_payload(callback)
        assert payload["MULTIFILTER_MAC"] == f"AA:AA:AA:AA:AA:AA>{_MAC_C}"
        assert payload["MULTIFILTER_DEVICENAME"] == "A>Tablet"
        assert payload["MULTIFILTER_ENABLE"] == "2>2"
        assert payload["MULTIFILTER_MACFILTER_DAYTIME_V2"] == (
            f"W01E21000700>{DEFAULT_TIMEMAP}"
        )

    async def test_new_rule_named_by_mac(self) -> None:
        """A new rule without a name is named by its MAC."""

        callback, _ = await _run_mode([_spec(_MAC_C.lower(), _T.TIME)], [])

        assert pushed_payload(callback)["MULTIFILTER_DEVICENAME"] == _MAC_C

    async def test_disable_without_rule_creates_none(self) -> None:
        """DISABLE for a MAC without a rule adds nothing."""

        callback, _ = await _run_mode([_spec(_MAC_C, _T.DISABLE)], [RULE_A])

        assert (
            pushed_payload(callback)["MULTIFILTER_MAC"] == "AA:AA:AA:AA:AA:AA"
        )

    async def test_multiple_macs_one_push(self) -> None:
        """Several MACs change in one list rewrite and one restart."""

        callback, _ = await _run_mode(
            [
                _spec("BB:BB:BB:BB:BB:BB", _T.BLOCK),
                _spec(_MAC_C, _T.BLOCK),
                _spec(_MAC_D, _T.BLOCK),
            ],
            [RULE_A, RULE_B],
        )

        callback.assert_awaited_once()
        payload = pushed_payload(callback)
        assert payload["MULTIFILTER_MAC"] == (
            f"AA:AA:AA:AA:AA:AA>BB:BB:BB:BB:BB:BB>{_MAC_C}>{_MAC_D}"
        )
        assert payload["MULTIFILTER_ENABLE"] == "2>2>2>2"

    async def test_first_spec_per_mac_wins(self) -> None:
        """A repeated MAC takes the type of its first spec."""

        callback, _ = await _run_mode(
            [
                _spec("AA:AA:AA:AA:AA:AA", _T.TIME),
                _spec("aa:aa:aa:aa:aa:aa", _T.DISABLE),
            ],
            [RULE_A],
        )

        assert pushed_payload(callback)["MULTIFILTER_ENABLE"] == "1"

    @pytest.mark.parametrize(
        "specs",
        [
            [],
            [{_F.MAC: _MAC_C}],
            [_spec(_MAC_C, _T.UNKNOWN)],
            [_spec("not-a-mac", _T.BLOCK)],
            [_spec(_MAC_C, _T.BLOCK), {_F.TYPE: _T.BLOCK}],
        ],
    )
    async def test_bad_specs_rejected(self, specs: list[Any]) -> None:
        """Any spec without a MAC or type rejects the whole action."""

        callback, result = await _run_mode(specs, [RULE_A])

        assert result.success is False
        callback.assert_not_awaited()

    async def test_unreadable_rules_rejected(self) -> None:
        """MODE needs the current rules; a missing callback fails."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(
            command=_C.MODE, rules=[_spec(_MAC_C, _T.BLOCK)]
        )
        result = await run_action(callback, action)

        assert result.success is False
        callback.assert_not_awaited()

    async def test_new_rule_over_limit_rejected(self) -> None:
        """A new rule past the device rule limit is rejected."""

        callback, result = await _run_mode(
            [_spec(_MAC_C, _T.BLOCK)], _rules(DEFAULT_MAX_RULES)
        )

        assert result.success is False
        callback.assert_not_awaited()


class TestExpire:
    """Cache expiry after a successful action."""

    async def test_expire_on_success(self) -> None:
        """A successful action expires the source and its nvram items."""

        callback = service_poster("restart_firewall")
        expire = AsyncMock()
        action = ARParentalControlAction(command=_C.STATE, state=True)
        await run_action(callback, action, expire_callback=expire)

        expired = {call.args[0] for call in expire.await_args_list}
        assert ARParentalControlSourceUniversal in expired
        # Clients carry the rule types and the master-gated internet mode
        assert ARClientsSourceUniversal in expired
        assert set(PC_REQUEST) <= expired

    async def test_no_expire_on_failure(self) -> None:
        """A failed action leaves the cache untouched."""

        callback = AsyncMock(return_value=None)
        expire = AsyncMock()
        action = ARParentalControlAction(command=_C.STATE, state=True)
        await run_action(callback, action, expire_callback=expire)

        expire.assert_not_awaited()


def _rules(count: int) -> list[dict[Any, Any]]:
    """Build `count` complete rules with distinct MACs."""

    return [
        _rule(f"AA:AA:AA:AA:AA:{index:02X}", f"r{index}", _T.BLOCK)
        for index in range(count)
    ]


class TestMaxRules:
    """The per-device rule limit from identity support."""

    def test_default_without_identity(self) -> None:
        """Absent identity falls back to the firmware default."""

        assert _max_rules(None) == DEFAULT_MAX_RULES

    def test_default_when_unreported(self) -> None:
        """A zero/absent support flag falls back to the default."""

        assert (
            _max_rules(
                _capability_identity(ARParentalControlCapability.MAX_RULES, 0)
            )
            == DEFAULT_MAX_RULES
        )

    def test_reported_limit(self) -> None:
        """A reported flag overrides the default."""

        assert (
            _max_rules(
                _capability_identity(
                    ARParentalControlCapability.MAX_RULES, "32"
                )
            )
            == 32
        )

    async def test_set_over_limit_rejected(self) -> None:
        """SET beyond the limit is rejected without a push."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(command=_C.SET, rules=_rules(3))
        result = await run_action(
            callback,
            action,
            identity=_capability_identity(
                ARParentalControlCapability.MAX_RULES, 2
            ),
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_set_at_limit_allowed(self) -> None:
        """SET exactly at the limit is applied."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(command=_C.SET, rules=_rules(2))
        result = await run_action(
            callback,
            action,
            identity=_capability_identity(
                ARParentalControlCapability.MAX_RULES, 2
            ),
        )

        assert result.success is True

    async def test_add_over_limit_rejected(self) -> None:
        """ADD that grows the list past the limit is rejected."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(command=_C.ADD, rules=[RULE_B])
        result = await run_action(
            callback,
            action,
            fetch_data_callback=_data(_rules(2)),
            identity=_capability_identity(
                ARParentalControlCapability.MAX_RULES, 2
            ),
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_remove_ignores_limit(self) -> None:
        """REMOVE never trips the limit even from an over-limit saved list."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(
            command=_C.REMOVE, rules=[{_F.NAME: "r0"}]
        )
        result = await run_action(
            callback,
            action,
            fetch_data_callback=_data(_rules(3)),
            identity=_capability_identity(
                ARParentalControlCapability.MAX_RULES, 2
            ),
        )

        assert result.success is True


def _windowed_rule(mac: str, windows: int) -> dict[Any, Any]:
    """Build a TIME rule whose schedule holds `windows` entries."""

    return {
        _F.MAC: MacAddress.from_value(mac),
        _F.NAME: mac,
        _F.TYPE: _T.TIME,
        _F.SCHEDULE: [ARScheduleEntry(days=WEEKDAYS)] * windows,
    }


class TestMaxEntries:
    """The total schedule-window limit from identity support."""

    def test_default_without_identity(self) -> None:
        """Absent identity falls back to the firmware default."""

        assert _max_entries(None) == DEFAULT_MAX_ENTRIES

    def test_reported_limit(self) -> None:
        """A reported flag overrides the default."""

        assert (
            _max_entries(
                _capability_identity(
                    ARParentalControlCapability.MAX_ENTRIES, "64"
                )
            )
            == 64
        )

    async def test_over_limit_rejected(self) -> None:
        """SET whose windows exceed the total limit is rejected."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(
            command=_C.SET, rules=[_windowed_rule("AA:AA:AA:AA:AA:AA", 3)]
        )
        result = await run_action(
            callback,
            action,
            identity=_capability_identity(
                ARParentalControlCapability.MAX_ENTRIES, 2
            ),
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_summed_across_rules(self) -> None:
        """Windows are summed over every rule, not counted per rule."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(
            command=_C.SET,
            rules=[
                _windowed_rule("AA:AA:AA:AA:AA:AA", 2),
                _windowed_rule("BB:BB:BB:BB:BB:BB", 2),
            ],
        )
        result = await run_action(
            callback,
            action,
            identity=_capability_identity(
                ARParentalControlCapability.MAX_ENTRIES, 3
            ),
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_at_limit_allowed(self) -> None:
        """SET exactly at the total window limit is applied."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(
            command=_C.SET, rules=[_windowed_rule("AA:AA:AA:AA:AA:AA", 2)]
        )
        result = await run_action(
            callback,
            action,
            identity=_capability_identity(
                ARParentalControlCapability.MAX_ENTRIES, 2
            ),
        )

        assert result.success is True


_ONLINE_RULE = {
    _F.MAC: MacAddress.from_value("CC:CC:CC:CC:CC:CC"),
    _F.NAME: "online",
    _F.TYPE: _T.TIME,
    _F.MODE: ARParentalControlScheduleMode.ONLINE,
    _F.TIMEMAP: "M13E17002100",
}


class TestScheduleModeSupport:
    """Gating online-mode rules on `PC_SCHED_V3` support."""

    @pytest.mark.parametrize(
        ("version", "rule", "success"),
        [
            (None, _ONLINE_RULE, False),
            (1, _ONLINE_RULE, False),
            (3, _ONLINE_RULE, True),
            (None, RULE_A, True),
        ],
        ids=["online-no-support", "online-old", "online-v3", "offline"],
    )
    async def test_gate(
        self, version: int | None, rule: dict[Any, Any], success: bool
    ) -> None:
        """Online rules need version 3+; offline rules always apply."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(command=_C.SET, rules=[rule])
        identity = (
            None
            if version is None
            else _capability_identity(
                ARParentalControlCapability.SCHED_VERSION, version
            )
        )
        result = await run_action(callback, action, identity=identity)

        assert result.success is success
        assert callback.await_count == int(success)

    async def test_online_timemap_pushed(self) -> None:
        """A supported online rule pushes its timemap unchanged."""

        callback = service_poster("restart_firewall")
        action = ARParentalControlAction(command=_C.SET, rules=[_ONLINE_RULE])
        await run_action(
            callback,
            action,
            identity=_capability_identity(
                ARParentalControlCapability.SCHED_VERSION, 3
            ),
        )

        assert pushed_payload(callback)[
            "MULTIFILTER_MACFILTER_DAYTIME_V2"
        ] == ("M13E17002100")


class TestSpecMatches:
    """Direct tests for the removal spec matcher."""

    def test_empty_spec_never_matches(self) -> None:
        """An empty spec must not match any rule."""

        assert _spec_matches({}, RULE_A) is False

    def test_partial_spec_wildcards(self) -> None:
        """A spec matches on only the fields it sets."""

        spec = {_F.TYPE: _T.BLOCK}
        assert _spec_matches(spec, RULE_A) is True
        assert _spec_matches(spec, RULE_B) is False

    def test_plain_field_spec(self) -> None:
        """A spec on a plain field matches by string, absent reads as blank."""

        assert _spec_matches({_F.NAME: "A"}, RULE_A) is True
        assert _spec_matches({_F.NAME: "A"}, {_F.MAC: RULE_A[_F.MAC]}) is False


def test_action_is_registered() -> None:
    """The action resolves its run_action via the registry."""

    action = ARParentalControlAction(command=_C.STATE, state=True)
    assert ARCallReg.get_callable(action, AR_CALL_RUN_ACTION) is run_action


class TestActionKey:
    """Tests for the action key."""

    def test_equal_by_rules(self) -> None:
        """Actions are equal by command, state and normalized rules."""

        rule = {ARParentalControlField.MAC: "AA:BB:CC:DD:EE:01"}
        lower = {ARParentalControlField.MAC: "aa:bb:cc:dd:ee:01"}
        first = ARParentalControlAction(
            command=ARParentalControlCommand.REMOVE, rules=[rule]
        )
        second = ARParentalControlAction(
            command=ARParentalControlCommand.REMOVE, rules=[lower]
        )
        assert first == second
        assert hash(first) == hash(second)
        assert first != ARParentalControlAction(
            command=ARParentalControlCommand.ADD, rules=[rule]
        )

    def test_repr_redacts_rule_text(self) -> None:
        """Rule names do not show in the repr."""

        action = ARParentalControlAction(
            command=ARParentalControlCommand.ADD,
            rules=[{ARParentalControlField.NAME: "Kids tablet"}],
        )
        assert "Kids tablet" not in repr(action)
