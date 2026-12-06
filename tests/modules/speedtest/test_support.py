"""Tests for the speedtest support helpers."""

from __future__ import annotations

import pytest

from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.speedtest.support import speedtest_supported
from asusrouter.modules.support.flag import ARSupportType


def _identity(flag: object) -> ARDeviceIdentity:
    """Build an identity with the given SpeedTest support value."""

    identity = ARDeviceIdentity()
    identity._support[ARSupportType.SPEEDTEST] = flag
    return identity


@pytest.mark.parametrize(
    ("identity", "expected"),
    [
        pytest.param(_identity(True), True, id="supported"),
        pytest.param(_identity(False), False, id="unsupported"),
        pytest.param(_identity("1"), False, id="not_bool"),
        pytest.param(ARDeviceIdentity(), False, id="unknown"),
        pytest.param(None, False, id="no_identity"),
    ],
)
def test_speedtest_supported(
    identity: ARDeviceIdentity | None, expected: bool
) -> None:
    """Only a True support flag enables speedtest."""

    assert speedtest_supported(identity) is expected
