"""Shared fixtures for the configuration tests."""

from __future__ import annotations

import pytest

from asusrouter.config import (
    CONFIG_DEFAULT_BOOL,
    ARConfig,
    ARConfigKey as ARConfKey,
)


@pytest.fixture(autouse=True)
def reset_config() -> None:
    """Reset the global configuration before each test."""

    ARConfig.set(ARConfKey.OPTIMISTIC_TEMPERATURE, CONFIG_DEFAULT_BOOL)
    ARConfig.set(
        ARConfKey.NOTIFIED_OPTIMISTIC_TEMPERATURE, CONFIG_DEFAULT_BOOL
    )
