"""Tests for the wired total."""

from __future__ import annotations

from copy import deepcopy
import json
from typing import ClassVar

import pytest

from asusrouter.modules.traffic.interface.wired import (
    ARTrafficWiredTotal,
    _is_restart,
)

_Counter = dict[str, int]


def _update(
    total: ARTrafficWiredTotal,
    wired: _Counter,
    bridge: int,
    links: dict[str, bool] | None = None,
) -> _Counter:
    """Take a sample, with a bridge counter next to the wired one."""

    counters = {"WIRED": wired, "BRIDGE": {"rx": bridge, "tx": bridge}}
    result = total.update(counters, links)
    assert result["BRIDGE"] == counters["BRIDGE"]
    return result["WIRED"]


@pytest.mark.parametrize(
    ("last", "now", "expected"),
    [
        ({"BRIDGE": {"rx": 9}}, {"BRIDGE": {"rx": 1}}, True),
        ({"BRIDGE": {"rx": 9}}, {"BRIDGE": {"rx": 9}}, False),
        (
            {"BRIDGE": {"rx": 9}, "INTERNET": {"rx": 9}},
            {"BRIDGE": {"rx": 10}, "INTERNET": {"rx": 1}},
            False,
        ),
        (
            {"BRIDGE": {"rx": 9}, "WIRELESS3": {"rx": 0}},
            {"BRIDGE": {"rx": 1}, "WIRELESS3": {"rx": 0}},
            True,
        ),
        ({"WIRED": {"rx": 9}}, {"WIRED": {"rx": 1}}, True),
        ({"WIRED": {"rx": 9}}, {"WIRED": {"rx": 10}}, False),
        ({"WIRED": {"rx": 0}}, {"WIRED": {"rx": 0}}, False),
    ],
    ids=[
        "fell",
        "same",
        "one_fell",
        "unused_ignored",
        "wired_only_fell",
        "wired_only_rose",
        "nothing_used",
    ],
)
def test_is_restart(
    last: dict[str, _Counter], now: dict[str, _Counter], expected: bool
) -> None:
    """A restart lowers every other used counter."""

    assert _is_restart(last, now) is expected


class TestNeedsLinks:
    """Tests for ARTrafficWiredTotal.needs_links."""

    def test_first_and_rising(self) -> None:
        """A total which never fell needs no links."""

        total = ARTrafficWiredTotal()

        assert not total.needs_links({"WIRED": {"rx": 10}})
        total.update({"WIRED": {"rx": 10}})
        assert not total.needs_links({"WIRED": {"rx": 11}})
        assert not total.needs_links({})

    def test_missing_bytes(self) -> None:
        """A fall needs the links until its bytes are back."""

        total = ARTrafficWiredTotal()
        _update(total, {"rx": 100}, 10)

        assert total.needs_links({"WIRED": {"rx": 40}})
        _update(total, {"rx": 40}, 11)
        assert total.needs_links({"WIRED": {"rx": 101}})
        _update(total, {"rx": 101}, 12)
        assert not total.needs_links({"WIRED": {"rx": 102}})


class TestReturned:
    """Tests for ARTrafficWiredTotal.returned."""

    @pytest.mark.parametrize("links", [None, {"L1": True}])
    def test_only_when_bytes_return(
        self, links: dict[str, bool] | None
    ) -> None:
        """Set by the sample with the returned bytes only."""

        total = ARTrafficWiredTotal()
        _update(total, {"rx": 100}, 10)
        assert not total.returned
        _update(total, {"rx": 40}, 11, {"L1": False})
        assert not total.returned
        _update(total, {"rx": 101}, 12, links)
        assert total.returned
        _update(total, {"rx": 102}, 13, links)
        assert not total.returned

    def test_restart(self) -> None:
        """A router restart returns nothing."""

        total = ARTrafficWiredTotal()
        _update(total, {"rx": 100}, 10)
        _update(total, {"rx": 40}, 11)
        _update(total, {"rx": 1}, 1)

        assert not total.returned


class TestUpdateLinks:
    """Tests for ARTrafficWiredTotal.update with the port links."""

    _BOTH_DOWN: ClassVar = {"L1": False, "L2": False, "L3": True}
    _ONE_UP: ClassVar = {"L1": True, "L2": False, "L3": True}
    _BOTH_UP: ClassVar = {"L1": True, "L2": True, "L3": True}

    def test_return_one_by_one(self) -> None:
        """Ports disconnected together can return separately."""

        total = ARTrafficWiredTotal()
        _update(total, {"rx": 100}, 10)
        _update(total, {"rx": 10}, 11, self._BOTH_DOWN)

        assert _update(total, {"rx": 60}, 12, self._ONE_UP) == {"rx": 100}
        assert _update(total, {"rx": 61}, 13, self._ONE_UP) == {"rx": 100}
        assert _update(total, {"rx": 102}, 14, self._BOTH_UP) == {"rx": 102}
        assert total.to_dict()["lost"] == []

    def test_bytes_after_the_link(self) -> None:
        """The bytes can return one sample after the link."""

        total = ARTrafficWiredTotal()
        _update(total, {"rx": 100}, 10)
        _update(total, {"rx": 10}, 11, self._BOTH_DOWN)

        assert _update(total, {"rx": 10}, 12, self._ONE_UP) == {"rx": 100}
        assert _update(total, {"rx": 60}, 13, self._ONE_UP) == {"rx": 100}

    def test_falls_do_not_share_ports(self) -> None:
        """A port returns the bytes of its own fall only."""

        total = ARTrafficWiredTotal()
        _update(total, {"rx": 100}, 10)
        _update(total, {"rx": 60}, 11, self._ONE_UP)
        _update(total, {"rx": 10}, 12, self._BOTH_DOWN)

        assert total.to_dict()["lost"] == [
            {"counter": {"rx": 40}, "ports": ["L2"]},
            {"counter": {"rx": 50}, "ports": ["L1"]},
        ]

    def test_one_returns_while_one_falls(self) -> None:
        """A fall is kept when another port returns in the same sample."""

        total = ARTrafficWiredTotal()
        _update(total, {"rx": 100}, 10)
        _update(total, {"rx": 70}, 11, self._ONE_UP)

        links = {"L1": False, "L2": True, "L3": True}
        assert _update(total, {"rx": 40}, 12, links) == {"rx": 100}


class TestUpdate:
    """Tests for ARTrafficWiredTotal.update."""

    def test_no_wired(self) -> None:
        """A sample without the wired counter is kept as is."""

        total = ARTrafficWiredTotal()
        _update(total, {"rx": 100, "tx": 100}, 10)

        assert total.update({"BRIDGE": {"rx": 11}}) == {"BRIDGE": {"rx": 11}}
        assert _update(total, {"rx": 40, "tx": 30}, 12) == {
            "rx": 100,
            "tx": 100,
        }

    def test_port_disconnects_and_returns(self) -> None:
        """The bytes of a port are kept until the port brings them back."""

        total = ARTrafficWiredTotal()
        _update(total, {"rx": 100, "tx": 1000}, 10)

        down = _update(total, {"rx": 40, "tx": 300}, 11)
        assert down == {"rx": 100, "tx": 1000}
        traffic = _update(total, {"rx": 45, "tx": 310}, 12)
        assert traffic == {"rx": 105, "tx": 1010}
        up = _update(total, {"rx": 107, "tx": 1015}, 13)
        assert up == {"rx": 107, "tx": 1015}

    def test_several_ports(self) -> None:
        """Every disconnected port is kept and returned on its own."""

        total = ARTrafficWiredTotal()
        _update(total, {"rx": 100, "tx": 1000}, 10)
        _update(total, {"rx": 90, "tx": 900}, 11)
        both = _update(total, {"rx": 40, "tx": 300}, 12)
        assert both == {"rx": 100, "tx": 1000}

        # The second port returns, the first stays disconnected
        one = _update(total, {"rx": 91, "tx": 902}, 13)
        assert one == {"rx": 101, "tx": 1002}
        assert _update(total, {"rx": 101, "tx": 1003}, 14) == {
            "rx": 101,
            "tx": 1003,
        }

    def test_ports_return_together(self) -> None:
        """One rise can return the bytes of several ports."""

        total = ARTrafficWiredTotal()
        _update(total, {"rx": 100, "tx": 1000}, 10)
        _update(total, {"rx": 90, "tx": 900}, 11)
        _update(total, {"rx": 40, "tx": 300}, 12)

        assert _update(total, {"rx": 100, "tx": 1001}, 13) == {
            "rx": 100,
            "tx": 1001,
        }

    def test_one_direction_falls(self) -> None:
        """A direction with more new traffic than lost bytes keeps rising."""

        total = ARTrafficWiredTotal()
        _update(total, {"rx": 100, "tx": 1000}, 10)

        assert _update(total, {"rx": 105, "tx": 300}, 11) == {
            "rx": 105,
            "tx": 1000,
        }

    def test_restart(self) -> None:
        """A restart of the device starts the total over."""

        total = ARTrafficWiredTotal()
        _update(total, {"rx": 100, "tx": 1000}, 10)
        _update(total, {"rx": 40, "tx": 300}, 11)

        assert _update(total, {"rx": 1, "tx": 2}, 1) == {"rx": 1, "tx": 2}

    def test_restart_without_wired_fall(self) -> None:
        """A restart is seen when all ports were disconnected before it."""

        total = ARTrafficWiredTotal()
        _update(total, {"rx": 100, "tx": 1000}, 10)
        _update(total, {"rx": 0, "tx": 0}, 11)

        assert _update(total, {"rx": 5, "tx": 6}, 1) == {"rx": 5, "tx": 6}

    def test_input_unchanged(self) -> None:
        """The raw sample is not modified."""

        total = ARTrafficWiredTotal()
        _update(total, {"rx": 100, "tx": 1000}, 10)
        wired = {"rx": 40, "tx": 300}
        _update(total, wired, 11)

        assert wired == {"rx": 40, "tx": 300}


def test_saved_and_restored() -> None:
    """A total restored from JSON continues where the saved one stopped."""

    total = ARTrafficWiredTotal()
    _update(total, {"rx": 100, "tx": 1000}, 10)
    _update(total, {"rx": 40, "tx": 300}, 11, {"L1": False, "L2": True})

    restored = ARTrafficWiredTotal.from_dict(
        json.loads(json.dumps(total.to_dict()))
    )

    assert restored.to_dict() == total.to_dict()
    assert _update(restored, {"rx": 42, "tx": 305}, 12) == {
        "rx": 102,
        "tx": 1005,
    }


def test_deepcopy_shared() -> None:
    """A deep copy is the same object."""

    total = ARTrafficWiredTotal()

    assert deepcopy(total) is total
