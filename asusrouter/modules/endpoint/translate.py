"""Endpoint-specific content translators."""

from __future__ import annotations

from typing import Any

from asusrouter.tools.readers import read_json_content

# Readers tied to a single endpoint and not reused elsewhere live here,
# next to the endpoint definitions


def read_wan_lan_status(content: str) -> dict[str, Any]:
    """Read the wan/lan port status content.

    The endpoint wraps the JSON in a `get_wan_lan_status = {...};`
    assignment, so the prefix and trailing semicolon are stripped first.
    """

    content = (
        content.strip().removeprefix("get_wan_lan_status = ").removesuffix(";")
    )

    return read_json_content(content)
