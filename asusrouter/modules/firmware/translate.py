"""Translations for the firmware module."""

from __future__ import annotations

import logging
import re

from asusrouter.modules.firmware.enums import ARFirmwareType, ARFirmwareUI
from asusrouter.tools.converters.raw import raw_to_int, raw_to_str

_LOGGER = logging.getLogger(__name__)

_MAJOR_BETA_PREFIX = 9
_WARNED_FW_STRINGS: set[str] = set()

FW_MAJOR_PATTERN = re.compile(r"^([39]).?([0-9]).?([0-9]).?([0-9])$")
# Merlin builds for the ROG and TUF UI end the extendno with `_rog` / `_tuf`
_UI = r"(?:_(?P<ui>rog|tuf))?"
_REVISION = r"(?P<revision>[a-zA-Z0-9_-]+?)"
FW_BUILD_PATTERN = re.compile(
    rf"^(?P<build>[0-9]+)(?:[_.-]{_REVISION})?{_UI}$"
)
FW_EXTENDNO_PATTERN = re.compile(rf"^{_REVISION}?{_UI}$")
FW_PATTERN = re.compile(
    r"^(?P<major>[39].?0.?0.?[46])?[_.]?"
    r"(?P<minor>[0-9]{3})[_.]?"
    rf"(?P<build>[0-9]+)(?:[_.-]{_REVISION})?{_UI}$"
)


def _translate_revision(raw: str | None) -> int | str | None:
    """Translate revision string to int, str, or None."""

    if not raw:
        return None
    return int(raw) if raw.isdigit() else raw


def _translate_ui(match: re.Match[str]) -> ARFirmwareUI | None:
    """Read the custom UI of a matched version, None for the standard one."""

    ui = match.group("ui")
    return ARFirmwareUI.from_value(ui) if ui else None


def translate_major(raw: str | None) -> tuple[int, int, int, int] | None:
    """Translate major version string to an int tuple if possible."""

    raw = raw_to_str(raw)
    if not raw:
        return None
    match = FW_MAJOR_PATTERN.match(raw)
    if not match:
        return None
    a, b, c, d = match.groups()
    return int(a), int(b), int(c), int(d)


def translate_minor(raw: str | None) -> tuple[int | None, int | None]:
    """Translate the minor version into `(minor, build)`.

    New firmware reports just the branch (`388`); older firmware packs the
    build into a dotted `buildno` (`380.70` -> minor 380, build 70).
    """

    if raw is None or raw == "":
        return None, None
    branch, _, build = str(raw).partition(".")
    return raw_to_int(branch), raw_to_int(build) if build else None


def translate_build(
    raw: str | None,
) -> tuple[int | None, int | str | None, ARFirmwareUI | None]:
    """Translate a stock extendno `40456_g8178ee0` to its parts.

    Returns `(build, revision, ui)`.
    """

    raw = raw_to_str(raw)
    if not raw:
        return None, None, None

    match = FW_BUILD_PATTERN.match(raw)
    if not match:
        return None, None, None

    build = int(match.group("build"))
    revision = _translate_revision(match.group("revision"))

    return build, revision, _translate_ui(match)


def translate_extendno(
    raw: str | None,
) -> tuple[int | str | None, ARFirmwareUI | None]:
    """Translate a Merlin extendno `2_rog` to `(revision, ui)`.

    Merlin keeps the build in a dotted buildno (`388.8`), so its whole
    extendno is the revision: `2`, `beta1`, `2-gnuton1`.
    """

    raw = raw_to_str(raw)
    if not raw:
        return None, None

    match = FW_EXTENDNO_PATTERN.match(raw)
    if not match:
        return None, None

    return _translate_revision(match.group("revision")), _translate_ui(match)


def translate_type(
    major: tuple[int, int, int, int] | None,
    minor: int | None,
    build: int | None,
    revision: int | str | None,
    ui: ARFirmwareUI | None,
) -> ARFirmwareType:
    """Determine firmware type from firmware components.

    Stock revisions are a git hash (`g8178ee0`) or absent; Merlin uses a
    number (`2`), `alpha` / `beta` or a ROG / TUF UI build (`ui`).
    """

    if major is None or minor is None or build is None:
        return ARFirmwareType.UNKNOWN
    if major[0] == _MAJOR_BETA_PREFIX:
        return ARFirmwareType.STOCK
    if isinstance(revision, str):
        if "gnuton" in revision:
            return ARFirmwareType.GNUTON
        if "alpha" in revision or "beta" in revision:
            return ARFirmwareType.MERLIN
    if ui is not None or isinstance(revision, int):
        return ARFirmwareType.MERLIN
    return ARFirmwareType.STOCK


def translate_string(
    raw: str | None,
) -> tuple[
    tuple[int, int, int, int] | None,
    int | None,
    int | None,
    int | str | None,
    ARFirmwareUI | None,
]:
    """Translate firmware version string to components.

    Returns `(major, minor, build, revision, ui)`.
    """

    raw = raw_to_str(raw)
    if not raw or raw in ("__", "___"):
        return None, None, None, None, None

    match = FW_PATTERN.match(raw)
    if not match:
        if raw not in _WARNED_FW_STRINGS:
            _WARNED_FW_STRINGS.add(raw)
            _LOGGER.warning(
                "Firmware string cannot be parsed. "
                "Please report this. Original string: `%s`",
                raw,
            )
        return None, None, None, None, None

    major_raw = match.group("major")
    major: tuple[int, int, int, int] | None = None
    if major_raw:
        a, b, c, d = (int(ch) for ch in major_raw if ch.isdigit())
        major = (a, b, c, d)
    elif raw not in _WARNED_FW_STRINGS:
        _WARNED_FW_STRINGS.add(raw)
        _LOGGER.warning(
            "Partial firmware string, major version missing. "
            "Please report this. Original string: `%s`",
            raw,
        )

    minor = int(match.group("minor"))
    build = int(match.group("build"))
    revision = _translate_revision(match.group("revision"))

    return major, minor, build, revision, _translate_ui(match)
