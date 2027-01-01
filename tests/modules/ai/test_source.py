"""Tests for the AI board data source."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest

from asusrouter.modules.ai.enums import ARAIBoardAppType
from asusrouter.modules.ai.models import ARAIBoardApp, ARAIBoardState
from asusrouter.modules.ai.source import (
    AI_BOARD_REQUEST,
    ARAIBoardSourceUniversal,
    fetch_state,
    translate_state,
)
from asusrouter.modules.endpoint import AREndpoint, get_endpoint_reader
from asusrouter.modules.nvram import ARNvramType
from asusrouter.tools.identifiers import IpAddress, MacAddress
from tests.helpers import make_identity

from .helpers import ai_identity

IP = "192.0.2.20"
MAC = "02:00:00:00:00:01"
KIB = 1024

VALUES: dict[Any, Any] = {
    ARNvramType.AI_BOARD_FIRMWARE: "3.0.0.2",
    ARNvramType.AI_BOARD_FIRMWARE_BUILD: "102",
    ARNvramType.AI_BOARD_FIRMWARE_NUMBER: "137",
    ARNvramType.AI_BOARD_FIRMWARE_HASH: "09d07b9",
    ARNvramType.AI_BOARD_SDK_NUMBER: "19",
    ARNvramType.AI_BOARD_SDK_HASH: "ec2d4",
    ARNvramType.AI_BOARD_FIRMWARE_AVAILABLE: (
        "3_0_0_2_102_171-g7f63bc6_19-gec2d4"
    ),
    ARNvramType.AI_BOARD_FIRMWARE_FLAG: "1",
    ARNvramType.AI_BOARD_HARDWARE: "R01",
    ARNvramType.AI_BOARD_IP: IP,
    ARNvramType.AI_BOARD_MAC: MAC,
    ARNvramType.AI_BOARD_MEMORY_FREE: "2194560",
    ARNvramType.AI_BOARD_MEMORY_TOTAL: "3488056",
    ARNvramType.AI_BOARD_STATUS: "success",
    ARNvramType.AI_APP_STATUS: "",
    ARNvramType.AI_ERROR_CODE: "0",
    ARNvramType.AI_PROGRESS: "",
    ARNvramType.AI_STATUS: "",
    ARNvramType.AI_STEP: "",
    ARNvramType.AI_STEPS: "",
}
RAW_APPS = (
    r'[ { "name": "formal-portainer-asus", "repo": "portainer\/portainer-ce",'
    r' "tag": "2.33.0", "status": "Up 2 months" }, { "name": "slm-asus",'
    r' "repo": "asusnw\/slm", "tag": "latest", "status": "Up 5 weeks" } ]'
)


def _translate_apps(apps: Any) -> tuple[ARAIBoardApp, ...]:
    """Translate only the apps."""

    return translate_state({AREndpoint.FETCH_AI_BOARD_APPS: apps}).apps


class TestFetchState:
    """Tests for fetch_state."""

    async def test_fetch(self) -> None:
        """The state comes from NVRAM, the apps from their endpoint."""

        callback = AsyncMock(return_value=[])
        get_data = AsyncMock(return_value=VALUES)

        result = await fetch_state(
            callback,
            ARAIBoardSourceUniversal,
            fetch_data_callback=get_data,
            identity=ai_identity(),
        )

        assert result == {**VALUES, AREndpoint.FETCH_AI_BOARD_APPS: []}
        callback.assert_awaited_once_with(
            endpoint=AREndpoint.FETCH_AI_BOARD_APPS
        )
        get_data.assert_awaited_once_with(AI_BOARD_REQUEST)

    async def test_no_board(self) -> None:
        """A device without the board is not asked."""

        callback = AsyncMock()

        result = await fetch_state(
            callback,
            ARAIBoardSourceUniversal,
            fetch_data_callback=callback,
            identity=make_identity(),
        )

        assert result == {}
        callback.assert_not_awaited()


class TestTranslateState:
    """Tests for translate_state."""

    def test_state(self) -> None:
        """A real reply of the device is read."""

        apps = get_endpoint_reader(AREndpoint.FETCH_AI_BOARD_APPS)(RAW_APPS)

        state = translate_state(
            {**VALUES, AREndpoint.FETCH_AI_BOARD_APPS: apps}
        )

        assert state == ARAIBoardState(
            online=True,
            ip=IpAddress.from_value(IP),
            mac=MacAddress.from_value(MAC),
            hardware="R01",
            firmware="3.0.0.2.102_137-g09d07b9_19-gec2d4",
            firmware_available="3.0.0.2.102_171-g7f63bc6_19-gec2d4",
            memory_free=2194560 * KIB,
            memory_total=3488056 * KIB,
            apps=(
                ARAIBoardApp(
                    name="formal-portainer-asus",
                    type=ARAIBoardAppType.PORTAINER,
                    image="portainer/portainer-ce",
                    tag="2.33.0",
                    running=True,
                ),
                ARAIBoardApp(
                    name="slm-asus",
                    type=ARAIBoardAppType.ASSISTANT,
                    image="asusnw/slm",
                    tag="latest",
                    running=True,
                ),
            ),
        )

    @pytest.mark.parametrize(
        ("status", "expected"),
        [("success", True), ("failed", False), ("", None), (None, None)],
    )
    def test_online(self, status: Any, expected: bool | None) -> None:
        """The status is empty until the board answers."""

        state = translate_state({ARNvramType.AI_BOARD_STATUS: status})

        assert state.online is expected

    @pytest.mark.parametrize(
        ("flag", "version", "expected"),
        [
            ("0", "3_0_0_2_102_171", None),
            ("", "3_0_0_2_102_171", None),
            ("2", "3_0_0_2_102_171", "3.0.0.2.102_171"),
            ("1", "", None),
        ],
    )
    def test_firmware_available(
        self, flag: str, version: str, expected: str | None
    ) -> None:
        """Only a version marked as newer is shown."""

        state = translate_state(
            {
                ARNvramType.AI_BOARD_FIRMWARE_FLAG: flag,
                ARNvramType.AI_BOARD_FIRMWARE_AVAILABLE: version,
            }
        )

        assert state.firmware_available == expected

    @pytest.mark.parametrize(
        "key", [ARNvramType.AI_APP_STATUS, ARNvramType.AI_STATUS]
    )
    @pytest.mark.parametrize(
        ("status", "expected"),
        [
            ("START", True),
            ("DOWNLOAD", True),
            ("DONE", False),
            ("DOCKER_DONE", False),
            ("failed", False),
            ("", False),
            (None, False),
        ],
    )
    def test_installing(
        self, key: ARNvramType, status: str | None, expected: bool
    ) -> None:
        """Every status but the ended ones means a running installation."""

        assert translate_state({key: status}).installing is expected

    @pytest.mark.parametrize(
        ("status", "code", "installing", "failed"),
        [
            ("DOWNLOAD_FW", "0", True, False),
            ("VERIFY_FW", "200", True, False),
            # The signature was refused
            ("VERIFY_FW", "406", False, True),
            ("failed", "500", False, True),
            ("DONE", "0", False, False),
            # Left from an earlier installation
            ("", "400", False, False),
        ],
    )
    def test_install_failed(
        self, status: str, code: str, installing: bool, failed: bool
    ) -> None:
        """A failed installation of a firmware is not a running one."""

        state = translate_state(
            {ARNvramType.AI_STATUS: status, ARNvramType.AI_ERROR_CODE: code}
        )

        assert state.installing is installing
        assert state.install_failed is failed

    @pytest.mark.parametrize(
        ("status", "steps", "step", "percent", "expected"),
        [
            # Sent to the board, counts up to 100 % before the steps
            ("DOWNLOAD", "1", "1", "46", None),
            ("PROGRESS", "13", "3", "53", 19),
            ("PROGRESS", "13", "13", "100", 100),
            ("PROGRESS", "13", "9", "", 61),
            ("PROGRESS", "0", "0", "0", None),
            ("DONE", "0", "0", "0", None),
        ],
    )
    def test_install_progress(
        self,
        status: str,
        steps: str,
        step: str,
        percent: str,
        expected: int | None,
    ) -> None:
        """The steps of a real update give one progress."""

        state = translate_state(
            {
                ARNvramType.AI_STATUS: status,
                ARNvramType.AI_STEPS: steps,
                ARNvramType.AI_STEP: step,
                ARNvramType.AI_PROGRESS: percent,
            }
        )

        assert state.install_progress == expected

    def test_firmware_incomplete(self) -> None:
        """A version with a missing part is not known."""

        values = {**VALUES, ARNvramType.AI_BOARD_FIRMWARE_HASH: ""}

        assert translate_state(values).firmware is None

    def test_apps(self) -> None:
        """Own containers of the user are kept, stopped ones too."""

        apps = _translate_apps(
            [
                {"name": "own", "status": "Exited (0) 2 days ago"},
                {"name": "", "status": "Up 2 days"},
                {"status": "Up 2 days"},
                "broken",
            ]
        )

        assert apps == (ARAIBoardApp(name="own"),)
        assert apps[0].type is ARAIBoardAppType.UNKNOWN

    @pytest.mark.parametrize("data", [None, {}, "text"])
    def test_no_data(self, data: Any) -> None:
        """Missing data gives an empty state."""

        assert translate_state(data) == ARAIBoardState()
        assert _translate_apps(data) == ()
