"""Data units for AsusRouter."""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from typing import Any

from asusrouter.const import UNKNOWN_MEMBER_STR
from asusrouter.tools.converters.raw import raw_to_float
from asusrouter.tools.enum import FromStrMixin
from asusrouter.tools.units.base import UnitConverterBase


class UnitOfData(FromStrMixin, StrEnum):
    """Units of data."""

    UNKNOWN = UNKNOWN_MEMBER_STR

    # Base unit
    BIT = "b"
    BYTE = "B"
    # Base 10
    GIGABIT = "Gb"
    GIGABYTE = "GB"
    KILOBIT = "kb"
    KILOBYTE = "KB"
    MEGABIT = "Mb"
    MEGABYTE = "MB"
    TERABIT = "Tb"
    TERABYTE = "TB"
    # Base 2 (native Asus Type)
    GIBIBIT = "Gib"
    GIBIBYTE = "GiB"
    KIBIBIT = "Kib"
    KIBIBYTE = "KiB"
    MEBIBIT = "Mib"
    MEBIBYTE = "MiB"
    TEBIBIT = "Tib"
    TEBIBYTE = "TiB"


class DataUnitConverter(UnitConverterBase):
    """Data Unit Converter."""

    UNIT_CLASS = "data"

    _UNIT_RATIO = {
        UnitOfData.BIT: 1,
        UnitOfData.BYTE: 8,
        UnitOfData.KILOBIT: 1e3,
        UnitOfData.MEGABIT: 1e6,
        UnitOfData.GIGABIT: 1e9,
        UnitOfData.TERABIT: 1e12,
        UnitOfData.KIBIBIT: 2**10,
        UnitOfData.MEBIBIT: 2**20,
        UnitOfData.GIBIBIT: 2**30,
        UnitOfData.TEBIBIT: 2**40,
        UnitOfData.KILOBYTE: 8e3,
        UnitOfData.MEGABYTE: 8e6,
        UnitOfData.GIGABYTE: 8e9,
        UnitOfData.TERABYTE: 8e12,
        UnitOfData.KIBIBYTE: 2**13,
        UnitOfData.MEBIBYTE: 2**23,
        UnitOfData.GIBIBYTE: 2**33,
        UnitOfData.TEBIBYTE: 2**43,
    }


def read_data(units: UnitOfData) -> Callable[[Any], int | None]:
    """Create a reader from the units to whole bytes, None if unparsable."""

    to_bytes = DataUnitConverter.converter_factory(units, UnitOfData.BYTE)

    def reader(value: Any) -> int | None:
        """Read the value as whole bytes."""

        fval = raw_to_float(value)
        return round(to_bytes(fval)) if fval is not None else None

    return reader
