"""Supported login credentials."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.credentials.enums import ARCredentialsCapability
from asusrouter.modules.support.flag import ARSupportValue
from asusrouter.modules.support.helpers import read_flags, read_ints

_CAPABILITY_FLAGS = {
    ARSupportValue.CHPASS.value: ARCredentialsCapability.CHPASS,
    ARSupportValue.SECURE_DEFAULT.value: (
        ARCredentialsCapability.SECURE_DEFAULT
    ),
}

_CAPABILITY_LENGTHS = {
    ARSupportValue.HTTP_PASSWORD_MAX_LENGTH.value: (
        ARCredentialsCapability.PASSWORD_MAX_LENGTH
    ),
    ARSupportValue.HTTP_USERNAME_MAX_LENGTH.value: (
        ARCredentialsCapability.USERNAME_MAX_LENGTH
    ),
}


def translate_credentials_capabilities(
    data: dict[str, Any],
) -> dict[ARCredentialsCapability, bool | int]:
    """Map advertised login capabilities; the MAX_LENGTHs carry ints."""

    # Unreported lengths read as 0 and stay out so the caller uses its default
    capabilities: dict[ARCredentialsCapability, bool | int] = read_flags(
        _CAPABILITY_FLAGS, data
    ) | read_ints(_CAPABILITY_LENGTHS, data)
    return capabilities
