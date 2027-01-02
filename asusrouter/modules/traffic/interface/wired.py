"""Wired total for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Self

_Counter = dict[str, int]
_Counters = dict[str, _Counter]

_WIRED = "WIRED"

_KEY_COUNTER = "counter"
_KEY_LAST = "last"
_KEY_LOST = "lost"
_KEY_PORTS = "ports"


@dataclass(slots=True)
class _Lost:
    """Bytes missing from the raw total since one fall."""

    counter: _Counter
    # Ports without a link which can bring the bytes back
    ports: set[str] = field(default_factory=set)
    # A port connected in the previous sample, its bytes can come late
    connected: bool = False


def _is_restart(last: _Counters, now: _Counters) -> bool:
    """Check if every other used counter fell, so the device restarted."""

    used = {
        iface
        for iface in last.keys() & now.keys()
        if any(last[iface].values())
    }
    # The wired counter falls on its own, it decides only when alone
    return bool(used) and all(
        sum(now[iface].values()) < sum(last[iface].values())
        for iface in used - {_WIRED} or used
    )


class ARTrafficWiredTotal:
    """Wired total which keeps the bytes of the disconnected ports.

    The firmware sums the LAN ports with a link only, so the bytes of a port
    leave the sum when it disconnects and return when it connects again.
    """

    def __init__(self) -> None:
        """Initialize the wired total."""

        # Last raw sample of every interface
        self._last: _Counters = {}
        self._lost: list[_Lost] = []
        self._returned = False

    def __deepcopy__(self, memo: dict[int, Any]) -> Self:
        """Stay shared, so the owner can save what the source updates."""

        return self

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Restore a saved wired total."""

        total = cls()
        total._last = {
            iface: dict(counter) for iface, counter in data[_KEY_LAST].items()
        }
        total._lost = [
            _Lost(dict(item[_KEY_COUNTER]), set(item[_KEY_PORTS]))
            for item in data[_KEY_LOST]
        ]
        return total

    def to_dict(self) -> dict[str, Any]:
        """Get the JSON-ready content to save."""

        return {
            _KEY_LAST: {
                iface: dict(counter) for iface, counter in self._last.items()
            },
            _KEY_LOST: [
                {
                    _KEY_COUNTER: dict(lost.counter),
                    _KEY_PORTS: sorted(lost.ports),
                }
                for lost in self._lost
            ],
        }

    @property
    def returned(self) -> bool:
        """Whether the last sample brought lost bytes back."""

        return self._returned

    def needs_links(self, counters: _Counters) -> bool:
        """Check if the port links are needed to read the raw sample."""

        change = self._change(counters)
        return bool(change) and (
            bool(self._lost) or any(value < 0 for value in change.values())
        )

    def update(
        self, counters: _Counters, links: dict[str, bool] | None = None
    ) -> _Counters:
        """Take a raw sample and return it with the lost bytes added."""

        self._returned = False
        wired = counters.get(_WIRED)
        if wired is None:
            return counters

        change = self._change(counters)
        if _is_restart(self._last, counters):
            self._lost.clear()
        elif change:
            change = self._drop_connected(change, links or {})
            if any(value < 0 for value in change.values()):
                self._add_lost(change, links or {})
            else:
                self._drop_covered(change)
        self._last = counters

        return {
            **counters,
            _WIRED: {
                kind: value
                + sum(lost.counter.get(kind, 0) for lost in self._lost)
                for kind, value in wired.items()
            },
        }

    def _change(self, counters: _Counters) -> _Counter:
        """Get the change of the raw wired counter since the last sample."""

        wired = counters.get(_WIRED, {})
        last = self._last.get(_WIRED, {})
        return {
            kind: wired[kind] - last[kind] for kind in wired if kind in last
        }

    def _add_lost(self, change: _Counter, links: dict[str, bool]) -> None:
        """Keep the bytes of a fall with the ports it can come from."""

        known = {port for lost in self._lost for port in lost.ports}
        self._lost.append(
            _Lost(
                {kind: max(-value, 0) for kind, value in change.items()},
                {port for port, link in links.items() if not link} - known,
            )
        )

    def _drop_connected(
        self, change: _Counter, links: dict[str, bool]
    ) -> _Counter:
        """Drop the lost bytes which a connected port brought back."""

        connected = {port for port, link in links.items() if link}
        for lost in self._lost:
            returned = bool(lost.ports & connected)
            lost.ports -= connected
            if returned or lost.connected:
                back = {
                    kind: min(value, max(change.get(kind, 0), 0))
                    for kind, value in lost.counter.items()
                }
                self._returned |= any(back.values())
                lost.counter = {
                    kind: value - back[kind]
                    for kind, value in lost.counter.items()
                }
                change = {
                    kind: value - back.get(kind, 0)
                    for kind, value in change.items()
                }
            lost.connected = returned
        self._lost = [
            lost for lost in self._lost if any(lost.counter.values())
        ]
        return change

    def _drop_covered(self, change: _Counter) -> None:
        """Drop the lost bytes which a rise of the raw total covers."""

        # The largest first, a small one fits into any rise
        for lost in sorted(
            self._lost,
            key=lambda item: sum(item.counter.values()),
            reverse=True,
        ):
            if all(
                change.get(kind, 0) >= value
                for kind, value in lost.counter.items()
            ):
                self._lost.remove(lost)
                self._returned = True
                change = {
                    kind: value - lost.counter.get(kind, 0)
                    for kind, value in change.items()
                }
