"""Credentials module for AsusRouter."""

from __future__ import annotations

from asusrouter.modules.credentials.action import (
    ARCredentialsAction,
    run_action,
)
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

__all__ = [
    "DEFAULT_MAX_LENGTH",
    "ARCredentialsAction",
    "ARCredentialsCapability",
    "ARCredentialsStatus",
    "CredentialsPolicy",
    "build_chpass_request",
    "build_legacy_request",
    "read_chpass_result",
    "run_action",
    "validate_credentials",
]
