"""AI board data models for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass

from asusrouter.modules.ai.enums import ARAIBoardAppType, ARAISuggestion
from asusrouter.tools.identifiers import IpAddress, MacAddress


@dataclass(frozen=True, kw_only=True)
class ARAIBoardApp:
    """A container on the AI board."""

    name: str
    type: ARAIBoardAppType = ARAIBoardAppType.UNKNOWN
    image: str | None = None
    tag: str | None = None
    running: bool = False


@dataclass(frozen=True, kw_only=True)
class ARAIBoardState:
    """State of the AI board as of the last refresh."""

    # None while a refresh is not answered, also when the board is off
    online: bool | None = None
    ip: IpAddress | None = None
    mac: MacAddress | None = None
    hardware: str | None = None
    firmware: str | None = None
    # Only a newer version than the installed one
    firmware_available: str | None = None
    # An app or a firmware, a refresh would clear the progress on the device
    installing: bool = False
    # Only of a firmware, in percent, once the board writes it
    install_progress: int | None = None
    # Only of a firmware, until the next installation
    install_failed: bool = False
    # Without the file cache, which the board can free at any time, so the
    # usage looks much higher than it is
    memory_free: int | None = None
    memory_total: int | None = None
    apps: tuple[ARAIBoardApp, ...] = ()


@dataclass(frozen=True, kw_only=True)
class ARAIAnswer:
    """Answer of the assistant."""

    # None when the answer is only a suggestion, or is not known
    text: str | None = None
    # How well the answer matches the question, in percent
    match: float | None = None
    suggestions: tuple[ARAISuggestion, ...] = ()


__all__ = ["ARAIAnswer", "ARAIBoardApp", "ARAIBoardState"]
