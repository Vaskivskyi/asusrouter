"""Credentials action for AsusRouter."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import logging
from typing import TYPE_CHECKING, Any

from asusrouter.error import (
    AsusRouterAccessError,
    AsusRouterConnectionError,
    AsusRouterTimeoutError,
)
from asusrouter.modules.action import ARAction
from asusrouter.modules.credentials.enums import (
    ARCredentialsCapability,
    ARCredentialsStatus,
)
from asusrouter.modules.credentials.legacy import build_legacy_request
from asusrouter.modules.credentials.models import (
    build_chpass_request,
    read_chpass_result,
)
from asusrouter.modules.credentials.validation import (
    DEFAULT_MAX_LENGTH,
    CredentialsPolicy,
    validate_credentials,
)
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.service.action import ARServiceResult
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.support.helpers import support_capability
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_int
from asusrouter.tools.security.text import SensitiveText
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity

_LOGGER = logging.getLogger(__name__)


# repr=False keeps ARAction's field-free repr, so credential values never
# reach logs; eq=False keeps type-only equality (no secrets in the hash key)
@dataclass(eq=False, repr=False, kw_only=True)
class ARCredentialsAction(ARAction):
    """Change the router login username and/or password."""

    new_username: str | None = None
    new_password: str | None = None

    def _key(self) -> tuple[Any, ...]:
        """Key by the new login, redacted in the repr."""

        return tuple(
            None if value is None else SensitiveText(value)
            for value in (self.new_username, self.new_password)
        )


def _capability(
    identity: ARDeviceIdentity | None,
    capability: ARCredentialsCapability,
) -> Any:
    """Read one advertised login capability off the identity."""

    if identity is None:
        return None
    return support_capability(
        identity.support,
        ARSupportType.CREDENTIALS_CAPABILITIES,
        capability,
    )


def _policy_from_identity(
    identity: ARDeviceIdentity | None,
) -> CredentialsPolicy:
    """Derive the credential rules from the advertised capabilities."""

    username_max = raw_to_int(
        _capability(identity, ARCredentialsCapability.USERNAME_MAX_LENGTH)
    )
    password_max = raw_to_int(
        _capability(identity, ARCredentialsCapability.PASSWORD_MAX_LENGTH)
    )

    return CredentialsPolicy(
        username_max=username_max or DEFAULT_MAX_LENGTH,
        password_max=password_max or DEFAULT_MAX_LENGTH,
        strict=_capability(identity, ARCredentialsCapability.SECURE_DEFAULT)
        is True,
    )


def _change_accepted(use_chpass: bool, raw: Any) -> bool:
    """Whether the device accepted the change, per backend."""

    if not use_chpass:
        # Should return its page on success; empty/None means failure
        if not raw:
            _LOGGER.warning("Login change failed: no response from the device")
            return False
        return True

    status = read_chpass_result(raw)
    if status is ARCredentialsStatus.SUCCESS:
        return True
    if status is ARCredentialsStatus.WRONG_PASSWORD:
        _LOGGER.warning("Login change rejected: wrong current password")
    elif status is ARCredentialsStatus.LOCKED_OUT:
        _LOGGER.warning("Login change blocked: too many failed attempts")
    else:
        _LOGGER.debug("Login change failed: %s", status)
    return False


async def run_action(
    callback: ARCallbackType,
    action: ARCredentialsAction,
    *,
    credentials_get_callback: Callable[[], tuple[str, str]] | None = None,
    credentials_set_callback: ARCallbackType | None = None,
    fetch_raw_callback: ARCallbackType | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Change the router login username/password."""

    identity: ARDeviceIdentity | None = kwargs.get("identity")

    if credentials_get_callback is None:
        _LOGGER.debug("No credentials getter available; cannot change login")
        return ARServiceResult(success=False)

    if action.new_username is None and action.new_password is None:
        _LOGGER.debug("No new credential value provided; nothing to change")
        return ARServiceResult(success=False)

    cur_username, cur_password = credentials_get_callback()
    # The credentials the session will use once the change lands
    new_username = action.new_username or cur_username
    new_password = action.new_password or cur_password

    # Reject changes the device is known to refuse, before sending them
    error = validate_credentials(
        cur_username=cur_username,
        cur_password=cur_password,
        new_username=action.new_username,
        new_password=action.new_password,
        policy=_policy_from_identity(identity),
    )
    if error is not None:
        _LOGGER.warning("Login change rejected: %s", error)
        return ARServiceResult(success=False)

    use_chpass = _capability(identity, ARCredentialsCapability.CHPASS) is True
    # New FW
    if use_chpass:
        endpoint = AREndpoint.CHPASS
        request = build_chpass_request(
            cur_username,
            cur_password,
            new_username=action.new_username,
            new_password=action.new_password,
        )
    # Legacy
    else:
        endpoint = AREndpoint.START_APPLY
        request = build_legacy_request(new_username, new_password)

    poster = fetch_raw_callback or callback
    try:
        raw = await poster(endpoint=endpoint, request=request)
    except (
        AsusRouterAccessError,
        AsusRouterConnectionError,
        AsusRouterTimeoutError,
    ) as ex:
        _LOGGER.warning("Login change could not be confirmed: %r", ex)
        return ARServiceResult(success=False)

    if not _change_accepted(use_chpass, raw):
        return ARServiceResult(success=False)

    # Apply new credentials to our connection
    if credentials_set_callback is not None:
        await credentials_set_callback(new_username, new_password)
    else:
        _LOGGER.warning(
            "Login changed on the device but the session was not resynced; "
            "reconnect with the new credentials"
        )

    return ARServiceResult(success=True)


ARCallReg.register_action(ARCredentialsAction, run_action=run_action)


__all__ = [
    "ARCredentialsAction",
    "run_action",
]
