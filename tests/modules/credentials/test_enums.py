"""Tests for the credentials enums."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.credentials.enums import ARCredentialsStatus


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("200", ARCredentialsStatus.SUCCESS),
        ("401", ARCredentialsStatus.WRONG_PASSWORD),
        ("402", ARCredentialsStatus.LOCKED_OUT),
    ],
)
def test_status_from_device_code(
    code: Any, expected: ARCredentialsStatus
) -> None:
    """The device statusCode maps to the matching status."""

    assert ARCredentialsStatus.from_value(code) is expected
