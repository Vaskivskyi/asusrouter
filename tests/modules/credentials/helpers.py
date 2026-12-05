"""Shared helpers for the credentials tests."""

from __future__ import annotations

from base64 import b64encode
from hashlib import md5
from urllib.parse import parse_qs

# Fake credentials only - never a real login
CUR_USER = "curuser"
CUR_PASS = "curpass"


def md5_hex(value: str) -> str:
    """Independent reference digest for the current-credential fields."""

    return md5(value.encode("utf-8"), usedforsecurity=False).hexdigest()


def b64(value: str) -> str:
    """Independent reference base64 for the new-credential fields."""

    return b64encode(value.encode("utf-8")).decode("ascii")


def form_fields(body: str) -> dict[str, str]:
    """Parse a form body into a single-value field mapping."""

    return {k: v[0] for k, v in parse_qs(body, keep_blank_values=True).items()}
