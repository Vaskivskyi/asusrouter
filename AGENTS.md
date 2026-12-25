# Instructions for AI agents

These rules apply to every AI agent or assistant that works with this repository or opens issues, pull requests or discussions in it.

## Issues

- Open an issue only with one of the issue forms, [bug report](.github/ISSUE_TEMPLATE/bug_report.yml) or [device support](.github/ISSUE_TEMPLATE/device_support.yml)
- Without the GitHub UI, write the body with every heading of the form (`### ...`) in the same order, and fill in every required field
- Issues without the form are closed automatically
- Home Assistant integration issues go to [Vaskivskyi/ha-asusrouter](https://github.com/Vaskivskyi/ha-asusrouter)
- Feature ideas are not issues, open them in [Discussions | Ideas](https://github.com/Vaskivskyi/asusrouter/discussions/new?category=ideas)

## AI use

- Fill in the AI use field truthfully, and say that the text was written by AI
- Report only facts the user checked, e.g. device model, firmware, versions, logs. No guessed causes or fixes

## Facts, not guesses

- Never guess what a device value, nvram key or flag means. Check the firmware source or the router web panel, or say that it is unknown
- Show the real raw strings and values the device returns, not a summary of them
- When device data is ambiguous, follow what the router web panel shows
- No claims about performance without a measurement
- Never post passwords, tokens, serial numbers, public IPs or MAC addresses. Diagnostics of the integration are already redacted, logs are not

## Pull requests

- Fill in the pull request template, including the AI use part
- Never tick **I fully understand the code**, only a human may do it. Leave it unticked, keep the line, and ask the user to read the code before the pull request is opened, and to tick it only if they fully understand the code
- One change per pull request, based on `dev`
- Keep the change small and in the module it belongs to. No drive-by refactors or reformatting
- Run `uv sync --all-groups`, then `uv run prek run --all-files` and `uv run pytest`. Coverage must stay at 100%

## Code

- Python 3.11+, every module starts with `from __future__ import annotations`, fully typed (mypy strict)
- Public types start with `AR`, async functions with `async_`
- Output uses enums and typed models, never plain string dict keys or raw device strings
- Enums have an `UNKNOWN` member first. Existing enum values are never removed
- Docstrings are one line. Comments are rare, short and say why, not what
- Tests mirror the module structure, one test per function, no real device identifiers. Raw device data in `tests/test_data` is never deleted
