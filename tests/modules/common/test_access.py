"""Tests for the common access module."""

from __future__ import annotations

from asusrouter.modules.common.access import ARAccessError
from asusrouter.modules.endpoint import error as endpoint_error


def test_endpoint_reexport() -> None:
    """The endpoint error module keeps exporting the enum."""

    assert endpoint_error.ARAccessError is ARAccessError
