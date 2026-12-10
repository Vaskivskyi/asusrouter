"""Tests for the parental control support."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.parental_control.enums import (
    ARParentalControlCapability,
)
from asusrouter.modules.parental_control.support import (
    block_all_supported,
    pc_capability,
)
from asusrouter.modules.support.flag import ARSupportType
from tests.helpers import make_identity


def _identity(capabilities: dict[Any, Any] | None) -> ARDeviceIdentity:
    """Build an identity with the given parental control capabilities."""

    return make_identity(
        support=(
            {}
            if capabilities is None
            else {ARSupportType.PARENTAL_CONTROL_CAPABILITIES: capabilities}
        )
    )


@pytest.mark.parametrize(
    ("capabilities", "expected"),
    [
        pytest.param(None, None, id="no_capabilities"),
        pytest.param({}, None, id="missing"),
        pytest.param(
            {ARParentalControlCapability.MAX_RULES: "16"}, 16, id="int"
        ),
    ],
)
def test_pc_capability(
    capabilities: dict[Any, Any] | None, expected: int | None
) -> None:
    """A capability reads as int, None when unknown."""

    assert (
        pc_capability(
            _identity(capabilities), ARParentalControlCapability.MAX_RULES
        )
        == expected
    )


def test_pc_capability_without_identity() -> None:
    """Without an identity no capability is known."""

    assert pc_capability(None, ARParentalControlCapability.MAX_RULES) is None


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        pytest.param(None, False, id="missing"),
        pytest.param(1, False, id="v1"),
        pytest.param(2, True, id="v2"),
        pytest.param(3, True, id="v3"),
    ],
)
def test_block_all_supported(version: int | None, expected: bool) -> None:
    """Block-all needs `PC_SCHED_V3` 2 or newer."""

    capabilities = (
        {}
        if version is None
        else {ARParentalControlCapability.SCHED_VERSION: version}
    )
    assert block_all_supported(_identity(capabilities)) is expected


def test_block_all_without_identity() -> None:
    """Without an identity block-all is not supported."""

    assert block_all_supported(None) is False
