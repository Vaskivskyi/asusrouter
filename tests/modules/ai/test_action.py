"""Tests for the AI board actions."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.error import (
    AsusRouterConnectionError,
    AsusRouterError,
    AsusRouterTimeoutError,
)
from asusrouter.modules.ai import action as action_module
from asusrouter.modules.ai.action import (
    ARAIBoardInstallAction,
    ARAIBoardRebootAction,
    ARAIBoardRefreshAction,
    ARAIQuestionAction,
    run_install,
    run_question,
    run_reboot,
    run_refresh,
    translate_answer,
)
from asusrouter.modules.ai.enums import ARAICapability, ARAISuggestion
from asusrouter.modules.ai.models import ARAIAnswer
from asusrouter.modules.ai.source import (
    AI_BOARD_REQUEST,
    ARAIBoardSourceUniversal,
)
from asusrouter.modules.endpoint import AREndpoint
from asusrouter.modules.nvram import ARNvramType
from tests.helpers import make_identity, pushed_payload, service_poster

from .helpers import ai_identity

RUNNERS = pytest.mark.parametrize(
    ("runner", "action", "service"),
    [
        (run_refresh, ARAIBoardRefreshAction(), "start_ai_request query"),
        (run_reboot, ARAIBoardRebootAction(), "start_ai_reboot"),
    ],
)


class TestRunService:
    """Tests for run_refresh and run_reboot."""

    @RUNNERS
    async def test_run(self, runner: Any, action: Any, service: str) -> None:
        """Only the service is sent, no setting is changed."""

        callback = service_poster(service)

        result = await runner(callback, action, identity=ai_identity())

        assert result.success
        assert pushed_payload(callback) == {
            "action_mode": "apply",
            "rc_service": service,
        }

    @RUNNERS
    async def test_no_board(
        self, runner: Any, action: Any, service: str
    ) -> None:
        """A device without the board is not asked."""

        callback = AsyncMock()

        result = await runner(callback, action, identity=make_identity())

        assert not result.success
        callback.assert_not_awaited()


SERVICE_INSTALL = "start_webs_ai_upgrade"
OFFERED = {
    ARNvramType.AI_BOARD_FIRMWARE_FLAG: "1",
    ARNvramType.AI_BOARD_FIRMWARE_AVAILABLE: "3_0_0_2_102_171",
}
STARTED = {**OFFERED, ARNvramType.AI_STATUS: "START"}


@pytest.fixture
def _no_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    """Poll without waiting."""

    monkeypatch.setattr(action_module, "_START_INTERVAL", 0)
    monkeypatch.setattr(action_module.time, "time", lambda: 1000.5)


@pytest.mark.usefixtures("_no_wait")
class TestRunInstall:
    """Tests for run_install."""

    async def test_run(self) -> None:
        """The same request as of the web panel is sent and confirmed."""

        callback = service_poster(SERVICE_INSTALL)
        expire = AsyncMock()

        result = await run_install(
            callback,
            ARAIBoardInstallAction(),
            fetch_data_callback=AsyncMock(
                side_effect=[OFFERED, AsusRouterError("Busy"), STARTED]
            ),
            expire_callback=expire,
            identity=ai_identity(),
        )

        assert result.success
        assert pushed_payload(callback) == {
            "action_mode": "apply",
            "ai_rescue_ts": 1000,
            "rc_service": SERVICE_INSTALL,
        }
        assert [call.args[0] for call in expire.await_args_list] == [
            ARAIBoardSourceUniversal,
            *AI_BOARD_REQUEST,
        ]

    @pytest.mark.parametrize(
        ("identity", "values"),
        [
            (make_identity(), OFFERED),
            (ai_identity(), {}),
            (ai_identity(), STARTED),
            (ai_identity(), {**OFFERED, ARNvramType.AI_APP_STATUS: "CHECK"}),
        ],
        ids=["no_board", "no_update", "installing", "installing_app"],
    )
    async def test_rejected(self, identity: Any, values: Any) -> None:
        """Nothing is sent without an update or during an installation."""

        callback = AsyncMock()

        result = await run_install(
            callback,
            ARAIBoardInstallAction(),
            fetch_data_callback=AsyncMock(return_value=values),
            identity=identity,
        )

        assert not result.success
        callback.assert_not_awaited()

    @pytest.mark.parametrize("service", [SERVICE_INSTALL, "other"])
    async def test_not_started(self, service: str) -> None:
        """An installation which never begins is a failure."""

        result = await run_install(
            service_poster(service),
            ARAIBoardInstallAction(),
            fetch_data_callback=AsyncMock(return_value=OFFERED),
            identity=ai_identity(),
        )

        assert not result.success

    @pytest.mark.parametrize(
        "error", [AsusRouterConnectionError, AsusRouterTimeoutError]
    )
    async def test_lost_reply(self, error: type[AsusRouterError]) -> None:
        """A lost reply counts only when the installation did not begin."""

        callback = AsyncMock(side_effect=error("Lost"))

        result = await run_install(
            callback,
            ARAIBoardInstallAction(),
            fetch_data_callback=AsyncMock(side_effect=[OFFERED, STARTED]),
            identity=ai_identity(),
        )
        assert result.success

        with pytest.raises(error):
            await run_install(
                callback,
                ARAIBoardInstallAction(),
                fetch_data_callback=AsyncMock(return_value=OFFERED),
                identity=ai_identity(),
            )
        assert callback.await_count == 2  # noqa: PLR2004


class TestTranslateAnswer:
    """Tests for translate_answer."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            pytest.param(
                "go to [Network] and change the password. "
                "[metadata]id=10024,desc=wifi_setting[/metadata] (103.2%)",
                ARAIAnswer(
                    text="go to [Network] and change the password.",
                    match=103.2,
                    suggestions=(ARAISuggestion.WIFI_SETTINGS,),
                ),
                id="suggestion",
            ),
            pytest.param(
                "[metadata]id=10009,desc=system_led_off[/metadata] (88.2%)",
                ARAIAnswer(match=88.2, suggestions=(ARAISuggestion.LED_OFF,)),
                id="only_suggestion",
            ),
            pytest.param(
                "Text (50% off)",
                ARAIAnswer(text="Text (50% off)"),
                id="no_match",
            ),
            pytest.param(
                "Text [metadata]id=99999,desc=new[/metadata] (20%)",
                ARAIAnswer(
                    text="Text",
                    match=20,
                    suggestions=(ARAISuggestion.UNKNOWN,),
                ),
                id="unknown_suggestion",
            ),
            pytest.param(
                "Text [metadata]id=10003,desc=reboot[/metadata] (19.9%)",
                ARAIAnswer(match=19.9),
                id="low_match",
            ),
        ],
    )
    def test_answer(self, raw: str, expected: ARAIAnswer) -> None:
        """The match and the suggestions are not part of the text."""

        assert translate_answer({"data": raw}) == expected

    @pytest.mark.parametrize(
        "data", [None, {}, {"data": ""}, {"error": "Timeout was reached"}]
    )
    def test_no_answer(self, data: Any) -> None:
        """The assistant can be off or still starting."""

        assert translate_answer(data) is None


class TestRunQuestion:
    """Tests for run_question."""

    async def test_run(self) -> None:
        """The question is encoded, also characters with a meaning."""

        callback = AsyncMock(return_value={"data": "Yes (100%)"})

        answer = await run_question(
            callback,
            ARAIQuestionAction("Is it on; really & how?"),
            identity=ai_identity(ARAICapability.SLM),
        )

        assert answer == ARAIAnswer(text="Yes", match=100)
        callback.assert_awaited_once_with(
            endpoint=AREndpoint.FETCH_AI_BOARD_ASSISTANT,
            request="question=Is%20it%20on%3B%20really%20%26%20how%3F",
        )

    @pytest.mark.parametrize(
        ("question", "identity"),
        [("Hello", ai_identity()), (" ", ai_identity(ARAICapability.SLM))],
    )
    async def test_not_sent(self, question: str, identity: Any) -> None:
        """Nothing is sent without an assistant or a question."""

        callback = AsyncMock()

        assert (
            await run_question(
                callback, ARAIQuestionAction(question), identity=identity
            )
            is None
        )
        callback.assert_not_awaited()


def test_question_key() -> None:
    """Questions differ by their text."""

    assert ARAIQuestionAction("a") == ARAIQuestionAction("a")
    assert ARAIQuestionAction("a") != ARAIQuestionAction("b")
