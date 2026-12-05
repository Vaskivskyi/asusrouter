"""Tests for the port forwarding action."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.modules.port_forwarding.action import (
    ARPortForwardingAction,
    _by_unit,
    _dedup_key,
    _is_complete,
    _norm,
    _spec_matches,
    _units,
    _wan_unit,
    run_action,
)
from asusrouter.modules.port_forwarding.enums import (
    ARPortForwardingCommand,
    ARPortForwardingField,
    ARPortForwardingProtocol,
)
from asusrouter.modules.port_forwarding.source import (
    PF_REQUEST,
    ARPortForwardingSourceUniversal,
    serialize_rules,
)
from asusrouter.tools.identifiers.ip import IpAddress
from tests.helpers import pushed_payload, service_poster

_F = ARPortForwardingField
_P = ARPortForwardingProtocol

RULE_A: dict[ARPortForwardingField, Any] = {
    _F.NAME: "A",
    _F.PROTOCOL: _P.TCP,
    _F.EXTERNAL_PORT: "80",
    _F.INTERNAL_IP: "192.168.1.10",
}
RULE_B: dict[ARPortForwardingField, Any] = {
    _F.NAME: "B",
    _F.PROTOCOL: _P.UDP,
    _F.EXTERNAL_PORT: "53",
    _F.INTERNAL_IP: "192.168.1.11",
}
RULE_OTHER: dict[ARPortForwardingField, Any] = {
    _F.NAME: "G",
    _F.PROTOCOL: _P.OTHER,
    _F.PROTOCOL_NUMBER: 47,
    _F.INTERNAL_IP: "192.168.1.12",
}
RULE_SECONDARY: dict[ARPortForwardingField, Any] = {
    _F.NAME: "S",
    _F.PROTOCOL: _P.TCP,
    _F.EXTERNAL_PORT: "22",
    _F.INTERNAL_IP: "192.168.1.13",
    _F.WAN_UNIT: 1,
}
RULE_C: dict[ARPortForwardingField, Any] = {
    _F.NAME: "C",
    _F.PROTOCOL: _P.TCP,
    _F.EXTERNAL_PORT: "81",
    _F.INTERNAL_IP: "192.168.1.14",
}
RULE_SRC: dict[ARPortForwardingField, Any] = {
    _F.NAME: "D",
    _F.PROTOCOL: _P.UDP,
    _F.EXTERNAL_PORT: "443",
    _F.INTERNAL_IP: "192.168.1.15",
    _F.SOURCE_IP: "10.0.0.0/24",
}
# Same device key as RULE_A (unit 0, TCP, port 80, no source) but a
# different name and internal IP - a duplicate as far as the device cares
RULE_A_DUP: dict[ARPortForwardingField, Any] = {
    _F.NAME: "A-again",
    _F.PROTOCOL: _P.TCP,
    _F.EXTERNAL_PORT: "80",
    _F.INTERNAL_IP: "192.168.1.99",
}
# RULE_A restricted to a source - a distinct rule, not a duplicate
RULE_A_SRC: dict[ARPortForwardingField, Any] = {
    _F.NAME: "A-src",
    _F.PROTOCOL: _P.TCP,
    _F.EXTERNAL_PORT: "80",
    _F.INTERNAL_IP: "192.168.1.10",
    _F.SOURCE_IP: "10.0.0.0/24",
}


def _data(rules: list[dict[ARPortForwardingField, Any]] | None) -> AsyncMock:
    """Build a get-data callback for the given current rules."""

    payload = None if rules is None else {_F.RULES: rules}
    return AsyncMock(return_value={ARPortForwardingSourceUniversal: payload})


class TestState:
    """Master toggle command."""

    @pytest.mark.parametrize(("state", "expected"), [(True, 1), (False, 0)])
    async def test_toggle(self, state: bool, expected: int) -> None:
        """A STATE command sets vts_enable_x and restarts the firewall."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.STATE, state=state
        )
        result = await run_action(callback, action)

        payload = pushed_payload(callback)
        assert payload["rc_service"] == "restart_firewall"
        assert payload["vts_enable_x"] == expected
        assert result.success is True

    async def test_missing_state(self) -> None:
        """A STATE command without a state does nothing."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(command=ARPortForwardingCommand.STATE)
        result = await run_action(callback, action)

        assert result.success is False
        callback.assert_not_awaited()


class TestRules:
    """Rule mutation commands."""

    async def test_unknown_command(self) -> None:
        """An unknown command is rejected without a push."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.UNKNOWN
        )
        result = await run_action(callback, action)

        assert result.success is False
        callback.assert_not_awaited()

    async def test_add(self) -> None:
        """ADD appends to the fetched rules."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.ADD, rules=[RULE_B]
        )
        result = await run_action(
            callback, action, fetch_data_callback=_data([RULE_A])
        )

        assert pushed_payload(callback)["vts_rulelist"] == serialize_rules(
            [RULE_A, RULE_B]
        )
        assert result.success is True

    async def test_add_without_data_callback(self) -> None:
        """ADD needs the current rules; missing callback fails."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.ADD, rules=[RULE_A]
        )
        result = await run_action(callback, action)

        assert result.success is False
        callback.assert_not_awaited()

    async def test_add_bad_fetch(self) -> None:
        """A non-dict fetch result fails the action."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.ADD, rules=[RULE_A]
        )
        result = await run_action(
            callback, action, fetch_data_callback=AsyncMock(return_value="x")
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_add_none_data(self) -> None:
        """A None source payload refuses, never overwriting unread rules."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.ADD, rules=[RULE_A]
        )
        result = await run_action(
            callback, action, fetch_data_callback=_data(None)
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_add_empty_noop(self) -> None:
        """ADD with no rules and no current state is a no-op."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(command=ARPortForwardingCommand.ADD)
        result = await run_action(
            callback, action, fetch_data_callback=_data([])
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_add_incomplete_rejected(self) -> None:
        """ADD refuses an IP-only rule the device would reject."""

        callback = service_poster("restart_firewall")
        data = _data([])
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.ADD,
            rules=[{ARPortForwardingField.INTERNAL_IP: "192.168.1.10"}],
        )
        result = await run_action(callback, action, fetch_data_callback=data)

        assert result.success is False
        callback.assert_not_awaited()
        data.assert_not_awaited()

    async def test_add_other_missing_number_rejected(self) -> None:
        """ADD refuses an OTHER rule without a protocol number."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.ADD,
            rules=[{_F.PROTOCOL: _P.OTHER, _F.INTERNAL_IP: "192.168.1.10"}],
        )
        result = await run_action(
            callback, action, fetch_data_callback=_data([])
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_add_missing_ip_rejected(self) -> None:
        """ADD refuses a rule without an internal IP."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.ADD,
            rules=[{_F.PROTOCOL: _P.TCP, _F.EXTERNAL_PORT: "80"}],
        )
        result = await run_action(
            callback, action, fetch_data_callback=_data([])
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_remove_bad_fetch(self) -> None:
        """REMOVE fails when the current rules cannot be fetched."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.REMOVE,
            rules=[{_F.INTERNAL_IP: "192.168.1.10"}],
        )
        result = await run_action(
            callback, action, fetch_data_callback=AsyncMock(return_value="x")
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_set_incomplete_rejected(self) -> None:
        """SET refuses a list holding an incomplete rule."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.SET,
            rules=[
                RULE_A,
                {ARPortForwardingField.INTERNAL_IP: "192.168.1.10"},
            ],
        )
        result = await run_action(callback, action)

        assert result.success is False
        callback.assert_not_awaited()

    async def test_set_other_complete(self) -> None:
        """SET accepts a complete OTHER rule."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.SET, rules=[RULE_OTHER]
        )
        result = await run_action(callback, action)

        assert pushed_payload(callback)["vts_rulelist"] == serialize_rules(
            [RULE_OTHER]
        )
        assert result.success is True

    async def test_add_duplicate_of_saved_skipped(self) -> None:
        """ADD of a rule already saved does not create a second copy."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.ADD, rules=[RULE_A_DUP]
        )
        await run_action(callback, action, fetch_data_callback=_data([RULE_A]))

        # First occurrence (the saved rule) wins; the duplicate is dropped
        assert pushed_payload(callback)["vts_rulelist"] == serialize_rules(
            [RULE_A]
        )

    async def test_saved_duplicates_cleaned(self) -> None:
        """A rule op collapses stale duplicates already in the saved list."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.ADD, rules=[RULE_B]
        )
        await run_action(
            callback, action, fetch_data_callback=_data([RULE_A, RULE_A_DUP])
        )

        assert pushed_payload(callback)["vts_rulelist"] == serialize_rules(
            [RULE_A, RULE_B]
        )

    async def test_distinct_source_not_deduped(self) -> None:
        """Same port with a different source restriction is kept."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.SET, rules=[RULE_A, RULE_A_SRC]
        )
        await run_action(callback, action)

        assert pushed_payload(callback)["vts_rulelist"] == serialize_rules(
            [RULE_A, RULE_A_SRC]
        )

    async def test_dedup_other_by_protocol_number(self) -> None:
        """Two OTHER rules with the same protocol number collapse."""

        callback = service_poster("restart_firewall")
        other_dup = {
            **RULE_OTHER,
            _F.NAME: "G2",
            _F.INTERNAL_IP: "192.168.1.9",
        }
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.SET, rules=[RULE_OTHER, other_dup]
        )
        await run_action(callback, action)

        assert pushed_payload(callback)["vts_rulelist"] == serialize_rules(
            [RULE_OTHER]
        )

    async def test_remove_exact_read_rule(self) -> None:
        """A full read rule as a spec removes exactly that rule."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.REMOVE, rules=[RULE_A]
        )
        result = await run_action(
            callback, action, fetch_data_callback=_data([RULE_A, RULE_B])
        )

        assert pushed_payload(callback)["vts_rulelist"] == serialize_rules(
            [RULE_B]
        )
        assert result.success is True

    async def test_remove_wildcard_by_port(self) -> None:
        """A partial spec removes on the fields it sets alone."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.REMOVE,
            rules=[{ARPortForwardingField.EXTERNAL_PORT: "80"}],
        )
        result = await run_action(
            callback, action, fetch_data_callback=_data([RULE_A, RULE_B])
        )

        assert pushed_payload(callback)["vts_rulelist"] == serialize_rules(
            [RULE_B]
        )
        assert result.success is True

    async def test_remove_wildcard_by_protocol_multi(self) -> None:
        """A protocol-only spec drops every rule of that protocol."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.REMOVE,
            rules=[
                {ARPortForwardingField.PROTOCOL: ARPortForwardingProtocol.TCP}
            ],
        )
        result = await run_action(
            callback,
            action,
            fetch_data_callback=_data([RULE_A, RULE_C, RULE_B]),
        )

        assert pushed_payload(callback)["vts_rulelist"] == serialize_rules(
            [RULE_B]
        )
        assert result.success is True

    async def test_remove_wildcard_ip_and_port(self) -> None:
        """A spec with two fields matches only rules meeting both."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.REMOVE,
            rules=[
                {
                    ARPortForwardingField.INTERNAL_IP: "192.168.1.10",
                    ARPortForwardingField.EXTERNAL_PORT: "80",
                }
            ],
        )
        result = await run_action(
            callback, action, fetch_data_callback=_data([RULE_A, RULE_C])
        )

        assert pushed_payload(callback)["vts_rulelist"] == serialize_rules(
            [RULE_C]
        )
        assert result.success is True

    async def test_remove_wildcard_by_source_ip(self) -> None:
        """A source-IP spec matches through interface normalization."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.REMOVE,
            rules=[{ARPortForwardingField.SOURCE_IP: "10.0.0.0/24"}],
        )
        result = await run_action(
            callback, action, fetch_data_callback=_data([RULE_SRC, RULE_B])
        )

        assert pushed_payload(callback)["vts_rulelist"] == serialize_rules(
            [RULE_B]
        )
        assert result.success is True

    async def test_remove_no_specs_rejected(self) -> None:
        """REMOVE with only empty specs and no IPs does nothing."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.REMOVE, rules=[{}]
        )
        result = await run_action(
            callback, action, fetch_data_callback=_data([RULE_A, RULE_B])
        )

        assert result.success is False
        callback.assert_not_awaited()

    async def test_remove_other_by_protocol_number(self) -> None:
        """An OTHER rule is matched by its protocol number."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.REMOVE, rules=[RULE_OTHER]
        )
        result = await run_action(
            callback, action, fetch_data_callback=_data([RULE_OTHER, RULE_B])
        )

        assert pushed_payload(callback)["vts_rulelist"] == serialize_rules(
            [RULE_B]
        )
        assert result.success is True

    async def test_remove_by_ip(self) -> None:
        """A spec with just an internal IP drops every rule to that IP."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.REMOVE,
            rules=[{_F.INTERNAL_IP: "192.168.1.10"}],
        )
        result = await run_action(
            callback, action, fetch_data_callback=_data([RULE_A, RULE_B])
        )

        assert pushed_payload(callback)["vts_rulelist"] == serialize_rules(
            [RULE_B]
        )
        assert result.success is True

    async def test_remove_by_ip_accepts_ipaddress(self) -> None:
        """An IpAddress value in a spec matches a rule's typed IP."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.REMOVE,
            rules=[{_F.INTERNAL_IP: IpAddress("192.168.1.10")}],
        )
        result = await run_action(
            callback, action, fetch_data_callback=_data([RULE_A, RULE_B])
        )

        assert pushed_payload(callback)["vts_rulelist"] == serialize_rules(
            [RULE_B]
        )
        assert result.success is True

    async def test_remove_multiple_specs(self) -> None:
        """REMOVE drops rules matching any of several specs."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.REMOVE,
            rules=[RULE_A, {_F.INTERNAL_IP: "192.168.1.11"}],
        )
        result = await run_action(
            callback, action, fetch_data_callback=_data([RULE_A, RULE_B])
        )

        assert pushed_payload(callback)["vts_rulelist"] == ""
        assert result.success is True

    async def test_set_replaces(self) -> None:
        """SET replaces the whole primary list."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.SET, rules=[RULE_A]
        )
        result = await run_action(callback, action)

        assert pushed_payload(callback)["vts_rulelist"] == serialize_rules(
            [RULE_A]
        )
        assert result.success is True

    async def test_set_empty_clears_primary(self) -> None:
        """SET with no rules clears the primary list."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(command=ARPortForwardingCommand.SET)
        result = await run_action(callback, action)

        assert pushed_payload(callback)["vts_rulelist"] == ""
        assert result.success is True

    async def test_set_secondary_writes_both(self) -> None:
        """A secondary-WAN rule writes both list keys."""

        callback = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.SET, rules=[RULE_SECONDARY]
        )
        await run_action(callback, action)

        payload = pushed_payload(callback)
        assert payload["vts_rulelist"] == ""
        assert payload["vts1_rulelist"] == serialize_rules([RULE_SECONDARY])

    async def test_raw_callback_isservice_poster(self) -> None:
        """When given, the raw callback posts instead of the reader."""

        callback = service_poster("restart_firewall")
        raw = service_poster("restart_firewall")
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.STATE, state=True
        )
        await run_action(callback, action, fetch_raw_callback=raw)

        raw.assert_awaited_once()
        callback.assert_not_awaited()


class TestExpire:
    """Cache invalidation after a successful action."""

    async def test_expire_called_on_success(self) -> None:
        """A successful action expires the source and its nvram items."""

        callback = service_poster("restart_firewall")
        expire = AsyncMock()
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.STATE, state=True
        )
        await run_action(callback, action, expire_callback=expire)

        assert [call.args[0] for call in expire.await_args_list] == [
            ARPortForwardingSourceUniversal,
            *PF_REQUEST,
        ]

    async def test_no_expire_on_failed_push(self) -> None:
        """A failed push leaves the cache untouched."""

        callback = AsyncMock(return_value=None)
        expire = AsyncMock()
        action = ARPortForwardingAction(
            command=ARPortForwardingCommand.STATE, state=True
        )
        result = await run_action(callback, action, expire_callback=expire)

        assert result.success is False
        expire.assert_not_awaited()


def test_spec_matches_empty_never_matches() -> None:
    """An empty spec matches no rule."""

    assert _spec_matches({}, RULE_A) is False


def test_action_key() -> None:
    """Actions are equal by command, state and rules."""

    def make(*rules: dict[ARPortForwardingField, Any]) -> Any:
        return ARPortForwardingAction(
            command=ARPortForwardingCommand.ADD, rules=list(rules)
        )

    assert make(RULE_A) == make(dict(RULE_A))
    assert hash(make(RULE_A)) == hash(make(dict(RULE_A)))
    assert make(RULE_A) != make(RULE_B)


@pytest.mark.parametrize(
    ("rule", "expected"),
    [
        pytest.param(RULE_A, 0, id="default"),
        pytest.param(RULE_SECONDARY, 1, id="secondary"),
    ],
)
def test_wan_unit(
    rule: dict[ARPortForwardingField, Any], expected: int
) -> None:
    """A rule without a WAN unit belongs to the primary WAN."""

    assert _wan_unit(rule) == expected


@pytest.mark.parametrize(
    ("field_", "value", "expected"),
    [
        pytest.param(_F.PROTOCOL, "tcp", "TCP", id="protocol"),
        pytest.param(_F.INTERNAL_IP, "192.168.1.10", "192.168.1.10", id="ip"),
        pytest.param(_F.INTERNAL_IP, "bad", "bad", id="ip_raw"),
        pytest.param(_F.SOURCE_IP, "10.0.0.0/24", "10.0.0.0/24", id="source"),
        pytest.param(_F.SOURCE_IP, "bad", "bad", id="source_raw"),
        pytest.param(_F.NAME, None, "", id="none"),
        pytest.param(_F.EXTERNAL_PORT, 80, "80", id="other"),
    ],
)
def test_norm(
    field_: ARPortForwardingField, value: Any, expected: str
) -> None:
    """Rule fields normalize to comparable strings."""

    assert _norm(field_, value) == expected


@pytest.mark.parametrize(
    ("first", "second", "same"),
    [
        pytest.param(RULE_A, RULE_A_DUP, True, id="duplicate"),
        pytest.param(RULE_A, RULE_A_SRC, False, id="source"),
        pytest.param(RULE_A, RULE_SECONDARY, False, id="unit"),
        pytest.param(RULE_OTHER, dict(RULE_OTHER), True, id="other"),
    ],
)
def test_dedup_key(
    first: dict[ARPortForwardingField, Any],
    second: dict[ARPortForwardingField, Any],
    same: bool,
) -> None:
    """Rules forwarding the same port share a key."""

    assert (_dedup_key(first) == _dedup_key(second)) is same


@pytest.mark.parametrize(
    ("rule", "expected"),
    [
        pytest.param(RULE_A, True, id="port"),
        pytest.param(RULE_OTHER, True, id="other"),
        pytest.param({**RULE_A, _F.PROTOCOL: "x"}, False, id="protocol"),
        pytest.param(
            {k: v for k, v in RULE_A.items() if k is not _F.INTERNAL_IP},
            False,
            id="no_ip",
        ),
        pytest.param({**RULE_A, _F.EXTERNAL_PORT: ""}, False, id="no_port"),
        pytest.param(
            {
                k: v
                for k, v in RULE_OTHER.items()
                if k is not _F.PROTOCOL_NUMBER
            },
            False,
            id="no_number",
        ),
    ],
)
def test_is_complete(
    rule: dict[ARPortForwardingField, Any], expected: bool
) -> None:
    """A rule is complete with protocol, internal IP and its external value."""

    assert _is_complete(rule) is expected


def test_by_unit() -> None:
    """Rules filter by their WAN unit."""

    rules = [RULE_A, RULE_SECONDARY, RULE_B]
    assert _by_unit(rules, 0) == [RULE_A, RULE_B]
    assert _by_unit(rules, 1) == [RULE_SECONDARY]
    assert _units(rules) == {0, 1}
