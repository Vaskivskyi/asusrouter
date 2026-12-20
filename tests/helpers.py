"""Helpers for unit test modules."""

from __future__ import annotations

from collections.abc import Callable
import json
from typing import Any, Protocol, cast
from unittest.mock import AsyncMock, Mock, patch

from asusrouter.connection import Connection
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.firmware import ARFirmware
from asusrouter.modules.source import ARDataSource, ARDataStateDynamic
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.wifi import ARWiFiBand
from asusrouter.tools.identifiers import MacAddress, Serial
from asusrouter.tools.units import DataUnitConverter, UnitOfData

AsyncPatch = Callable[..., AsyncMock]
SyncPatch = Callable[..., Mock]
ConnectionFactory = Callable[..., Connection]


class MakeStateFactory(Protocol):
    """Callable that creates a state object with mocked update behavior."""

    def __call__(
        self,
        source: ARDataSource,
        caller: Any = None,
        translator: Any = None,
        caller_multi: bool = False,
        translator_multi: bool = False,
    ) -> ARDataStateDynamic:
        """Create a state object with mocked update behavior."""
        ...


class BindStateFactory(Protocol):
    """Callable that creates a state and binds it to the router."""

    def __call__(
        self,
        source: ARDataSource,
        caller: Any = None,
        translator: Any = None,
        caller_multi: bool = False,
        translator_multi: bool = False,
    ) -> ARDataStateDynamic:
        """Create a state and bind it to the router."""
        ...


class UniversalMockPatcher:
    """Universal mock patcher for async methods."""

    def __init__(self) -> None:
        """Initialize the UniversalMockPatcher."""

        self.patches: list[Any] = []

    def patch(
        self,
        obj: Any,
        method_name: str,
        side_effect: Any = None,
        return_value: Any = None,
        mock_type: type = AsyncMock,
    ) -> AsyncMock | Mock:
        """Patch a method on the provided object."""

        patcher = patch.object(obj, method_name, new_callable=mock_type)
        mock_method = patcher.start()
        self.patches.append(patcher)
        if side_effect is not None:
            mock_method.side_effect = side_effect
        elif return_value is not None:
            mock_method.return_value = return_value
        return mock_method

    def stop(self) -> None:
        """Stop all patches."""

        for patcher in self.patches:
            patcher.stop()


def assert_state_updated(
    state: ARDataStateDynamic, expected_update: Any
) -> None:
    """Assert the state update method was called with the expected payload."""

    cast(Mock, state.update).assert_called_once_with(expected_update)


def assert_state_not_updated(state: ARDataStateDynamic) -> None:
    """Assert the state update method was not called."""

    cast(Mock, state.update).assert_not_called()


# Bytes in one KiB
KIB = DataUnitConverter.convert(1, UnitOfData.KIBIBYTE, UnitOfData.BYTE)


def first_item(data: dict[Any, Any], key: Any) -> Any:
    """Get the first item of a keyed collection in `data`."""

    return next(iter(data[key].values()))


def encode_nvram_list(text: str) -> str:
    """Char-encode `<`/`>` of a nvram list as the router does."""

    return text.replace("<", "&#60").replace(">", "&#62")


def service_poster(service: str) -> AsyncMock:
    """Build a push callback that reports the given service ran."""

    return AsyncMock(return_value={"run_service": service})


def pushed_payload(callback: AsyncMock) -> dict[str, Any]:
    """Decode the PUSH_DATA request body a callback received."""

    assert callback.await_args is not None
    kwargs = callback.await_args.kwargs
    assert kwargs["endpoint"] is AREndpoint.PUSH_DATA
    return cast(dict[str, Any], json.loads(kwargs["request"]))


def make_identity(
    *,
    mac: str | MacAddress | None = None,
    model: str | None = None,
    model_original: str | None = None,
    serial: str | None = None,
    firmware: ARFirmware | None = None,
    wifi: dict[ARWiFiBand, int] | None = None,
    support: dict[ARSupportType, Any] | None = None,
) -> ARDeviceIdentity:
    """Build a device identity with the given parts set."""

    identity = ARDeviceIdentity()
    identity._mac = MacAddress.from_value_safe(mac)
    identity._model = model
    identity._model_original = model_original
    identity._serial = Serial.from_value_safe(serial)
    if firmware is not None:
        identity._firmware = firmware
    identity._wifi = dict(wifi or {})
    identity._support = dict(support or {})
    return identity


TCONST_HOST = "localhost"
TCONST_USER = "user"
TCONST_PASS = "pass"
