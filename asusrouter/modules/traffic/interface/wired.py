"""Wired total for AsusRouter."""

from __future__ import annotations

from typing import Any, Self

_Counter = dict[str, int]
_Counters = dict[str, _Counter]

_WIRED = "WIRED"
_KINDS = ("rx", "tx")

_KEY_LAST = "last"
_KEY_LOST = "lost"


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
        # Bytes missing from the raw total, one item per fall
        self._lost: list[_Counter] = []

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
        total._lost = [dict(counter) for counter in data[_KEY_LOST]]
        return total

    def to_dict(self) -> dict[str, Any]:
        """Get the JSON-ready content to save."""

        return {
            _KEY_LAST: {
                iface: dict(counter) for iface, counter in self._last.items()
            },
            _KEY_LOST: [dict(counter) for counter in self._lost],
        }

    def update(self, counters: _Counters) -> _Counters:
        """Take a raw sample and return it with the lost bytes added."""

        wired = counters.get(_WIRED)
        if wired is None:
            return counters

        last = self._last.get(_WIRED)
        if last is not None:
            change = {
                kind: wired[kind] - last[kind]
                for kind in _KINDS
                if kind in wired and kind in last
            }
            if _is_restart(self._last, counters):
                self._lost.clear()
            elif any(value < 0 for value in change.values()):
                self._lost.append(
                    {kind: max(-value, 0) for kind, value in change.items()}
                )
            else:
                self._drop_returned(change)
        self._last = counters

        return {
            **counters,
            _WIRED: {
                kind: value + sum(lost.get(kind, 0) for lost in self._lost)
                for kind, value in wired.items()
            },
        }

    def _drop_returned(self, change: _Counter) -> None:
        """Forget the lost bytes which a rise of the raw total covers."""

        # The largest first, a small one fits into any rise
        for lost in sorted(
            self._lost, key=lambda item: sum(item.values()), reverse=True
        ):
            if all(change.get(kind, 0) >= lost[kind] for kind in lost):
                self._lost.remove(lost)
                change = {
                    kind: value - lost.get(kind, 0)
                    for kind, value in change.items()
                }
