"""Tests for the error module."""

from __future__ import annotations

from asusrouter.error import AsusRouterAccessError
from asusrouter.modules.common.access import ARAccessError


class TestAsusRouterAccessError:
    """Tests for AsusRouterAccessError."""

    def test_carries_code(self) -> None:
        """The code and the attributes are kept on the error."""

        ex = AsusRouterAccessError(
            "Access error",
            error=ARAccessError.TRY_AGAIN,
            attributes={"timeout": 60},
        )

        assert ex.error is ARAccessError.TRY_AGAIN
        assert ex.attributes == {"timeout": 60}
        assert ex.args == ("Access error", None)

    def test_defaults(self) -> None:
        """An error without a code is UNKNOWN with no attributes."""

        ex = AsusRouterAccessError("denied")

        assert ex.error is ARAccessError.UNKNOWN
        assert ex.attributes == {}
