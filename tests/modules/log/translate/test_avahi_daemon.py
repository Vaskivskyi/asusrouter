"""Tests for the avahi daemon event translation."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.avahi_daemon import (
    PATTERNS,
    AREventAvahiDaemon,
)
from tests.modules.log.translate import unread

_KEY = AREventKey
_ALIAS = 'Alias name "RT-FAKE1" successfully established.'
_NSS = (
    "WARNING: No NSS support for mDNS detected, consider installing nss-mdns!"
)
_UNRECOGNIZED = "some future avahi message we do not handle yet"


class TestTranslateAvahiDaemon:
    """The per-program dispatcher."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _ALIAS,
                {
                    _KEY.EVENT_TYPE: AREventAvahiDaemon.ALIAS_ESTABLISHED,
                    _KEY.RAW: _ALIAS,
                    _KEY.ALIAS: "RT-FAKE1",
                },
                id="alias_established",
            ),
            pytest.param(
                _NSS,
                {
                    _KEY.EVENT_TYPE: AREventAvahiDaemon.NSS_UNSUPPORTED,
                    _KEY.RAW: _NSS,
                },
                id="nss_unsupported",
            ),
            pytest.param(
                _UNRECOGNIZED,
                {
                    _KEY.EVENT_TYPE: AREventAvahiDaemon.UNKNOWN,
                    _KEY.RAW: unread(_UNRECOGNIZED),
                },
                id="unrecognized",
            ),
        ],
    )
    def test_translate(
        self, content: str, expected: dict[AREventKey, Any]
    ) -> None:
        """Each message maps to its typed event."""

        assert PATTERNS.translate(content) == expected
