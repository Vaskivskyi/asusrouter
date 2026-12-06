"""Tests for the credentials action."""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, Mock

import pytest

from asusrouter.const import AR_CALL_RUN_ACTION
from asusrouter.error import (
    AsusRouterAccessError,
    AsusRouterConnectionError,
    AsusRouterTimeoutError,
)
from asusrouter.modules.common.access import ARAccessError
from asusrouter.modules.credentials.action import (
    ARCredentialsAction,
    run_action,
)
from asusrouter.modules.credentials.enums import ARCredentialsCapability
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.registry import ARCallableRegistry as ARCallReg
from tests.helpers import make_identity
from tests.modules.credentials.helpers import (
    CUR_PASS,
    CUR_USER,
    b64,
    form_fields,
    md5_hex,
)


def _getter() -> Mock:
    """Sync getter returning the current fake credentials."""

    return Mock(return_value=(CUR_USER, CUR_PASS))


def _poster(status: str | None = "200") -> AsyncMock:
    """Raw poster returning a chpass response with the given statusCode."""

    body = None if status is None else f'{{"statusCode":"{status}"}}'
    return AsyncMock(return_value=body)


def _sent_fields(
    poster: AsyncMock, endpoint: AREndpoint = AREndpoint.CHPASS
) -> dict[str, str]:
    """Parse the posted body into a field mapping, asserting the endpoint."""

    assert poster.await_args.kwargs["endpoint"] is endpoint
    body = poster.await_args.kwargs["request"]
    return form_fields(body)


def _identity(
    *,
    username_max: int = 32,
    password_max: int = 32,
    strict: bool = False,
    chpass: bool = True,
) -> ARDeviceIdentity:
    """Identity advertising the given login capabilities, as translated."""

    capabilities: dict[ARCredentialsCapability, bool | int] = {}
    if username_max:
        capabilities[ARCredentialsCapability.USERNAME_MAX_LENGTH] = (
            username_max
        )
    if password_max:
        capabilities[ARCredentialsCapability.PASSWORD_MAX_LENGTH] = (
            password_max
        )
    if strict:
        capabilities[ARCredentialsCapability.SECURE_DEFAULT] = True
    if chpass:
        capabilities[ARCredentialsCapability.CHPASS] = True

    return make_identity(
        support={ARSupportType.CREDENTIALS_CAPABILITIES: capabilities}
    )


@pytest.mark.parametrize(
    ("username", "password", "expected"),
    [
        pytest.param(
            None, "freshpass", (CUR_USER, "freshpass"), id="password"
        ),
        pytest.param(
            "freshuser", None, ("freshuser", CUR_PASS), id="username"
        ),
        pytest.param(
            "freshuser", "freshpass", ("freshuser", "freshpass"), id="both"
        ),
    ],
)
async def test_change_success(
    username: str | None, password: str | None, expected: tuple[str, str]
) -> None:
    """A 200 response applies the change and resyncs the changed values."""

    poster = _poster("200")
    setter = AsyncMock(return_value=True)

    result = await run_action(
        poster,
        ARCredentialsAction(new_username=username, new_password=password),
        credentials_get_callback=_getter(),
        credentials_set_callback=setter,
        fetch_raw_callback=poster,
        identity=_identity(),
    )

    assert result.success is True
    fields = _sent_fields(poster)
    assert fields["cur_username"] == md5_hex(CUR_USER)
    assert fields["cur_passwd"] == md5_hex(CUR_PASS)
    assert fields.get("new_username") == (username and b64(username))
    assert fields.get("new_passwd") == (password and b64(password))
    setter.assert_awaited_once_with(*expected)


@pytest.mark.parametrize("status", ["401", "402", "999"])
async def test_failure_does_not_resync(status: str) -> None:
    """A non-success status reports failure and never swaps credentials."""

    poster = _poster(status)
    setter = AsyncMock()

    result = await run_action(
        poster,
        ARCredentialsAction(new_password="freshpass"),
        credentials_get_callback=_getter(),
        credentials_set_callback=setter,
        fetch_raw_callback=poster,
        identity=_identity(),
    )

    assert result.success is False
    setter.assert_not_awaited()


async def test_lost_response_does_not_resync() -> None:
    """A dropped response (None) is a failure; stored credentials stay put."""

    poster = _poster(None)
    setter = AsyncMock()

    result = await run_action(
        poster,
        ARCredentialsAction(new_password="freshpass"),
        credentials_get_callback=_getter(),
        credentials_set_callback=setter,
        fetch_raw_callback=poster,
    )

    assert result.success is False
    setter.assert_not_awaited()


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(
            AsusRouterConnectionError("Server gone"), id="connection"
        ),
        pytest.param(AsusRouterTimeoutError(), id="timeout"),
        pytest.param(
            AsusRouterAccessError(error=ARAccessError.CREDENTIALS), id="access"
        ),
    ],
)
async def test_request_error_reports_failure_without_swap(
    error: Exception,
) -> None:
    """A failed chpass request fails without touching credentials."""

    poster = AsyncMock(side_effect=error)
    setter = AsyncMock()

    result = await run_action(
        poster,
        ARCredentialsAction(new_password="freshpass"),
        credentials_get_callback=_getter(),
        credentials_set_callback=setter,
        fetch_raw_callback=poster,
        identity=_identity(),
    )

    assert result.success is False
    setter.assert_not_awaited()


async def test_success_without_setter_callback(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A missing set-callback reports success but warns about the session."""

    poster = _poster("200")

    with caplog.at_level(logging.WARNING):
        result = await run_action(
            poster,
            ARCredentialsAction(new_password="freshpass"),
            credentials_get_callback=_getter(),
            credentials_set_callback=None,
            fetch_raw_callback=poster,
            identity=_identity(),
        )

    assert result.success is True
    assert "not resynced" in caplog.text


async def test_no_getter_returns_failure() -> None:
    """Without a credentials getter, nothing is posted."""

    poster = _poster("200")

    result = await run_action(
        poster,
        ARCredentialsAction(new_password="freshpass"),
        credentials_get_callback=None,
        fetch_raw_callback=poster,
    )

    assert result.success is False
    poster.assert_not_awaited()


async def test_no_new_value_returns_failure() -> None:
    """An action with no new value never reaches the getter or the device."""

    poster = _poster("200")
    getter = _getter()

    result = await run_action(
        poster,
        ARCredentialsAction(),
        credentials_get_callback=getter,
        fetch_raw_callback=poster,
    )

    assert result.success is False
    getter.assert_not_called()
    poster.assert_not_awaited()


async def test_falls_back_to_primary_callback() -> None:
    """Without a raw callback, the primary callback posts the change."""

    primary = _poster("200")
    setter = AsyncMock(return_value=True)

    result = await run_action(
        primary,
        ARCredentialsAction(new_password="freshpass"),
        credentials_get_callback=_getter(),
        credentials_set_callback=setter,
        identity=_identity(),
    )

    assert result.success is True
    primary.assert_awaited_once()


async def test_rejects_change_over_max_length() -> None:
    """A value longer than the device max is rejected before sending."""

    poster = _poster("200")
    setter = AsyncMock()

    result = await run_action(
        poster,
        ARCredentialsAction(new_password="waytoolongpassword"),
        credentials_get_callback=_getter(),
        credentials_set_callback=setter,
        fetch_raw_callback=poster,
        identity=_identity(password_max=8),
    )

    assert result.success is False
    poster.assert_not_awaited()
    setter.assert_not_awaited()


async def test_rejects_username_equal_password(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A change making username equal password is rejected and warned."""

    poster = _poster("200")

    with caplog.at_level(logging.WARNING):
        result = await run_action(
            poster,
            ARCredentialsAction(new_password=CUR_USER),
            credentials_get_callback=_getter(),
            fetch_raw_callback=poster,
            identity=_identity(),
        )

    assert result.success is False
    poster.assert_not_awaited()
    assert "rejected" in caplog.text


async def test_strict_policy_rejects_weak_password() -> None:
    """With secure_default set, a weak password is rejected."""

    poster = _poster("200")

    result = await run_action(
        poster,
        ARCredentialsAction(new_password="weak"),
        credentials_get_callback=_getter(),
        fetch_raw_callback=poster,
        identity=_identity(strict=True),
    )

    assert result.success is False
    poster.assert_not_awaited()


async def test_strict_policy_accepts_compliant_password() -> None:
    """A password meeting the strict rules is sent and applied."""

    poster = _poster("200")
    setter = AsyncMock(return_value=True)

    result = await run_action(
        poster,
        ARCredentialsAction(new_password="Str0ng!pwd"),
        credentials_get_callback=_getter(),
        credentials_set_callback=setter,
        fetch_raw_callback=poster,
        identity=_identity(strict=True),
    )

    assert result.success is True
    poster.assert_awaited_once()
    setter.assert_awaited_once_with(CUR_USER, "Str0ng!pwd")


@pytest.mark.parametrize(
    ("username", "password", "expected"),
    [
        pytest.param(
            None, "freshpass", (CUR_USER, "freshpass"), id="password"
        ),
        pytest.param(
            "freshuser", None, ("freshuser", CUR_PASS), id="username"
        ),
    ],
)
async def test_legacy_change(
    username: str | None, password: str | None, expected: tuple[str, str]
) -> None:
    """Without chpass support, the change goes via START_APPLY in plain."""

    poster = AsyncMock(return_value="<html>ok</html>")
    setter = AsyncMock(return_value=True)

    result = await run_action(
        poster,
        ARCredentialsAction(new_username=username, new_password=password),
        credentials_get_callback=_getter(),
        credentials_set_callback=setter,
        fetch_raw_callback=poster,
        identity=_identity(chpass=False),
    )

    assert result.success is True
    fields = _sent_fields(poster, AREndpoint.START_APPLY)
    assert fields["action_mode"] == "apply"
    # Unchanged values carry the current ones; plaintext, not hashed
    assert fields["http_username"] == expected[0]
    assert fields["http_passwd"] == expected[1]
    assert fields["http_passwd2"] == expected[1]
    assert fields["v_password2"] == expected[1]
    setter.assert_awaited_once_with(*expected)


async def test_legacy_empty_response_fails() -> None:
    """An empty legacy response is treated as a failure."""

    poster = AsyncMock(return_value="")
    setter = AsyncMock()

    result = await run_action(
        poster,
        ARCredentialsAction(new_password="freshpass"),
        credentials_get_callback=_getter(),
        credentials_set_callback=setter,
        fetch_raw_callback=poster,
        identity=_identity(chpass=False),
    )

    assert result.success is False
    setter.assert_not_awaited()


async def test_no_identity_falls_back_to_legacy() -> None:
    """Without an identity, defaults apply and the legacy backend is used."""

    poster = AsyncMock(return_value="<html>ok</html>")

    result = await run_action(
        poster,
        ARCredentialsAction(new_password="freshpass"),
        credentials_get_callback=_getter(),
        credentials_set_callback=AsyncMock(return_value=True),
        fetch_raw_callback=poster,
    )

    assert result.success is True
    assert poster.await_args.kwargs["endpoint"] is AREndpoint.START_APPLY


async def test_non_dict_capabilities_falls_back_to_legacy() -> None:
    """A non-dict capabilities value yields defaults and the legacy backend."""

    poster = AsyncMock(return_value="<html>ok</html>")
    identity = Mock(support={ARSupportType.CREDENTIALS_CAPABILITIES: None})

    result = await run_action(
        poster,
        ARCredentialsAction(new_password="freshpass"),
        credentials_get_callback=_getter(),
        credentials_set_callback=AsyncMock(return_value=True),
        fetch_raw_callback=poster,
        identity=identity,
    )

    assert result.success is True
    assert poster.await_args.kwargs["endpoint"] is AREndpoint.START_APPLY


def test_action_is_registered() -> None:
    """The action is wired into the callable registry."""

    action = ARCredentialsAction(new_password="x")
    assert ARCallReg.get_callable(action, AR_CALL_RUN_ACTION) is not None


def test_action_repr_hides_secrets() -> None:
    """The action repr never exposes credential values."""

    action = ARCredentialsAction(new_username="secretuser", new_password="pw")
    assert "secretuser" not in repr(action)
    assert "pw" not in repr(action)


class TestActionKey:
    """Tests for the action key."""

    def test_equal_by_login(self) -> None:
        """Actions with the same new login are equal."""

        first = ARCredentialsAction(new_username="u", new_password="p")
        second = ARCredentialsAction(new_username="u", new_password="p")
        assert first == second
        assert hash(first) == hash(second)
        assert first != ARCredentialsAction(new_username="u")

    def test_repr_redacts_login(self) -> None:
        """The repr never shows the new username or password."""

        text = repr(
            ARCredentialsAction(new_username="admin2", new_password="s3cret!")
        )
        assert "admin2" not in text
        assert "s3cret!" not in text
