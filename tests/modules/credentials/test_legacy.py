"""Tests for the legacy credential change."""

from __future__ import annotations

from asusrouter.modules.credentials.legacy import build_legacy_request
from tests.modules.credentials.helpers import form_fields


def test_build_legacy_request() -> None:
    """The body carries plaintext credentials and the apply fields."""

    fields = form_fields(build_legacy_request("someuser", "s3cret/p+w"))

    assert fields["action_mode"] == "apply"
    assert fields["action_script"] == "restart_time;restart_upnp;"
    assert fields["http_username"] == "someuser"
    # Plaintext (url-encoding round-trips), not hashed or base64
    assert fields["http_passwd"] == "s3cret/p+w"
    assert fields["http_passwd2"] == "s3cret/p+w"
    assert fields["v_password2"] == "s3cret/p+w"
