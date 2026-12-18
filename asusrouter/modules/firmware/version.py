"""Firmware version representation."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.firmware.enums import ARFirmwareType, ARFirmwareUI
from asusrouter.modules.firmware.translate import (
    translate_build,
    translate_extendno,
    translate_major,
    translate_minor,
    translate_string,
    translate_type,
)


def _compare_revision(a: int | str | None, b: int | str | None) -> bool:
    """Return True if revision a is less than b."""

    if a is None:
        return True
    if b is None:
        return False
    if isinstance(a, int) and isinstance(b, int):
        return a < b
    return str(a) < str(b)


class ARFirmware:
    """Firmware class.

    This class represents the firmware information of the device.
    """

    def __init__(
        self,
        major: tuple[int, int, int, int] | None = None,
        minor: int | None = None,
        build: int | None = None,
        revision: int | str | None = None,
        ui: ARFirmwareUI | None = None,
    ) -> None:
        """Initialize the firmware."""

        self._major: tuple[int, int, int, int] | None = major
        self._minor: int | None = minor
        self._build: int | None = build
        self._revision: int | str | None = revision
        self._ui: ARFirmwareUI | None = ui
        self._firmware_type: ARFirmwareType = translate_type(
            major, minor, build, revision, ui
        )

    @property
    def build(self) -> int | None:
        """Get the build number."""

        return self._build

    @property
    def firmware_type(self) -> ARFirmwareType:
        """Get the firmware type."""

        return self._firmware_type

    @property
    def major(self) -> tuple[int, int, int, int] | None:
        """Get the major version as an int tuple."""

        return self._major

    @property
    def minor(self) -> int | None:
        """Get the minor version."""

        return self._minor

    @property
    def revision(self) -> int | str | None:
        """Get the revision."""

        return self._revision

    @property
    def ui(self) -> ARFirmwareUI | None:
        """Get the custom UI build (ROG / TUF), None for the standard one."""

        return self._ui

    @classmethod
    def from_nvram(
        cls,
        fw_major: Any,
        fw_minor: Any,
        fw_build: Any,
    ) -> ARFirmware:
        """Build from nvram values (FW_MAJOR, FW_MINOR, FW_BUILD)."""

        major = translate_major(fw_major)
        minor, minor_build = translate_minor(fw_minor)
        extendno = str(fw_build) if fw_build is not None else None
        # Merlin and Gnuton keep the build in a dotted `buildno` (388.8),
        # their whole `extendno` is the revision (`2`, `beta1`, `2_rog`)
        if minor_build is not None:
            build: int | None = minor_build
            revision, ui = translate_extendno(extendno)
        else:
            build, revision, ui = translate_build(extendno)
        return cls(
            major=major,
            minor=minor,
            build=build,
            revision=revision,
            ui=ui,
        )

    @classmethod
    def from_string(cls, fw_string: str | None) -> ARFirmware:
        """Build from a full firmware version string."""

        major, minor, build, revision, ui = translate_string(fw_string)
        return cls(
            major=major, minor=minor, build=build, revision=revision, ui=ui
        )

    def __str__(self) -> str:
        """Return the known parts as a version string, empty if none."""

        parts: list[str] = []
        if self._major is not None:
            parts.append(".".join(str(part) for part in self._major))
        if self._minor is not None:
            parts.append(str(self._minor))
        if self._build is not None:
            parts.append(str(self._build))

        version = ".".join(parts)
        if self._revision is not None:
            revision = str(self._revision)
            version = f"{version}_{revision}" if version else revision
        if self._ui is not None:
            version = f"{version}_{self._ui}" if version else str(self._ui)

        return version

    def __repr__(self) -> str:
        """Return firmware as version string."""

        return self.__str__()

    def __hash__(self) -> int:
        """Return hash of the firmware."""

        return hash(
            (
                self._major,
                self._minor,
                self._build,
                self._revision,
                self._ui,
            )
        )

    def __eq__(self, other: object) -> bool:
        """Check equality."""

        if not isinstance(other, ARFirmware):
            return NotImplemented
        return (
            self._major == other._major
            and self._minor == other._minor
            and self._build == other._build
            and self._revision == other._revision
            and self._ui == other._ui
        )

    def __lt__(self, other: object) -> bool:
        """Compare firmware versions.

        Comparison is only valid within the same firmware type.
        Major is compared by platform identity (skip first segment â€”
        the beta/normal prefix '3' or '9').
        """

        if not isinstance(other, ARFirmware):
            return NotImplemented
        if self._firmware_type != other._firmware_type:
            return False
        mine, theirs = (self._major or ())[1:], (other._major or ())[1:]
        if mine != theirs:
            return mine < theirs
        if (self._minor, self._build) != (other._minor, other._build):
            return (self._minor or 0, self._build or 0) < (
                other._minor or 0,
                other._build or 0,
            )
        if self._revision != other._revision:
            return _compare_revision(self._revision, other._revision)
        return False

    def __gt__(self, other: object) -> bool:
        """Compare firmware versions."""

        if not isinstance(other, ARFirmware):
            return NotImplemented
        return other.__lt__(self)


def is_newer(current: ARFirmware | None, available: ARFirmware | None) -> bool:
    """Whether `available` is newer; never claimed with an unknown version."""

    if current is None or available is None:
        return False
    if current.major is None or available.major is None:
        return False
    return current < available


AR_FW_388: ARFirmware = ARFirmware(major=(3, 0, 0, 4), minor=388, build=0)
