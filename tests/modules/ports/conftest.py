"""Shared fixtures for the ports module tests."""

from __future__ import annotations

import pytest

from asusrouter.modules.ports import base


@pytest.fixture(autouse=True)
def _reset_warned() -> None:
    """Clear the unknown-port warning cache before each test."""

    base._reported_unknown_ports.clear()
