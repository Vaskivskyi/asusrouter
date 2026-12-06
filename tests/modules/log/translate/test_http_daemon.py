"""Tests for the HTTP daemon event translation."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from asusrouter.modules.common.api import ARApiClient
from asusrouter.modules.common.status import ARStatusCode
from asusrouter.modules.connection import ARConnection
from asusrouter.modules.log.enums import AREventKey
from asusrouter.modules.log.translate.http_daemon import (
    PATTERNS,
    AREventHttpDaemon,
)
from asusrouter.tools.identifiers import IpAddress
from tests.modules.log.translate import IDENTIFIER, classified, unread

_KEY = AREventKey
_IP = "192.168.1.100"
_GENERATE = "Generating SSL certificate...8443"
_INFO = (
    "S:RT-AX88U-6D90 Server Certificate, "
    "I:GT-BE19000AI-53A0 Root Certificate 20240101000111, "
    "2018/5/5 ~ 2045/12/29"
)
_INIT = "Succeed to init SSL certificate...8443"
_RELOAD = "reload cert and clean all files"
_RESTORE = "Restore saved SSL certificate...8443"


class TestCertificate:
    """SSL certificate message translation."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            pytest.param(
                _GENERATE,
                {
                    _KEY.EVENT_TYPE: AREventHttpDaemon.CERTIFICATE_GENERATE,
                    _KEY.RAW: _GENERATE,
                    _KEY.PORT: 8443,
                },
                id="generate",
            ),
            pytest.param(
                _INFO,
                {
                    _KEY.EVENT_TYPE: AREventHttpDaemon.CERTIFICATE_INFO,
                    _KEY.RAW: _INFO,
                    _KEY.SUBJECT: "RT-AX88U-6D90",
                    _KEY.ISSUER: "GT-BE19000AI-53A0",
                    _KEY.SERIAL: "20240101000111",
                    _KEY.VALID_FROM: date(2018, 5, 5),
                    _KEY.VALID_TO: date(2045, 12, 29),
                },
                id="info",
            ),
            pytest.param(
                _INIT,
                {
                    _KEY.EVENT_TYPE: AREventHttpDaemon.CERTIFICATE_INIT,
                    _KEY.RAW: _INIT,
                    _KEY.STATUS: ARStatusCode.SUCCESS,
                    _KEY.PORT: 8443,
                },
                id="init_success",
            ),
            pytest.param(
                _RELOAD,
                {
                    _KEY.EVENT_TYPE: AREventHttpDaemon.CERTIFICATE_RELOAD,
                    _KEY.RAW: _RELOAD,
                },
                id="reload",
            ),
            pytest.param(
                _RESTORE,
                {
                    _KEY.EVENT_TYPE: AREventHttpDaemon.CERTIFICATE_RESTORE,
                    _KEY.RAW: _RESTORE,
                    _KEY.PORT: 8443,
                },
                id="restore",
            ),
        ],
    )
    def test_translate(
        self, content: str, expected: dict[AREventKey, Any]
    ) -> None:
        """Each certificate message keeps the fields it names."""

        assert PATTERNS.translate(content) == expected

    @pytest.mark.parametrize("bad", ["2018/13/40", "2018/12"])
    def test_info_bad_date_omitted(self, bad: str) -> None:
        """A wrong-shape or calendar-invalid date is left out (other kept)."""

        content = (
            f"S:X Server Certificate, I:Y Root Certificate 1, "
            f"{bad} ~ 2045/12/29"
        )

        event = PATTERNS.translate(content)

        assert _KEY.VALID_FROM not in event
        assert event[_KEY.VALID_TO] == date(2045, 12, 29)


class TestLogin:
    """Login message translation."""

    def test_success_app_http(self) -> None:
        """A successful app login over http parses every field."""

        content = f"[LOGIN][http][APP] successed ({_IP})"

        assert PATTERNS.translate(content) == {
            _KEY.EVENT_TYPE: AREventHttpDaemon.LOGIN,
            _KEY.RAW: classified(content, IDENTIFIER),
            _KEY.CONNECTION: ARConnection.HTTP,
            _KEY.API_CLIENT: ARApiClient.APP,
            _KEY.STATUS: ARStatusCode.SUCCESS,
            _KEY.CLIENT_IP: IpAddress.from_value(_IP),
        }

    def test_failed_web_https(self) -> None:
        """A failed web login over https maps status and client correctly."""

        event = PATTERNS.translate(f"[LOGIN][https][Web] failed ({_IP})")

        assert event[_KEY.CONNECTION] is ARConnection.HTTPS
        assert event[_KEY.API_CLIENT] is ARApiClient.WEB
        assert event[_KEY.STATUS] is ARStatusCode.FAIL

    def test_unknown_status(self) -> None:
        """An unexpected status word maps to UNKNOWN."""

        content = f"[LOGIN][http][APP] pending ({_IP})"

        assert PATTERNS.translate(content)[_KEY.STATUS] is ARStatusCode.UNKNOWN


class TestTranslateHttpDaemon:
    """The per-program dispatcher."""

    def test_unrecognized(self) -> None:
        """An unhandled message becomes an UNKNOWN event keeping the raw."""

        content = "some future httpd message"

        assert PATTERNS.translate(content) == {
            _KEY.EVENT_TYPE: AREventHttpDaemon.UNKNOWN,
            _KEY.RAW: unread(content),
        }
