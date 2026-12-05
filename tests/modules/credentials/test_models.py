"""Tests for the credentials data models."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.credentials.enums import ARCredentialsStatus
from asusrouter.modules.credentials.models import (
    build_chpass_request,
    read_chpass_result,
)
from tests.modules.credentials.helpers import (
    CUR_PASS,
    CUR_USER,
    b64,
    form_fields,
    md5_hex,
)


def test_build_username_change() -> None:
    """A username change carries the current creds plus the base64 name."""

    body = build_chpass_request(CUR_USER, CUR_PASS, new_username="brandnew")
    fields = form_fields(body)

    assert fields["cur_username"] == md5_hex(CUR_USER)
    assert fields["cur_passwd"] == md5_hex(CUR_PASS)
    assert fields["new_username"] == b64("brandnew")
    assert fields["restart_httpd"] == "1"
    assert "new_passwd" not in fields


def test_build_password_change() -> None:
    """A password change carries the current creds plus the base64 password."""

    # Padding '=' in the base64 must survive the url-encoding round trip
    body = build_chpass_request(CUR_USER, CUR_PASS, new_password="s3cr3t/p+w")
    fields = form_fields(body)

    assert fields["cur_username"] == md5_hex(CUR_USER)
    assert fields["cur_passwd"] == md5_hex(CUR_PASS)
    assert fields["new_passwd"] == b64("s3cr3t/p+w")
    assert fields["restart_httpd"] == "1"
    assert "new_username" not in fields


def test_build_special_chars_are_quoted() -> None:
    """Base64 `+` / `/` are percent-encoded, not left as separators."""

    body = build_chpass_request(CUR_USER, CUR_PASS, new_password="Ã»Ã¿")
    expected = b64("Ã»Ã¿")

    # The raw base64 (with + or /) must not appear verbatim in the body
    assert expected not in body
    assert form_fields(body)["new_passwd"] == expected


def test_build_both_change() -> None:
    """Username and password can change together in one request."""

    body = build_chpass_request(
        CUR_USER, CUR_PASS, new_username="brandnew", new_password="s3cret"
    )
    fields = form_fields(body)

    assert fields["new_username"] == b64("brandnew")
    assert fields["new_passwd"] == b64("s3cret")
    assert fields["cur_username"] == md5_hex(CUR_USER)
    assert fields["cur_passwd"] == md5_hex(CUR_PASS)


def test_build_requires_at_least_one_new_value() -> None:
    """Providing no new value is a misuse and raises."""

    with pytest.raises(ValueError, match="at least one"):
        build_chpass_request(CUR_USER, CUR_PASS)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('{"statusCode":"200"}', ARCredentialsStatus.SUCCESS),
        ('{"statusCode":"401"}', ARCredentialsStatus.WRONG_PASSWORD),
        ({"statusCode": "402"}, ARCredentialsStatus.LOCKED_OUT),
        ('{"statusCode":"999"}', ARCredentialsStatus.UNKNOWN),
        ("{}", ARCredentialsStatus.UNKNOWN),
        ("not json", ARCredentialsStatus.UNKNOWN),
        ("[1, 2, 3]", ARCredentialsStatus.UNKNOWN),
        (None, ARCredentialsStatus.UNKNOWN),
        (42, ARCredentialsStatus.UNKNOWN),
    ],
)
def test_read_chpass_result(raw: Any, expected: ARCredentialsStatus) -> None:
    """The response parses into the matching status, else UNKNOWN."""

    assert read_chpass_result(raw) is expected
