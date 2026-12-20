"""MAC address tools."""

from __future__ import annotations

import re
from typing import Any, Final

from asusrouter.tools.security import ARSecurityLevel, ARSensitive, hmac_digest

MAC_CLEAN_RE: Final[re.Pattern[str]] = re.compile(r"[^0-9a-fA-F]")
MAC_LENGTH_BYTES: Final[int] = 6
MAC_LENGTH_STR: Final[int] = 12

ERROR_MAC_BYTE: Final[str] = "MAC address must be exactly 6 bytes"
ERROR_MAC_INT: Final[str] = "MAC address must be a 48-bit integer"
ERROR_MAC_STR: Final[str] = "Invalid MAC address string"
ERROR_MAC_UNSUPPORTED_TYPE: Final[str] = "Unsupported MAC address type"


def _locally_administered(raw: bytes) -> bytes:
    """Set the locally-administered bit and clear the multicast bit."""

    return bytes([(raw[0] & ~0x01) | 0x02]) + raw[1:]


class MacAddress(ARSensitive):
    """MAC address representation."""

    __slots__ = ("_bytes",)

    reveal_level = ARSecurityLevel.REASONABLE
    maskable = True

    def __init__(self, mac: Any) -> None:
        """Initialize MacAddress.

        If bytes/bytearray of length 6 are passed, they are used directly;
        otherwise the universal conversion is performed.
        """

        # Fast-path for raw bytes
        if isinstance(mac, bytes | bytearray):
            if len(mac) != MAC_LENGTH_BYTES:
                raise ValueError(ERROR_MAC_BYTE)
            self._bytes = bytes(mac)
            return

        # Use universal conversion
        self._bytes = type(self)._to_bytes(mac)

    @classmethod
    def _to_bytes(cls, value: Any) -> bytes:
        """Convert supported values to 6-byte canonical MAC representation.

        Supported inputs:
        - MacAddress -> returns underlying bytes
        - bytes/bytearray (length 6)
        - int in [0, 2**48)
        - str, always hex, with separators or plain
        """

        # Already a MacAddress instance
        if isinstance(value, cls):
            return value._bytes

        # Bytes-like
        if isinstance(value, bytes | bytearray):
            if len(value) != MAC_LENGTH_BYTES:
                raise ValueError(ERROR_MAC_BYTE)
            return bytes(value)

        # A MAC string is hex, never a decimal number
        if isinstance(value, str):
            return cls._from_str(value)

        if isinstance(value, int) and not isinstance(value, bool):
            if value < 0 or value >= (1 << 48):
                raise ValueError(ERROR_MAC_INT)
            return value.to_bytes(MAC_LENGTH_BYTES, "big")

        raise ValueError(f"{ERROR_MAC_UNSUPPORTED_TYPE}: {type(value)!r}")

    @classmethod
    def _from_str(cls, value: str) -> bytes:
        """Convert a hex MAC string to its canonical bytes."""

        cleaned = MAC_CLEAN_RE.sub("", value)
        if len(cleaned) != MAC_LENGTH_STR:
            raise ValueError(ERROR_MAC_STR)

        return bytes.fromhex(cleaned)

    @classmethod
    def from_value(cls, value: Any) -> MacAddress:
        """Create a MacAddress from various representations.

        Returns either the same instance (if passed a MacAddress) or a new
        MacAddress constructed from the canonical 6-byte representation.
        """

        if isinstance(value, cls):
            return value

        # Reuse _to_bytes, then construct via bytes fast-path
        parsed = cls._to_bytes(value)
        return cls(parsed)

    @classmethod
    def from_value_safe(cls, value: Any) -> MacAddress | None:
        """Create a MacAddress from various representations.

        Returns a new MacAddress if the input is valid, or `None` if the
        provided value cannot be parsed as a MAC address.
        """

        try:
            return cls.from_value(value)
        except ValueError:
            return None

    def as_asus(self) -> str:
        """Return the MAC address in ASUS format.

        The default Asus format is XX:XX:XX:XX:XX:XX.
        """

        return self._bytes.hex(":").upper()

    def to_bytes(self) -> bytes:
        """Return the MAC address as bytes."""

        return self._bytes

    def to_int(self) -> int:
        """Return the MAC address as a 48-bit integer."""

        return int.from_bytes(self._bytes, "big")

    def mask(self) -> MacAddress:
        """Return a deterministic locally-administered pseudo-MAC."""

        return MacAddress(
            _locally_administered(hmac_digest(self._bytes)[:MAC_LENGTH_BYTES])
        )

    def __str__(self) -> str:
        """Return the string representation of the MAC address."""

        return self._bytes.hex(":")

    def __repr__(self) -> str:
        """Return the string representation of the MAC address."""

        return self._bytes.hex(":")

    def __eq__(self, other: object) -> bool:
        """Return whether two MAC addresses are equal."""

        if isinstance(other, MacAddress):
            return self._bytes == other._bytes
        try:
            other_obj = type(self).from_value(other)
        except ValueError:
            return NotImplemented
        return self._bytes == other_obj._bytes

    def __hash__(self) -> int:
        """Return the hash of the MAC address."""

        return hash(self._bytes)
