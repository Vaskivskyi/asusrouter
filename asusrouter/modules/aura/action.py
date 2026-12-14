"""Aura action for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import TYPE_CHECKING, Any

from asusrouter.modules.action import ARAction
from asusrouter.modules.aura import ledg, legacy
from asusrouter.modules.aura.enums import (
    AURA_READ_ONLY_SCHEMES,
    ARAuraBackend,
    ARAuraField,
    ARAuraScheme,
)
from asusrouter.modules.aura.schemes import aura_schemes
from asusrouter.modules.aura.source import ARAuraSourceUniversal
from asusrouter.modules.aura.support import aura_backend
from asusrouter.modules.nvram import (
    ARNvramType,
    async_expire_state,
    async_get_value,
)
from asusrouter.modules.service.action import (
    ARServiceResult,
    async_run_service,
)
from asusrouter.modules.source import async_fetch_source
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.color import Color
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity

_LOGGER = logging.getLogger(__name__)


@dataclass(eq=False, repr=False, kw_only=True)
class ARAuraAction(ARAction):
    """Change the Aura light effect, colors or night mode."""

    scheme: ARAuraScheme | None = None
    color: Color | list[Color] | None = None
    brightness: int | None = None
    zone: int | None = None
    night_mode: bool | None = None

    def _key(self) -> tuple[Any, ...]:
        """Key by every requested change."""

        color = (
            tuple(self.color) if isinstance(self.color, list) else self.color
        )
        return (
            self.scheme,
            color,
            self.brightness,
            self.zone,
            self.night_mode,
        )


def _resolve_scheme(
    action: ARAuraAction, current: dict[ARAuraField, Any]
) -> ARAuraScheme:
    """Resolve the scheme to apply from the action and current state."""

    if action.scheme is None:
        raw = current.get(ARAuraField.SCHEME, ARAuraScheme.STATIC)
    elif action.scheme is ARAuraScheme.ON:
        raw = current.get(ARAuraField.SCHEME_PREV, ARAuraScheme.STATIC)
    else:
        raw = action.scheme
    scheme = ARAuraScheme.from_value(raw)

    if action.scheme is ARAuraScheme.OFF:
        return ARAuraScheme.OFF
    # An action not setting a scheme never turns the light on
    if action.scheme is None and scheme is ARAuraScheme.OFF:
        return ARAuraScheme.OFF
    if scheme in (
        ARAuraScheme.UNKNOWN,
        ARAuraScheme.OFF,
        ARAuraScheme.ON,
        *AURA_READ_ONLY_SCHEMES,
    ):
        return ARAuraScheme.STATIC
    return scheme


async def run_action(
    callback: ARCallbackType,
    action: ARAuraAction,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    fetch_raw_callback: ARCallbackType | None = None,
    expire_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Apply the Aura action."""

    identity: ARDeviceIdentity | None = kwargs.get("identity")

    backend = aura_backend(identity)
    if backend is None:
        _LOGGER.debug("Aura unsupported on this device; ignoring action")
        return ARServiceResult(success=False)

    current: dict[ARAuraField, Any] = (
        await async_fetch_source(fetch_data_callback, ARAuraSourceUniversal)
        or {}
    )

    # Without a known scheme, a write could turn an off light on
    if action.scheme is None and ARAuraField.SCHEME not in current:
        _LOGGER.debug("Aura scheme unknown; ignoring action")
        return ARServiceResult(success=False)

    # Read-only schemes are never written: setting one is refused, and an
    # edit while one is shown would rewrite it
    if action.scheme in AURA_READ_ONLY_SCHEMES or (
        action.scheme is None
        and current[ARAuraField.SCHEME] in AURA_READ_ONLY_SCHEMES
    ):
        _LOGGER.debug("Aura scheme is read-only; ignoring action")
        return ARServiceResult(success=False)

    # Only the schemes of the device can be set
    if action.scheme not in (
        None,
        ARAuraScheme.ON,
        ARAuraScheme.OFF,
        *aura_schemes(identity),
    ):
        _LOGGER.debug("Aura scheme %s not available; ignoring", action.scheme)
        return ARServiceResult(success=False)

    if action.zone is not None and (
        isinstance(action.color, list)
        or not 0 <= action.zone < (current.get(ARAuraField.ZONES) or 0)
    ):
        _LOGGER.debug("Aura zone %s not applicable; ignoring", action.zone)
        return ARServiceResult(success=False)

    if action.night_mode is not None and ARAuraField.NIGHT_MODE not in current:
        _LOGGER.debug("Night mode unsupported; ignoring night_mode change")

    scheme = _resolve_scheme(action, current)

    if backend is ARAuraBackend.LEGACY:
        # The stored value keeps what the action does not change
        raw = await async_get_value(
            fetch_data_callback, ARNvramType.AURA_LEGACY_VALUE
        )
        result = await async_run_service(
            callback,
            legacy.SERVICE,
            arguments=legacy.build_payload(action, raw, scheme),
            fetch_raw_callback=fetch_raw_callback,
        )
        items = legacy.REQUEST
    else:
        applied = await ledg.async_apply(
            callback,
            ledg.build_payload(action, current, scheme),
            fetch_raw_callback,
        )
        result = ARServiceResult(success=applied)
        items = ledg.REQUEST

    if result.success:
        # Drop the now-stale cached state and its per-item nvram values
        await async_expire_state(
            expire_callback,
            ARAuraSourceUniversal,
            items=items,
        )

    return result


ARCallReg.register_action(ARAuraAction, run_action=run_action)


__all__ = [
    "ARAuraAction",
    "run_action",
]
