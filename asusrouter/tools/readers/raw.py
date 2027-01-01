"""Readers that parse raw device payloads into shaped data."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from asusrouter.tools.converters.raw import raw_to_bool, raw_to_str
from asusrouter.tools.security import ARSecurityLevel, Sensitive

_LOGGER = logging.getLogger(__name__)

# Control characters (NUL..TAB) that break JSON; dropped in a single pass
_STRIP_CONTROL = dict.fromkeys(range(10))

# Fixups for the malformed JSON some endpoints emit
_JSON_DOUBLE_COMMA = re.compile(r"\s*,\s*,")
_JSON_LEADING_COMMA = re.compile(r"^\s*{\s*,")
_JSON_TRAILING_COMMA = re.compile(r",\s*}\s*$")
_JSON_EMPTY_VALUE = re.compile(r":\s*(,|\})")

# Legacy firmware emits the get_clientlist value without wrapping braces,
# so its entries leak to the top level; wrap them back into an object
_JSON_CLIENTLIST = re.compile(
    r'("get_clientlist":)\s*(".*?)'
    r'(\s*,\s*"get_clientlist_from_json_database")',
    re.DOTALL,
)

# Merlin 3006.102.10 closes the last array of sysinfo with `}` only
_JSON_UNCLOSED_ARRAY = re.compile(r"(\[[^\[\]{}]*?)\s*(\}\s*)$")

# Consider a 200 with redirect meta-refresh as a bounce page, not real data
_HTML_REDIRECT = re.compile(
    r"""http-equiv\s*=\s*["']?\s*refresh""", re.IGNORECASE
)


def is_redirect_page(content: str | None) -> bool:
    """Whether the content is an HTML meta-refresh bounce, not real data."""

    text = raw_to_str(content)
    return bool(text and _HTML_REDIRECT.search(text))


def is_true_in_dict(key: str, data: dict[str, Any]) -> bool:
    """Check if the key exists in the dict and is truthy."""

    return raw_to_bool(data.get(key)) is True


def read_json_content(content: str | None) -> dict[str, Any]:
    """Get the json content, repairing the malformed JSON some devices emit."""

    content = raw_to_str(content)
    if not content:
        return {}

    # Drop control characters that break json
    content = content.translate(_STRIP_CONTROL)

    # Valid JSON is never repaired, the fixups would alter string values
    try:
        return _as_dict(json.loads(content))
    except json.JSONDecodeError:
        pass

    # Handle missing values in JSON
    content = _JSON_DOUBLE_COMMA.sub(", ", content)
    content = _JSON_LEADING_COMMA.sub("{", content)
    content = _JSON_TRAILING_COMMA.sub("}", content)

    # Handle keys without values
    content = _JSON_EMPTY_VALUE.sub(r": null\1", content)

    # Close an array cut short by the end of the object
    content = _JSON_UNCLOSED_ARRAY.sub(r"\1]\2", content)

    # Rewrap an unwrapped get_clientlist value
    content = _JSON_CLIENTLIST.sub(r"\1{\2}\3", content)

    try:
        return _as_dict(json.loads(content))
    except json.JSONDecodeError as ex:
        _LOGGER.error(
            "Unable to decode json content with exception `%s`. "
            "Please, capture it with `async_dump_data` and fill in "
            "a bug report: %s",
            ex,
            Sensitive(content, ARSecurityLevel.UNSAFE),
        )
        return {}


def read_json_list(content: str) -> list[Any]:
    """Get the content of a JSON array."""

    try:
        data = json.loads(content.translate(_STRIP_CONTROL))
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []


def _as_dict(data: Any) -> dict[str, Any]:
    """Return the decoded JSON if it is an object, else empty."""

    return data if isinstance(data, dict) else {}
