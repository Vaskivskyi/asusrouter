"""Tests for connection module — connection management."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import Any
from unittest.mock import AsyncMock, Mock, patch

import pytest

from asusrouter.connection import generate_credentials
from asusrouter.const import USER_AGENT
from asusrouter.error import (
    AsusRouterAccessError,
    AsusRouterError,
    AsusRouterLogoutError,
    AsusRouterSSLCertificateError,
)
from asusrouter.modules.common.access import ARAccessError
from tests.helpers import AsyncPatch, ConnectionFactory, SyncPatch


class TestAsyncConnect:
    """Tests for Connection.async_connect."""

    async def test_already_connected_returns_true(
        self,
        connection_factory: ConnectionFactory,
        login: AsyncPatch,
    ) -> None:
        """Already connected — returns True without creating a task."""

        conn = connection_factory()
        conn._connected = True
        mock_login = login(conn)

        result = await conn.async_connect()

        assert result is True
        mock_login.assert_not_called()

    async def test_success(
        self,
        connection_factory: ConnectionFactory,
        login: AsyncPatch,
    ) -> None:
        """Returns True when the underlying login succeeds."""

        conn = connection_factory()
        login(conn, return_value=True)

        result = await conn.async_connect()

        assert result is True

    async def test_connected_during_lock_returns_true(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """Returns True if another caller connects first."""

        conn = connection_factory()
        with patch.object(
            conn,
            "_ensure_connect_task",
            new_callable=AsyncMock,
            return_value=None,
        ):
            result = await conn.async_connect()

        assert result is True

    async def test_timeout_returns_false(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """Returns False when the connect attempt times out."""

        conn = connection_factory()

        async def slow_login() -> bool:
            await asyncio.sleep(100)
            return True

        with patch.object(conn, "_login", side_effect=slow_login):
            result = await conn.async_connect(t_overwrite=0.001)

        assert result is False

    async def test_t_overwrite_used_as_timeout(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """t_overwrite overrides the instance timeout."""

        conn = connection_factory(
            timeout=100
        )  # long default — must be ignored

        async def slow_login() -> bool:
            await asyncio.sleep(100)
            return True

        with patch.object(conn, "_login", side_effect=slow_login):
            result = await conn.async_connect(t_overwrite=0.001)

        assert result is False

    @pytest.mark.parametrize("block_error", [False, True])
    async def test_timeout_is_no_error_log(
        self,
        block_error: bool,
        connection_factory: ConnectionFactory,
    ) -> None:
        """A timeout is left to the caller, many requests can wait for it."""

        conn = connection_factory()

        async def slow_login() -> bool:
            await asyncio.sleep(100)
            return True

        with (
            patch.object(conn, "_login", side_effect=slow_login),
            patch("asusrouter.connection._LOGGER") as mock_logger,
        ):
            result = await conn.async_connect(
                t_overwrite=0.001, block_error=block_error
            )

        assert result is False
        mock_logger.error.assert_not_called()

    @pytest.mark.parametrize(
        "block_error", [False, True], ids=["logs", "silent"]
    )
    async def test_inner_cancel_returns_false(
        self,
        block_error: bool,
        connection_factory: ConnectionFactory,
    ) -> None:
        """Returns False when the inner connect task is cancelled."""

        conn = connection_factory()
        with patch.object(
            conn,
            "_login",
            new_callable=AsyncMock,
            side_effect=asyncio.CancelledError(),
        ):
            result = await conn.async_connect(block_error=block_error)

        assert result is False

    async def test_outer_cancel_propagates(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """CancelledError propagates when the outer task is cancelled."""

        conn = connection_factory()
        started = asyncio.Event()

        async def blocking_login() -> bool:
            started.set()
            await asyncio.sleep(100)
            return True

        with patch.object(conn, "_login", side_effect=blocking_login):
            outer = asyncio.create_task(conn.async_connect())
            await started.wait()
            outer.cancel()
            with pytest.raises(asyncio.CancelledError):
                await outer

    async def test_login_error_propagates(
        self,
        connection_factory: ConnectionFactory,
        login: AsyncPatch,
    ) -> None:
        """Re-raises the login exception to the caller."""

        conn = connection_factory()
        login(conn, side_effect=AsusRouterError("login failed"))

        with pytest.raises(AsusRouterError):
            await conn.async_connect()

    async def test_late_login_error_not_logged_by_asyncio(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """A login failing after the awaiter timed out stays silent.

        Regression test: with wait_for + shield, asyncio logged the late
        exception on error level as "exception in shielded future".
        """

        conn = connection_factory()
        release = asyncio.Event()

        async def late_failing_login() -> bool:
            await release.wait()
            raise AsusRouterError("late failure")

        loop = asyncio.get_running_loop()
        handler = Mock()
        loop.set_exception_handler(handler)
        try:
            with patch.object(conn, "_login", side_effect=late_failing_login):
                result = await conn.async_connect(
                    t_overwrite=0.001, block_error=True
                )
                assert result is False
                # Let the still-running connect task fail now
                release.set()
                task = conn._connect_task
                assert task is not None
                with contextlib.suppress(AsusRouterError):
                    await task
            # Flush pending done callbacks
            await asyncio.sleep(0)
            handler.assert_not_called()
        finally:
            loop.set_exception_handler(None)

    async def test_login_returns_false_propagates(
        self,
        connection_factory: ConnectionFactory,
        login: AsyncPatch,
    ) -> None:
        """Returns False when _login completes with False (e.g. no token)."""

        conn = connection_factory()
        login(conn, return_value=False)

        result = await conn.async_connect()

        assert result is False
        assert conn._connected is False

    async def test_connect_task_cleared_after_completion(
        self,
        connection_factory: ConnectionFactory,
        login: AsyncPatch,
    ) -> None:
        """_connect_task is None after a successful connect."""

        conn = connection_factory()
        login(conn, return_value=True)

        await conn.async_connect()

        assert conn._connect_task is None

    async def test_concurrent_callers_share_one_task(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """Concurrent callers reuse a single in-flight connect task."""

        conn = connection_factory()
        login_calls = 0
        started = asyncio.Event()

        async def count_login() -> bool:
            nonlocal login_calls
            login_calls += 1
            started.set()
            await asyncio.sleep(0)
            conn._connected = True
            return True

        with patch.object(conn, "_login", side_effect=count_login):
            await asyncio.gather(conn.async_connect(), conn.async_connect())

        assert login_calls == 1


class TestEnsureConnectTask:
    """Tests for Connection._ensure_connect_task."""

    async def test_returns_none_if_already_connected(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """Returns None when already connected."""

        conn = connection_factory()
        conn._connected = True

        result = await conn._ensure_connect_task()

        assert result is None

    async def test_creates_new_task_when_none_exists(
        self,
        connection_factory: ConnectionFactory,
        login: AsyncPatch,
    ) -> None:
        """Creates and returns a new Task when _connect_task is None."""

        conn = connection_factory()
        login(conn, return_value=True)

        task = await conn._ensure_connect_task()

        assert task is not None
        assert isinstance(task, asyncio.Task)
        with contextlib.suppress(Exception):
            await task

    async def test_creates_new_task_when_previous_done(
        self,
        connection_factory: ConnectionFactory,
        login: AsyncPatch,
    ) -> None:
        """Creates a new Task and consumes a finished previous one."""

        conn = connection_factory()
        login(conn, return_value=True)
        done_task: asyncio.Task[bool] = Mock(spec=asyncio.Task)
        done_task.done.return_value = True  # type: ignore[attr-defined]
        done_task.cancelled.return_value = False  # type: ignore[attr-defined]
        done_task.exception.return_value = True  # type: ignore[attr-defined]
        conn._connect_task = done_task

        task = await conn._ensure_connect_task()

        assert task is not None
        assert task is not done_task
        # Finished task's exception is consumed to avoid "never retrieved".
        done_task.exception.assert_called_once()  # type: ignore[attr-defined]
        with contextlib.suppress(Exception):
            await task

    async def test_consumes_exception_from_previous_done_task(
        self,
        connection_factory: ConnectionFactory,
        login: AsyncPatch,
    ) -> None:
        """Swallows an exception from a finished previous task."""

        conn = connection_factory()
        login(conn, return_value=True)
        done_task: asyncio.Task[bool] = Mock(spec=asyncio.Task)
        done_task.done.return_value = True  # type: ignore[attr-defined]
        done_task.cancelled.return_value = False  # type: ignore[attr-defined]
        done_task.exception.side_effect = RuntimeError("boom")  # type: ignore[attr-defined]
        conn._connect_task = done_task

        task = await conn._ensure_connect_task()  # must not raise

        assert task is not None
        assert task is not done_task
        done_task.exception.assert_called_once()  # type: ignore[attr-defined]
        with contextlib.suppress(Exception):
            await task

    async def test_reuses_running_task(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """Returns the existing Task when it is still running."""

        conn = connection_factory()
        running_task: asyncio.Task[bool] = Mock(spec=asyncio.Task)
        running_task.done.return_value = False  # type: ignore[attr-defined]
        conn._connect_task = running_task

        task = await conn._ensure_connect_task()

        assert task is running_task


class TestClearConnectTask:
    """Tests for Connection._clear_connect_task."""

    def test_clears_done_task(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """Clears _connect_task when the task is done and matches."""

        conn = connection_factory()
        task: asyncio.Task[bool] = Mock(spec=asyncio.Task)
        task.done.return_value = True  # type: ignore[attr-defined]
        task.cancelled.return_value = False  # type: ignore[attr-defined]
        task.exception.return_value = True  # type: ignore[attr-defined]
        conn._connect_task = task

        conn._clear_connect_task(task)

        assert conn._connect_task is None

    def test_consumes_exception_without_raising(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """Consumes an unhandled task exception without re-raising it."""

        conn = connection_factory()
        task: asyncio.Task[bool] = Mock(spec=asyncio.Task)
        task.done.return_value = True  # type: ignore[attr-defined]
        task.cancelled.return_value = False  # type: ignore[attr-defined]
        task.exception.side_effect = RuntimeError("connect failed")  # type: ignore[attr-defined]
        conn._connect_task = task

        conn._clear_connect_task(task)  # must not raise

        assert conn._connect_task is None

    def test_skips_result_for_cancelled_task(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """Does not call result() for a cancelled task."""

        conn = connection_factory()
        task: asyncio.Task[bool] = Mock(spec=asyncio.Task)
        task.done.return_value = True  # type: ignore[attr-defined]
        task.cancelled.return_value = True  # type: ignore[attr-defined]
        conn._connect_task = task

        conn._clear_connect_task(task)

        task.exception.assert_not_called()  # type: ignore[attr-defined]
        assert conn._connect_task is None

    def test_does_not_clear_newer_task(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """Does not clear _connect_task when a newer task has replaced it."""

        conn = connection_factory()
        old_task: asyncio.Task[bool] = Mock(spec=asyncio.Task)
        old_task.done.return_value = True  # type: ignore[attr-defined]
        old_task.cancelled.return_value = False  # type: ignore[attr-defined]
        old_task.exception.return_value = True  # type: ignore[attr-defined]
        new_task: asyncio.Task[bool] = Mock(spec=asyncio.Task)
        conn._connect_task = new_task

        conn._clear_connect_task(old_task)

        assert conn._connect_task is new_task

    def test_no_action_when_task_not_done(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """Does nothing when the task is still running."""

        conn = connection_factory()
        task: asyncio.Task[bool] = Mock(spec=asyncio.Task)
        task.done.return_value = False  # type: ignore[attr-defined]
        conn._connect_task = task

        conn._clear_connect_task(task)

        assert conn._connect_task is task


class TestLogin:
    """Tests for Connection._login."""

    async def test_already_connected_returns_true(
        self,
        connection_factory: ConnectionFactory,
        send_request: AsyncPatch,
    ) -> None:
        """Returns True immediately when already connected; no request sent."""

        conn = connection_factory()
        conn._connected = True
        mock_send = send_request(conn)

        result = await conn._login()

        assert result is True
        mock_send.assert_not_called()

    @pytest.mark.parametrize(
        ("send_side_effect", "expected_exc", "match"),
        [
            (
                AsusRouterSSLCertificateError("bad cert"),
                AsusRouterAccessError,
                "due to the SSL certificate error",
            ),
            (
                AsusRouterAccessError("denied"),
                AsusRouterAccessError,
                "denied",
            ),
            (
                AsusRouterError("generic"),
                AsusRouterError,
                "generic",
            ),
            (
                RuntimeError("unexpected"),
                RuntimeError,
                "unexpected",
            ),
        ],
        ids=[
            "ssl_error",
            "access_error",
            "asusrouter_error",
            "unexpected_error",
        ],
    )
    async def test_send_request_error_propagates(
        self,
        send_side_effect: Exception,
        expected_exc: type[Exception],
        match: str,
        connection_factory: ConnectionFactory,
        send_request: AsyncPatch,
    ) -> None:
        """Network errors propagate with the correct type and message."""

        conn = connection_factory()
        mock_send = send_request(conn)
        mock_send.side_effect = send_side_effect

        with pytest.raises(expected_exc, match=match):
            await conn._login()

    @pytest.mark.parametrize(
        ("response_body", "expected_result"),
        [
            ('{"asus_token": "tok123"}', True),
            ('{"other_key": "value"}', False),
            ("not-json", False),
            ("[1, 2, 3]", False),
        ],
        ids=["valid_token", "no_token_key", "invalid_json", "non_dict_json"],
    )
    async def test_response_handling(
        self,
        response_body: str,
        expected_result: bool,
        connection_factory: ConnectionFactory,
        send_request: AsyncPatch,
    ) -> None:
        """Returns True only when the response contains a valid asus_token."""

        conn = connection_factory()
        mock_send = send_request(conn)
        mock_send.return_value = (200, {}, response_body)

        result = await conn._login()

        assert result is expected_result

    async def test_invalid_login_logs_error(
        self,
        connection_factory: ConnectionFactory,
        send_request: AsyncPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """An invalid login response logs at error level by default."""

        conn = connection_factory()
        send_request(conn).return_value = (200, {}, "not-json")

        with caplog.at_level(logging.DEBUG, logger="asusrouter.connection"):
            await conn._login()

        assert any(
            record.levelno == logging.ERROR
            and "Invalid login response" in record.getMessage()
            for record in caplog.records
        )

    async def test_invalid_login_suppressed_to_debug(
        self,
        connection_factory: ConnectionFactory,
        send_request: AsyncPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """With suppression on, the login error drops to debug."""

        conn = connection_factory()
        conn.set_error_suppression(True)
        send_request(conn).return_value = (200, {}, "not-json")

        with caplog.at_level(logging.DEBUG, logger="asusrouter.connection"):
            await conn._login()

        assert not any(
            record.levelno == logging.ERROR for record in caplog.records
        )
        assert any(
            record.levelno == logging.DEBUG
            and "Invalid login response" in record.getMessage()
            for record in caplog.records
        )

    async def test_success_sets_auth_state(
        self,
        connection_factory: ConnectionFactory,
        send_request: AsyncPatch,
    ) -> None:
        """On success: token, header, and connected flag are set."""

        conn = connection_factory()
        mock_send = send_request(conn)
        mock_send.return_value = (200, {}, '{"asus_token": "tok123"}')

        await conn._login()

        assert conn._connected is True
        assert conn._token == "tok123"
        assert conn._header == {
            "user-agent": USER_AGENT,
            "cookie": "asus_token=tok123",
        }

    @pytest.mark.parametrize(
        ("headers", "api_level", "httpd_version"),
        [
            ({"AiHOMEAPILevel": "23", "Httpd_AiHome_Ver": "0"}, 23, 0),
            ({}, None, None),
            ({"AiHOMEAPILevel": "x", "Httpd_AiHome_Ver": ""}, None, None),
        ],
        ids=["reported", "missing", "invalid"],
    )
    async def test_reads_api_headers(
        self,
        headers: dict[str, str],
        api_level: int | None,
        httpd_version: int | None,
        connection_factory: ConnectionFactory,
        send_request: AsyncPatch,
    ) -> None:
        """The login reply headers give the API level and HTTPD version."""

        conn = connection_factory()
        send_request(conn).return_value = (
            200,
            headers,
            '{"asus_token": "tok123"}',
        )

        await conn._login()

        assert conn.api_level == api_level
        assert conn.httpd_version == httpd_version

    async def test_refused_credentials_block_next_login(
        self,
        connection_factory: ConnectionFactory,
        send_request: AsyncPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Refused credentials are never sent to the device again."""

        conn = connection_factory()
        mock_send = send_request(conn)
        mock_send.side_effect = AsusRouterAccessError(
            "Access error", error=ARAccessError.CREDENTIALS
        )

        with caplog.at_level(logging.ERROR):
            with pytest.raises(AsusRouterAccessError):
                await conn._login()
            with pytest.raises(AsusRouterAccessError) as raised:
                await conn._login()

        assert conn._credentials_refused is True
        # Every retry would feed the device lockout
        mock_send.assert_awaited_once()
        assert raised.value.error is ARAccessError.CREDENTIALS
        assert "refused the credentials" in caplog.text

    @pytest.mark.parametrize(
        "error",
        [
            # The device lifts this lock on its own
            AsusRouterAccessError(
                "Access error",
                error=ARAccessError.TRY_AGAIN,
                timeout=60,
            ),
            AsusRouterAccessError("Access error", error=ARAccessError.CAPTCHA),
            AsusRouterAccessError("Access error"),
            AsusRouterError("generic"),
        ],
        ids=["try_again", "captcha", "no_code", "asusrouter_error"],
    )
    async def test_other_errors_allow_next_login(
        self,
        error: Exception,
        connection_factory: ConnectionFactory,
        send_request: AsyncPatch,
    ) -> None:
        """Only refused credentials block the next login."""

        conn = connection_factory()
        mock_send = send_request(conn)
        mock_send.side_effect = error

        for _ in range(2):
            with pytest.raises(type(error)):
                await conn._login()

        assert conn._credentials_refused is False
        assert mock_send.await_count == 2

    async def test_race_does_not_overwrite_token(
        self,
        connection_factory: ConnectionFactory,
        send_request: AsyncPatch,
    ) -> None:
        """Winning token is kept when another task connects first."""

        conn = connection_factory()
        mock_send = send_request(conn)

        async def side_effect(*_: Any, **__: Any) -> tuple[int, dict, str]:
            conn._connected = True
            conn._token = "winning-token"
            return (200, {}, '{"asus_token": "late-token"}')

        mock_send.side_effect = side_effect

        result = await conn._login()

        assert result is True
        assert conn._token == "winning-token"


class TestAsyncDisconnect:
    """Tests for Connection.async_disconnect."""

    async def test_not_connected_returns_true(
        self,
        connection_factory: ConnectionFactory,
        send_request: AsyncPatch,
    ) -> None:
        """Returns True immediately without sending a request."""

        conn = connection_factory()
        conn._connected = False
        mock_send = send_request(conn)

        result = await conn.async_disconnect()

        assert result is True
        mock_send.assert_not_called()

    @pytest.mark.parametrize(
        ("side_effect", "return_value", "expected", "reset_called"),
        [
            (AsusRouterLogoutError("ok"), None, True, True),
            (AsusRouterError("fail"), None, False, False),
            (None, (200, {}, ""), True, True),
        ],
        ids=["logout_error_success", "asusrouter_error", "unexpected_200"],
    )
    async def test_disconnect_outcomes(
        self,
        side_effect: Exception | None,
        return_value: Any,
        expected: bool,
        reset_called: bool,
        connection_factory: ConnectionFactory,
        send_request: AsyncPatch,
        reset_auth: SyncPatch,
    ) -> None:
        """Covers the three possible outcomes of the LOGOUT request."""

        conn = connection_factory()
        conn._connected = True
        mock_send = send_request(conn)
        mock_reset = reset_auth(conn)
        if side_effect is not None:
            mock_send.side_effect = side_effect
        else:
            mock_send.return_value = return_value

        result = await conn.async_disconnect()

        assert result is expected
        if reset_called:
            mock_reset.assert_called_once()
        else:
            mock_reset.assert_not_called()

    async def test_cancels_and_awaits_inflight_connect_task(
        self,
        connection_factory: ConnectionFactory,
        send_request: AsyncPatch,
        reset_auth: SyncPatch,
    ) -> None:
        """In-flight connect task is cancelled before the logout request."""

        conn = connection_factory()
        conn._connected = True

        async def blocking() -> bool:
            await asyncio.sleep(100)
            return True

        inflight = asyncio.create_task(blocking())
        conn._connect_task = inflight
        mock_send = send_request(conn)
        mock_send.side_effect = AsusRouterLogoutError("ok")
        reset_auth(conn)

        await conn.async_disconnect()

        assert inflight.cancelled()
        assert conn._connect_task is None


class TestResetAuth:
    """Tests for Connection.reset_auth."""

    @pytest.mark.parametrize(
        ("connected", "token", "header", "expect_cleared"),
        [
            (True, "tok", {"user-agent": "ua"}, True),
            (False, "tok", {"user-agent": "ua"}, False),
        ],
        ids=["connected", "not_connected"],
    )
    def test_reset_auth(
        self,
        connected: bool,
        token: str | None,
        header: dict[str, str] | None,
        expect_cleared: bool,
        connection_factory: ConnectionFactory,
    ) -> None:
        """Clears auth state only when connected; early-returns otherwise."""

        conn = connection_factory()
        conn._connected = connected
        conn._token = token
        conn._header = header

        conn.reset_auth()

        if expect_cleared:
            assert conn._connected is False
            assert conn._token is None
            assert conn._header is None
        else:
            assert conn._token == token
            assert conn._header == header


class TestAsyncSetCredentials:
    """Tests for Connection.async_set_credentials."""

    async def test_swaps_credentials_and_regenerates_auth(
        self,
        connection_factory: ConnectionFactory,
        async_connect: AsyncPatch,
        reset_auth: SyncPatch,
    ) -> None:
        """New credentials replace the stored ones and the auth payload."""

        conn = connection_factory()
        async_connect(conn, return_value=True)
        reset_auth(conn)
        expected_payload, expected_headers = generate_credentials(
            "newuser", "newpass"
        )

        with patch(
            "asusrouter.connection.asyncio.sleep", new_callable=AsyncMock
        ):
            result = await conn.async_set_credentials("newuser", "newpass")

        assert result is True
        assert conn._username == "newuser"
        assert conn._password == "newpass"
        assert conn.username == "newuser"
        assert conn.password == "newpass"
        assert conn._auth_payload == expected_payload
        assert conn._auth_headers == expected_headers

    async def test_success_first_attempt(
        self,
        connection_factory: ConnectionFactory,
        async_connect: AsyncPatch,
        reset_auth: SyncPatch,
    ) -> None:
        """A successful reconnect drops old auth and toggles suppression."""

        conn = connection_factory()
        mock_connect = async_connect(conn, return_value=True)
        mock_reset = reset_auth(conn)

        with (
            patch(
                "asusrouter.connection.asyncio.sleep", new_callable=AsyncMock
            ),
            patch.object(conn, "set_error_suppression") as mock_suppress,
        ):
            result = await conn.async_set_credentials("newuser", "newpass")

        assert result is True
        mock_reset.assert_called_once()
        mock_connect.assert_awaited_once()
        assert [c.args[0] for c in mock_suppress.call_args_list] == [
            True,
            False,
        ]

    async def test_cancels_inflight_connect_task(
        self,
        connection_factory: ConnectionFactory,
        async_connect: AsyncPatch,
        reset_auth: SyncPatch,
    ) -> None:
        """A login started with the old credentials is cancelled first."""

        conn = connection_factory()

        async def blocking() -> bool:
            await asyncio.Event().wait()
            return True

        inflight = asyncio.create_task(blocking())
        await asyncio.sleep(0)
        conn._connect_task = inflight
        async_connect(conn, return_value=True)
        reset_auth(conn)

        with patch(
            "asusrouter.connection.asyncio.sleep", new_callable=AsyncMock
        ):
            result = await conn.async_set_credentials("newuser", "newpass")

        assert result is True
        assert inflight.cancelled()
        assert conn._connect_task is None

    async def test_restores_previous_error_suppression(
        self,
        connection_factory: ConnectionFactory,
        async_connect: AsyncPatch,
        reset_auth: SyncPatch,
    ) -> None:
        """Suppression is restored to its prior value, not forced off."""

        conn = connection_factory()
        conn._suppress_errors = True  # an outer caller already suppressed
        async_connect(conn, return_value=True)
        reset_auth(conn)

        with patch(
            "asusrouter.connection.asyncio.sleep", new_callable=AsyncMock
        ):
            await conn.async_set_credentials("newuser", "newpass")

        assert conn._suppress_errors is True

    async def test_retries_until_success(
        self,
        connection_factory: ConnectionFactory,
        async_connect: AsyncPatch,
        reset_auth: SyncPatch,
    ) -> None:
        """Reconnect is retried while httpd is still down."""

        conn = connection_factory()
        mock_connect = async_connect(conn)
        mock_connect.side_effect = [False, False, True]
        reset_auth(conn)

        with patch(
            "asusrouter.connection.asyncio.sleep", new_callable=AsyncMock
        ) as mock_sleep:
            result = await conn.async_set_credentials("newuser", "newpass")

        assert result is True
        assert mock_connect.await_count == 3
        # Initial settle delay plus one wait between each failed retry
        assert mock_sleep.await_count == 3

    async def test_connect_error_is_caught(
        self,
        connection_factory: ConnectionFactory,
        async_connect: AsyncPatch,
        reset_auth: SyncPatch,
    ) -> None:
        """A raised connection error is swallowed and the retry continues."""

        conn = connection_factory()
        mock_connect = async_connect(conn)
        mock_connect.side_effect = [AsusRouterError("down"), True]
        reset_auth(conn)

        with patch(
            "asusrouter.connection.asyncio.sleep", new_callable=AsyncMock
        ):
            result = await conn.async_set_credentials("newuser", "newpass")

        assert result is True
        assert mock_connect.await_count == 2

    async def test_stale_credentials_error_is_retried(
        self,
        connection_factory: ConnectionFactory,
        async_connect: AsyncPatch,
        reset_auth: SyncPatch,
    ) -> None:
        """A login refused while httpd reloads is retried."""

        conn = connection_factory()
        mock_connect = async_connect(conn)
        mock_connect.side_effect = [
            AsusRouterAccessError(
                "Access error", error=ARAccessError.CREDENTIALS
            ),
            True,
        ]
        reset_auth(conn)

        with patch(
            "asusrouter.connection.asyncio.sleep", new_callable=AsyncMock
        ):
            result = await conn.async_set_credentials("newuser", "newpass")

        assert result is True
        assert mock_connect.await_count == 2

    @pytest.mark.parametrize(
        "error",
        [
            # The device started asking for a captcha
            AsusRouterAccessError("Access error", error=ARAccessError.CAPTCHA),
            # Too many failed logins already; it is counting down a lock
            AsusRouterAccessError(
                "Access error",
                error=ARAccessError.TRY_AGAIN,
                timeout=60,
            ),
            # No code carried at all - not provably a stale-credentials bounce
            AsusRouterAccessError("Access error"),
        ],
        ids=["captcha", "try_again", "no_code"],
    )
    async def test_other_access_error_stops_knocking(
        self,
        connection_factory: ConnectionFactory,
        async_connect: AsyncPatch,
        reset_auth: SyncPatch,
        error: AsusRouterAccessError,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """Anything but stale credentials aborts before attempts run out."""

        conn = connection_factory()
        mock_connect = async_connect(conn)
        mock_connect.side_effect = error
        reset_auth(conn)

        with (
            patch(
                "asusrouter.connection.asyncio.sleep", new_callable=AsyncMock
            ),
            caplog.at_level(logging.ERROR),
        ):
            result = await conn.async_set_credentials("newuser", "newpass")

        assert result is False
        # Stopped on the first refusal instead of feeding the lockout
        assert mock_connect.await_count == 1
        # The user has to know the session is dead and may need to step in
        assert "refused the new session" in caplog.text

    async def test_refused_credentials_unblocked(
        self,
        connection_factory: ConnectionFactory,
        async_connect: AsyncPatch,
        reset_auth: SyncPatch,
    ) -> None:
        """Every attempt and a later manual reconnect may log in again."""

        conn = connection_factory()
        conn._credentials_refused = True
        blocked: list[bool] = []

        async def refuse(*_: Any, **__: Any) -> bool:
            blocked.append(conn._credentials_refused)
            conn._credentials_refused = True
            raise AsusRouterAccessError(
                "Access error", error=ARAccessError.CREDENTIALS
            )

        async_connect(conn).side_effect = refuse
        reset_auth(conn)

        with patch(
            "asusrouter.connection.asyncio.sleep", new_callable=AsyncMock
        ):
            result = await conn.async_set_credentials("newuser", "newpass")

        assert result is False
        assert blocked == [False, False, False]
        assert conn._credentials_refused is False

    async def test_attempts_are_capped_but_credentials_kept(
        self,
        connection_factory: ConnectionFactory,
        async_connect: AsyncPatch,
        reset_auth: SyncPatch,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """A device that never comes back costs a bounded number of logins."""

        conn = connection_factory()
        mock_connect = async_connect(conn, return_value=False)
        reset_auth(conn)

        with (
            patch(
                "asusrouter.connection.asyncio.sleep", new_callable=AsyncMock
            ),
            patch.object(conn, "set_error_suppression") as mock_suppress,
            caplog.at_level(logging.ERROR),
        ):
            result = await conn.async_set_credentials("newuser", "newpass")

        assert result is False
        assert mock_connect.await_count == 3
        # Suppression must not hide the give-up from the user
        assert "could not be established" in caplog.text
        # New credentials persist so a later normal connect uses them
        assert conn._username == "newuser"
        assert conn._password == "newpass"
        # Suppression is always restored, even when giving up
        assert mock_suppress.call_args_list[-1].args[0] is False
