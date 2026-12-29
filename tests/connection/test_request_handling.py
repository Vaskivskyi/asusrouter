"""Tests for connection module — request handling."""

from __future__ import annotations

import asyncio
import ssl
from typing import Any
from unittest.mock import AsyncMock, MagicMock, Mock, patch
from urllib.parse import quote

import aiohttp
import pytest

from asusrouter.config.connection import ARConnectionConfigKey as ARCCKey
from asusrouter.connection import ConnectionFallback
from asusrouter.const import (
    DEFAULT_PORT_HTTP,
    DEFAULT_TIMEOUT_CONNECT,
    RequestType,
)
from asusrouter.error import (
    AsusRouter404Error,
    AsusRouterAccessError,
    AsusRouterConnectionError,
    AsusRouterError,
    AsusRouterSSLCertificateError,
    AsusRouterTimeoutError,
)
from asusrouter.modules.endpoint import AREndpoint
from tests.helpers import AsyncPatch, ConnectionFactory, SyncPatch


class TestEnsureSession:
    """Tests for Connection._ensure_session."""

    async def test_session_none_creates_session(
        self,
        connection_factory: ConnectionFactory,
        async_connect: AsyncPatch,
        new_session: SyncPatch,
    ) -> None:
        """Creates session when _session is None; does not reconnect."""

        conn = connection_factory()
        conn._session = None
        mock_new_session = new_session(conn)
        mock_connect = async_connect(conn)

        await conn._ensure_session()

        mock_new_session.assert_called_once()
        mock_connect.assert_not_called()
        assert conn._session is mock_new_session.return_value

    async def test_session_open_no_action(
        self,
        connection_factory: ConnectionFactory,
        async_connect: AsyncPatch,
        new_session: SyncPatch,
    ) -> None:
        """Does nothing when session is already open."""

        conn = connection_factory()
        open_session = MagicMock()
        open_session.closed = False
        conn._session = open_session
        mock_new_session = new_session(conn)
        mock_connect = async_connect(conn)

        await conn._ensure_session()

        mock_new_session.assert_not_called()
        mock_connect.assert_not_called()
        assert conn._session is open_session

    async def test_session_closed_resets_and_reconnects(
        self,
        connection_factory: ConnectionFactory,
        new_session: SyncPatch,
    ) -> None:
        """Resets auth, creates new session, reconnects on closed session."""

        conn = connection_factory()
        conn._connected = True
        conn._token = "old"
        closed_session = MagicMock()
        closed_session.closed = True
        conn._session = closed_session
        mock_new_session = new_session(conn)

        async def set_connected() -> bool:
            conn._connected = True
            return True

        with patch.object(conn, "async_connect", side_effect=set_connected):
            await conn._ensure_session()

        assert conn._connected is True
        mock_new_session.assert_called_once()
        assert conn._session is mock_new_session.return_value

    async def test_session_closed_reconnect_fails_raises(
        self,
        connection_factory: ConnectionFactory,
        new_session: SyncPatch,
        async_connect: AsyncPatch,
    ) -> None:
        """Raises AsusRouterTimeoutError when reconnect fails."""

        conn = connection_factory()
        conn._connected = False
        closed_session = MagicMock()
        closed_session.closed = True
        conn._session = closed_session
        new_session(conn)
        async_connect(conn, return_value=False)  # does not set _connected

        with pytest.raises(
            AsusRouterTimeoutError, match="could not reconnect"
        ):
            await conn._ensure_session()

    async def test_session_closed_in_login_context_skips_reconnect(
        self,
        connection_factory: ConnectionFactory,
        new_session: SyncPatch,
        async_connect: AsyncPatch,
    ) -> None:
        """Recreates session but skips reconnect when in login task."""

        conn = connection_factory()
        closed_session = MagicMock()
        closed_session.closed = True
        conn._session = closed_session
        mock_new_session = new_session(conn)
        mock_connect = async_connect(conn)

        async def login_body() -> None:
            conn._connect_task = asyncio.current_task()
            await conn._ensure_session()

        await asyncio.create_task(login_body())

        mock_new_session.assert_called_once()
        mock_connect.assert_not_called()
        assert conn._session is mock_new_session.return_value


class TestAsyncQuery:
    """Tests for Connection.async_query."""

    @pytest.mark.parametrize(
        ("initial_connected", "connect_sets_connected", "expected_exc"),
        [
            (True, False, None),
            (False, True, None),
            (False, False, AsusRouterTimeoutError),
        ],
        ids=["already_connected", "connects_then_sends", "connect_fails"],
    )
    async def test_connection_guard(
        self,
        initial_connected: bool,
        connect_sets_connected: bool,
        expected_exc: type[BaseException] | None,
        connection_factory: ConnectionFactory,
        async_connect: AsyncPatch,
        send_request: AsyncPatch,
    ) -> None:
        """Connects if needed; raises on timeout; passes result on success."""

        conn = connection_factory()
        conn._connected = initial_connected

        async def connect_side_effect() -> bool:
            if connect_sets_connected:
                conn._connected = True
            return connect_sets_connected

        mock_connect = async_connect(conn, side_effect=connect_side_effect)
        mock_send = send_request(conn, return_value=(200, {}, "ok"))

        if expected_exc:
            with pytest.raises(expected_exc, match="initial connection"):
                await conn.async_query(AREndpoint.LOGIN)
            mock_send.assert_not_called()
        else:
            result = await conn.async_query(AREndpoint.LOGIN)
            assert result == (200, {}, "ok")
            mock_send.assert_called_once()

        if not initial_connected:
            mock_connect.assert_called_once()
        else:
            mock_connect.assert_not_called()

    async def test_passes_all_params_to_send_request(
        self,
        connection_factory: ConnectionFactory,
        send_request: AsyncPatch,
    ) -> None:
        """Passes all args through to _send_request unchanged."""

        conn = connection_factory()
        conn._connected = True
        mock_send = send_request(conn, return_value=(200, {}, "ok"))

        await conn.async_query(
            AREndpoint.LOGOUT,
            payload="body",
            headers={"x": "y"},
            request_type=RequestType.GET,
        )

        mock_send.assert_called_once_with(
            AREndpoint.LOGOUT, "body", {"x": "y"}, RequestType.GET
        )


class TestSendRequest:
    """Tests for Connection._send_request."""

    _ENDPOINT = AREndpoint.LOGIN

    def _open_session(self, conn: Any) -> None:
        """Give conn an open mock session so _ensure_session is a no-op."""

        mock = MagicMock()
        mock.closed = False
        conn._session = mock

    @pytest.mark.parametrize(
        ("make_return", "make_exc", "expected_exc"),
        [
            ((200, {}, "ok"), None, None),
            ((404, {}, ""), None, AsusRouter404Error),
            ((403, {}, ""), None, AsusRouterAccessError),
            (
                None,
                aiohttp.ClientConnectionError("err"),
                AsusRouterConnectionError,
            ),
            (None, aiohttp.ClientOSError("err"), AsusRouterConnectionError),
            (
                None,
                aiohttp.ClientPayloadError("err"),
                AsusRouterConnectionError,
            ),
            (None, TimeoutError("t/o"), AsusRouterTimeoutError),
            (None, asyncio.CancelledError(), asyncio.CancelledError),
            (None, AsusRouterError("known"), AsusRouterError),
            (None, RuntimeError("boom"), RuntimeError),
        ],
        ids=[
            "success",
            "404",
            "non_200",
            "client_connection_error",
            "client_os_error",
            "client_payload_error",
            "timeout",
            "cancelled_propagates",
            "asusrouter_error_passthrough",
            "unexpected_raised",
        ],
    )
    async def test_response_and_exception_handling(
        self,
        make_return: tuple[int, dict, str] | None,
        make_exc: Exception | None,
        expected_exc: type[BaseException] | None,
        connection_factory: ConnectionFactory,
        make_request: AsyncPatch,
    ) -> None:
        """Covers success, status-check errors, and exception propagation."""

        conn = connection_factory()
        self._open_session(conn)

        if make_exc is not None:
            make_request(conn, side_effect=make_exc)
        else:
            make_request(conn, return_value=make_return)

        if expected_exc:
            with pytest.raises(expected_exc):
                await conn._send_request(self._ENDPOINT)
        else:
            result = await conn._send_request(self._ENDPOINT)
            assert result == make_return

    async def test_error_status_content_raises(
        self,
        connection_factory: ConnectionFactory,
        make_request: AsyncPatch,
    ) -> None:
        """Calls handle_access_error and raises on error_status in body."""

        conn = connection_factory()
        self._open_session(conn)
        content = '{"error_status": "8"}'
        make_request(conn, return_value=(200, {}, content))

        with patch("asusrouter.connection.handle_access_error") as mock_handle:
            mock_handle.side_effect = AsusRouterAccessError("blocked")
            with pytest.raises(AsusRouterAccessError):
                await conn._send_request(self._ENDPOINT)
            mock_handle.assert_called_once_with(
                self._ENDPOINT, 200, {}, content
            )

    @pytest.mark.parametrize(
        ("strict_ssl", "allow_fallback", "expected_exc"),
        [
            (True, True, AsusRouterSSLCertificateError),
            (False, False, AsusRouterSSLCertificateError),
            (False, True, None),
        ],
        ids=[
            "strict_blocks",
            "no_fallback_raises",
            "non_strict_with_fallback",
        ],
    )
    async def test_ssl_cert_verification_error(
        self,
        strict_ssl: bool,
        allow_fallback: bool,
        expected_exc: type[Exception] | None,
        connection_factory: ConnectionFactory,
        make_request: AsyncPatch,
        fallback: AsyncPatch,
    ) -> None:
        """SSL cert error: strict and no-fallback raise; non-strict retries."""

        conn = connection_factory(
            config={
                ARCCKey.STRICT_SSL: strict_ssl,
                ARCCKey.ALLOW_FALLBACK: allow_fallback,
            }
        )
        self._open_session(conn)
        mock_fallback = fallback(conn)

        call_count = 0

        async def ssl_then_ok(*_: Any) -> tuple[int, dict, str]:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise aiohttp.ClientConnectorSSLError(
                    MagicMock(), ssl.SSLCertVerificationError()
                )
            return (200, {}, "ok")

        make_request(conn, side_effect=ssl_then_ok)

        if expected_exc:
            with pytest.raises(expected_exc):
                await conn._send_request(self._ENDPOINT)
            mock_fallback.assert_not_called()
        else:
            result = await conn._send_request(self._ENDPOINT)
            assert result == (200, {}, "ok")
            mock_fallback.assert_called_once()
            # Discovery complete: tracker cleared, config locked.
            assert not conn._used_fallbacks
            assert conn.config.get(ARCCKey.ALLOW_FALLBACK) is False

    @pytest.mark.parametrize(
        ("allow_fallback", "expected_exc"),
        [(True, None), (False, AsusRouterConnectionError)],
        ids=["fallback_dispatched", "no_fallback_raises"],
    )
    async def test_client_connector_error(
        self,
        allow_fallback: bool,
        expected_exc: type[Exception] | None,
        connection_factory: ConnectionFactory,
        make_request: AsyncPatch,
        reset_auth: SyncPatch,
    ) -> None:
        """ClientConnectorError fallback path or raises and resets auth."""

        conn = connection_factory(
            config={ARCCKey.ALLOW_FALLBACK: allow_fallback}
        )
        self._open_session(conn)
        make_request(
            conn,
            side_effect=aiohttp.ClientConnectorError(Mock(), Mock()),
        )
        mock_reset = reset_auth(conn)

        if allow_fallback:
            with patch.object(
                conn,
                "_handle_fallback",
                new_callable=AsyncMock,
                return_value=(200, {}, "ok"),
            ) as mock_fallback:
                result = await conn._send_request(self._ENDPOINT)

            assert result == (200, {}, "ok")
            mock_fallback.assert_called_once_with(
                callback=conn._send_request,
                endpoint=self._ENDPOINT,
                payload=None,
                headers=None,
                request_type=RequestType.POST,
            )
            mock_reset.assert_not_called()
        else:
            with pytest.raises(AsusRouterConnectionError):
                await conn._send_request(self._ENDPOINT)
            mock_reset.assert_called_once()

    @pytest.mark.parametrize(
        ("allow_multiple", "used"),
        [(True, True), (False, True), (True, False), (False, False)],
        ids=[
            "multiple_used_no_lock",
            "single_used_locks",
            "multiple_unused_no_lock",
            "single_unused_locks",
        ],
    )
    async def test_fallback_tracker_on_success(
        self,
        allow_multiple: bool,
        used: bool,
        connection_factory: ConnectionFactory,
        make_request: AsyncPatch,
    ) -> None:
        """Clears used fallbacks and locks unless multiple are allowed."""

        conn = connection_factory(
            config={
                ARCCKey.ALLOW_FALLBACK: True,
                ARCCKey.ALLOW_MULTIPLE_FALLBACKS: allow_multiple,
            }
        )
        self._open_session(conn)
        make_request(conn, return_value=(200, {}, "ok"))
        if used:
            conn._used_fallbacks.add(ConnectionFallback.HTTP)

        await conn._send_request(self._ENDPOINT)

        assert not conn._used_fallbacks
        assert conn.config.get(ARCCKey.ALLOW_FALLBACK) is allow_multiple


class TestAsyncMakeRequestRetried:
    """Tests for Connection._async_make_request_retried."""

    _OK = (200, {}, "ok")

    @pytest.mark.parametrize(
        ("endpoint", "error"),
        [
            (
                AREndpoint.START_APPLY,
                aiohttp.ClientConnectionResetError("closing"),
            ),
            (
                AREndpoint.START_APPLY,
                aiohttp.ClientConnectorError(Mock(), OSError("reset")),
            ),
            (
                AREndpoint.START_APPLY,
                aiohttp.ConnectionTimeoutError("stalled"),
            ),
            (AREndpoint.FETCH_DATA, aiohttp.ClientOSError(None, "body")),
            (AREndpoint.FETCH_DATA, aiohttp.ServerDisconnectedError()),
        ],
        ids=[
            "reset_write",
            "connector_write",
            "connect_timeout_write",
            "os_error_read",
            "disconnected_read",
        ],
    )
    async def test_repeats_once(
        self,
        endpoint: AREndpoint,
        error: Exception,
        connection_factory: ConnectionFactory,
        make_request: AsyncPatch,
    ) -> None:
        """A dropped connection repeats the request once."""

        conn = connection_factory()
        mock = make_request(conn, side_effect=[error, self._OK])

        result = await conn._async_make_request_retried(endpoint, "p")

        assert result == self._OK
        assert mock.await_count == 2

    @pytest.mark.parametrize(
        ("endpoint", "error"),
        [
            (AREndpoint.START_APPLY, aiohttp.ClientOSError(None, "body")),
            (AREndpoint.START_APPLY, aiohttp.ServerDisconnectedError()),
            (
                AREndpoint.FETCH_DATA,
                aiohttp.ClientConnectorSSLError(Mock(), ssl.SSLError()),
            ),
            (AREndpoint.FETCH_DATA, TimeoutError("t/o")),
        ],
        ids=["os_error_write", "disconnected_write", "ssl", "timeout"],
    )
    async def test_raises_without_repeat(
        self,
        endpoint: AREndpoint,
        error: Exception,
        connection_factory: ConnectionFactory,
        make_request: AsyncPatch,
    ) -> None:
        """Other errors and a possibly handled write are not repeated."""

        conn = connection_factory()
        mock = make_request(conn, side_effect=error)

        with pytest.raises(type(error)):
            await conn._async_make_request_retried(endpoint)

        assert mock.await_count == 1

    @pytest.mark.parametrize(
        "first",
        [
            aiohttp.ConnectionTimeoutError("stalled"),
            aiohttp.ClientConnectionResetError("closing"),
        ],
        ids=["stalled", "reset"],
    )
    async def test_repeats_stalled_twice(
        self,
        first: Exception,
        connection_factory: ConnectionFactory,
        make_request: AsyncPatch,
    ) -> None:
        """A repeat without a connection is repeated once more."""

        conn = connection_factory()
        mock = make_request(
            conn,
            side_effect=[
                first,
                aiohttp.ConnectionTimeoutError("stalled"),
                self._OK,
            ],
        )

        result = await conn._async_make_request_retried(
            AREndpoint.START_APPLY, "p"
        )

        assert result == self._OK
        assert mock.await_count == 3

    async def test_stalled_fails(
        self,
        connection_factory: ConnectionFactory,
        make_request: AsyncPatch,
    ) -> None:
        """A device which stays silent fails after two repeats."""

        conn = connection_factory()
        mock = make_request(
            conn, side_effect=aiohttp.ConnectionTimeoutError("stalled")
        )

        with pytest.raises(aiohttp.ConnectionTimeoutError):
            await conn._async_make_request_retried(AREndpoint.FETCH_DATA)

        assert mock.await_count == 3

    async def test_repeat_fails(
        self,
        connection_factory: ConnectionFactory,
        make_request: AsyncPatch,
    ) -> None:
        """A second failure is raised."""

        conn = connection_factory()
        mock = make_request(
            conn,
            side_effect=[
                aiohttp.ClientConnectionResetError("closing"),
                aiohttp.ServerDisconnectedError(),
            ],
        )

        with pytest.raises(aiohttp.ServerDisconnectedError):
            await conn._async_make_request_retried(AREndpoint.FETCH_DATA)

        assert mock.await_count == 2

    async def test_success(
        self,
        connection_factory: ConnectionFactory,
        make_request: AsyncPatch,
    ) -> None:
        """A successful request is made once."""

        conn = connection_factory()
        mock = make_request(conn, return_value=self._OK)

        result = await conn._async_make_request_retried(AREndpoint.FETCH_DATA)

        assert result == self._OK
        mock.assert_awaited_once_with(
            AREndpoint.FETCH_DATA, None, None, RequestType.POST
        )


class TestMakeRequest:
    """Tests for Connection._make_request."""

    _HOST = "router"
    _PORT = DEFAULT_PORT_HTTP
    _DEFAULT_HEADERS: dict[str, str] = {"default": "header"}
    _SESSION_TIMEOUT = aiohttp.ClientTimeout(
        total=60, connect=50, sock_read=40, sock_connect=30
    )

    def _setup_conn(self, conn: Any) -> MagicMock:
        """Configure conn for URL building and return the session mock."""

        conn._hostname = self._HOST
        conn.config.set(ARCCKey.PORT, self._PORT)
        conn.config.set(ARCCKey.USE_SSL, False)
        conn._header = self._DEFAULT_HEADERS
        conn._response_callback = None
        mock_session = MagicMock()
        mock_session.closed = False
        mock_session.timeout = self._SESSION_TIMEOUT
        conn._session = mock_session
        return mock_session

    def _make_response_cm(
        self, status: int, headers: dict[str, str], text: str
    ) -> AsyncMock:
        """Create an async context manager mock for a response."""

        mock_response = MagicMock()
        mock_response.status = status
        mock_response.headers = headers
        mock_response.text = AsyncMock(return_value=text)
        mock_cm = AsyncMock()
        mock_cm.__aenter__.return_value = mock_response
        mock_cm.__aexit__.return_value = None
        return mock_cm

    async def test_no_session(
        self, connection_factory: ConnectionFactory
    ) -> None:
        """A missing session raises a connection error."""

        conn = connection_factory()
        self._setup_conn(conn)
        conn._session = None

        with pytest.raises(AsusRouterConnectionError, match="No HTTP session"):
            await conn._make_request(AREndpoint.LOGIN)

    @pytest.mark.parametrize(
        ("request_type", "payload", "expect_data", "url_suffix"),
        [
            (
                RequestType.POST,
                "data",
                quote("data"),
                f"/{AREndpoint.LOGIN.value}",
            ),
            (RequestType.POST, None, None, f"/{AREndpoint.LOGIN.value}"),
            (
                RequestType.GET,
                "a=1;b=2",
                None,
                f"/{AREndpoint.LOGIN.value}?a=1&b=2",
            ),
            (RequestType.GET, None, None, f"/{AREndpoint.LOGIN.value}"),
        ],
        ids=[
            "post_with_payload",
            "post_no_payload",
            "get_with_params",
            "get_no_params",
        ],
    )
    async def test_request_construction(
        self,
        request_type: RequestType,
        payload: str | None,
        expect_data: str | None,
        url_suffix: str,
        connection_factory: ConnectionFactory,
    ) -> None:
        """Builds correct URL and data argument for each request type."""

        conn = connection_factory()
        mock_session = self._setup_conn(conn)
        mock_session.request = MagicMock(
            return_value=self._make_response_cm(200, {}, "ok")
        )

        await conn._make_request(
            AREndpoint.LOGIN,
            payload=payload,
            headers=None,
            request_type=request_type,
        )

        expected_url = f"http://{self._HOST}:{self._PORT}{url_suffix}"
        mock_session.request.assert_called_once_with(
            request_type.value,
            expected_url,
            data=expect_data,
            headers=self._DEFAULT_HEADERS,
            ssl=conn.config.get(ARCCKey.VERIFY_SSL),
            timeout=aiohttp.ClientTimeout(
                total=60,
                connect=50,
                sock_read=40,
                sock_connect=DEFAULT_TIMEOUT_CONNECT,
            ),
        )

    async def test_raw_payload_endpoint_not_quoted(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """A raw-payload POST endpoint sends the body verbatim."""

        conn = connection_factory()
        mock_session = self._setup_conn(conn)
        mock_session.request = MagicMock(
            return_value=self._make_response_cm(200, {}, "ok")
        )

        await conn._make_request(
            AREndpoint.RUN_SPEEDTEST,
            payload="type=&id=",
            request_type=RequestType.POST,
        )

        # The form-encoded body must survive without re-quoting
        assert mock_session.request.call_args.kwargs["data"] == "type=&id="

    async def test_semaphore_bounds_concurrent_requests(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """No more than MAX_CONCURRENT_REQUESTS hold the session at once."""

        conn = connection_factory(config={ARCCKey.MAX_CONCURRENT_REQUESTS: 2})
        mock_session = self._setup_conn(conn)

        active = 0
        peak = 0

        async def slow_text(*_a: Any, **_k: Any) -> str:
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.01)
            active -= 1
            return "ok"

        def new_cm(*_a: Any, **_k: Any) -> AsyncMock:
            response = MagicMock()
            response.status = 200
            response.headers = {}
            response.text = AsyncMock(side_effect=slow_text)
            cm = AsyncMock()
            cm.__aenter__.return_value = response
            cm.__aexit__.return_value = None
            return cm

        mock_session.request = MagicMock(side_effect=new_cm)

        await asyncio.gather(
            *(conn._make_request(AREndpoint.LOGIN) for _ in range(6))
        )

        assert peak == 2

    async def test_logs_when_sent(
        self,
        connection_factory: ConnectionFactory,
        log_request: SyncPatch,
    ) -> None:
        """A request is logged when it is sent, not while it waits."""

        conn = connection_factory()
        mock_session = self._setup_conn(conn)
        mock_log = log_request(conn)
        mock_session.request = MagicMock(
            return_value=self._make_response_cm(200, {}, "ok")
        )

        async with conn._request_semaphore:
            task = asyncio.create_task(
                conn._make_request(AREndpoint.LOGIN, payload="p")
            )
            await asyncio.sleep(0)
            mock_log.assert_not_called()

        await task

        mock_log.assert_called_once_with(AREndpoint.LOGIN, "p")

    async def test_custom_headers_override_default(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """Custom headers replace self._header when provided."""

        conn = connection_factory()
        mock_session = self._setup_conn(conn)
        custom = {"x-custom": "yes"}
        mock_session.request = MagicMock(
            return_value=self._make_response_cm(200, {}, "ok")
        )

        await conn._make_request(
            AREndpoint.LOGIN, payload=None, headers=custom
        )

        assert mock_session.request.call_args.kwargs["headers"] == custom

    async def test_unicode_decode_error_retries_with_ignore(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """Falls back to text(errors='ignore') on UnicodeDecodeError."""

        conn = connection_factory()
        mock_session = self._setup_conn(conn)
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.headers = {}
        mock_response.text = AsyncMock(
            side_effect=[
                UnicodeDecodeError("utf-8", b"", 0, 1, "bad bytes"),
                "recovered",
            ]
        )
        mock_cm = AsyncMock()
        mock_cm.__aenter__.return_value = mock_response
        mock_cm.__aexit__.return_value = None
        mock_session.request = MagicMock(return_value=mock_cm)

        result = await conn._make_request(AREndpoint.LOGIN)

        assert result[2] == "recovered"
        mock_response.text.assert_called_with(errors="ignore")

    async def test_response_callback_called_on_response(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """Calls response callback with full details when it is set."""

        conn = connection_factory()
        mock_session = self._setup_conn(conn)
        response_callback = AsyncMock()
        conn._response_callback = response_callback
        mock_session.request = MagicMock(
            return_value=self._make_response_cm(200, {"h": "v"}, "body")
        )

        await conn._make_request(AREndpoint.LOGIN, payload="p")

        response_callback.assert_awaited_once_with(
            AREndpoint.LOGIN, "p", 200, {"h": "v"}, "body"
        )

    async def test_no_response_callback_when_not_set(
        self,
        connection_factory: ConnectionFactory,
    ) -> None:
        """Skips response callback when it is None."""

        conn = connection_factory()
        mock_session = self._setup_conn(conn)
        conn._response_callback = None
        mock_session.request = MagicMock(
            return_value=self._make_response_cm(200, {}, "ok")
        )

        result = await conn._make_request(AREndpoint.LOGIN)

        assert result == (200, {}, "ok")
