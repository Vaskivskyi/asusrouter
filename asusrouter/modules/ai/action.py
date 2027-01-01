"""AI board actions for AsusRouter."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import re
import time
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from asusrouter.error import (
    AsusRouterConnectionError,
    AsusRouterError,
    AsusRouterTimeoutError,
)
from asusrouter.modules.action import ARAction
from asusrouter.modules.ai.enums import ARAISuggestion
from asusrouter.modules.ai.models import ARAIAnswer, ARAIBoardState
from asusrouter.modules.ai.source import (
    AI_BOARD_REQUEST,
    ARAIBoardSourceUniversal,
    translate_state,
)
from asusrouter.modules.ai.support import (
    ai_assistant_supported,
    ai_board_supported,
)
from asusrouter.modules.common.command import ARService
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.nvram import (
    ARNvramType,
    async_expire_state,
    async_fetch_values,
)
from asusrouter.modules.service.action import (
    ARServiceInput,
    ARServiceResult,
    async_run_service,
    service_with_arg,
)
from asusrouter.registry import ARCallableRegistry as ARCallReg
from asusrouter.tools.converters.raw import raw_to_str
from asusrouter.tools.poll import async_poll_until
from asusrouter.tools.types import ARCallbackType

if TYPE_CHECKING:
    from asusrouter.modules.device.identity import ARDeviceIdentity

_LOGGER = logging.getLogger(__name__)

_REFRESH = service_with_arg(ARService.AI_BOARD_REQUEST, "query")

_KEY_ANSWER = "data"
_KEY_QUESTION = "question"
# An answer ends like `[metadata]id=10024,desc=wifi_setting[/metadata] (95%)`
_MATCH = re.compile(r"\s*\((\d+(?:\.\d+)?)%\)\s*$")
_SUGGESTION = re.compile(r"\s*\[metadata\]id=\d+,desc=([^\]]+)\[/metadata\]")
# The web panel does not show an answer below it
_MATCH_MIN = 20

# The download begins within seconds
_START_INTERVAL = 1.0
_START_ATTEMPTS = 20


class ARAIBoardRefreshAction(ARAction):
    """Ask the AI board for its state, it takes a few seconds to arrive."""


class ARAIBoardInstallAction(ARAction):
    """Install the offered firmware on the AI board, it takes minutes."""


class ARAIBoardRebootAction(ARAction):
    """Reboot the AI board, its apps stop until it is back."""


@dataclass(eq=False, repr=False)
class ARAIQuestionAction(ARAction):
    """Ask the assistant of the AI board, it understands only English."""

    question: str

    def _key(self) -> tuple[Any, ...]:
        """Get the key for equality and hashing."""

        return (self.question,)


async def _async_run(
    callback: ARCallbackType,
    service: ARServiceInput,
    *,
    fetch_raw_callback: ARCallbackType | None = None,
    identity: ARDeviceIdentity | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Run a service of the AI board."""

    if not ai_board_supported(identity):
        return ARServiceResult(success=False)

    return await async_run_service(
        callback, service, fetch_raw_callback=fetch_raw_callback
    )


async def run_refresh(
    callback: ARCallbackType, action: ARAIBoardRefreshAction, **kwargs: Any
) -> ARServiceResult:
    """Ask the AI board for its state."""

    return await _async_run(callback, _REFRESH, **kwargs)


async def run_reboot(
    callback: ARCallbackType, action: ARAIBoardRebootAction, **kwargs: Any
) -> ARServiceResult:
    """Reboot the AI board."""

    return await _async_run(callback, ARService.AI_BOARD_REBOOT, **kwargs)


async def _async_get_state(
    fetch_data_callback: ARCallbackType | None,
) -> ARAIBoardState:
    """Get the state of the board without its apps."""

    return translate_state(
        await async_fetch_values(fetch_data_callback, AI_BOARD_REQUEST)
    )


async def _async_confirm_install(
    fetch_data_callback: ARCallbackType | None,
) -> bool:
    """Wait until the device reports a running installation."""

    async def probe(**kwargs: Any) -> bool:
        try:
            return (await _async_get_state(fetch_data_callback)).installing
        except AsusRouterError:
            return False

    return bool(
        await async_poll_until(
            probe,
            bool,
            interval=_START_INTERVAL,
            attempts=_START_ATTEMPTS,
        )
    )


async def run_install(
    callback: ARCallbackType,
    action: ARAIBoardInstallAction,
    *,
    fetch_data_callback: ARCallbackType | None = None,
    expire_callback: ARCallbackType | None = None,
    identity: ARDeviceIdentity | None = None,
    **kwargs: Any,
) -> ARServiceResult:
    """Start the installation of the offered firmware."""

    if not ai_board_supported(identity):
        return ARServiceResult(success=False)

    state = await _async_get_state(fetch_data_callback)
    if state.installing or state.firmware_available is None:
        _LOGGER.debug("Install rejected: already installing or no update")
        return ARServiceResult(success=False)

    # The reply can be lost while the installation runs
    try:
        result = await async_run_service(
            callback,
            ARService.AI_BOARD_FIRMWARE_UPGRADE,
            # The web panel follows the installation by its start time
            arguments={ARNvramType.AI_RESCUE_TIME.value: int(time.time())},
            fetch_raw_callback=kwargs.get("fetch_raw_callback"),
        )
    except (AsusRouterConnectionError, AsusRouterTimeoutError) as ex:
        _LOGGER.debug("No reply to the install command: %s", ex)
        if not await _async_confirm_install(fetch_data_callback):
            raise
        result = ARServiceResult(success=True)
    else:
        if result.success and not await _async_confirm_install(
            fetch_data_callback
        ):
            _LOGGER.debug("Install failed: the device did not start it")
            result = ARServiceResult(success=False)

    if result.success:
        await async_expire_state(
            expire_callback, ARAIBoardSourceUniversal, items=AI_BOARD_REQUEST
        )
    return result


def translate_answer(data: Any) -> ARAIAnswer | None:
    """Translate the reply of the assistant, None without an answer."""

    text = (
        raw_to_str(data.get(_KEY_ANSWER)) if isinstance(data, dict) else None
    )
    if not text:
        return None

    match: float | None = None
    if (found := _MATCH.search(text)) is not None:
        match = float(found.group(1))
        text = text[: found.start()]
    if match is not None and match < _MATCH_MIN:
        return ARAIAnswer(match=match)

    return ARAIAnswer(
        text=_SUGGESTION.sub("", text).strip() or None,
        match=match,
        suggestions=tuple(
            ARAISuggestion.from_value(name)
            for name in _SUGGESTION.findall(text)
        ),
    )


async def run_question(
    callback: ARCallbackType,
    action: ARAIQuestionAction,
    *,
    identity: ARDeviceIdentity | None = None,
    **kwargs: Any,
) -> ARAIAnswer | None:
    """Ask the assistant a question."""

    if not action.question.strip() or not ai_assistant_supported(identity):
        return None

    data = await callback(
        endpoint=AREndpoint.FETCH_AI_BOARD_ASSISTANT,
        request=f"{_KEY_QUESTION}={quote(action.question, safe='')}",
    )
    return translate_answer(data)


ARCallReg.register_action(ARAIBoardInstallAction, run_action=run_install)
ARCallReg.register_action(ARAIBoardRebootAction, run_action=run_reboot)
ARCallReg.register_action(ARAIBoardRefreshAction, run_action=run_refresh)
ARCallReg.register_action(ARAIQuestionAction, run_action=run_question)


__all__ = [
    "ARAIBoardInstallAction",
    "ARAIBoardRebootAction",
    "ARAIBoardRefreshAction",
    "ARAIQuestionAction",
    "run_install",
    "run_question",
    "run_reboot",
    "run_refresh",
    "translate_answer",
]
