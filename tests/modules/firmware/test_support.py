"""Tests for the firmware support helpers."""

from __future__ import annotations

import pytest

from asusrouter.modules.aimesh.enums import ARAiMeshCapability
from asusrouter.modules.device.identity import ARDeviceIdentity
from asusrouter.modules.firmware import ARFirmware, ARFirmwareCapability
from asusrouter.modules.firmware.support import (
    firmware_check_supported,
    firmware_install_all_supported,
    firmware_install_supported,
    firmware_node_note_supported,
    firmware_sync_supported,
)
from asusrouter.modules.support.flag import ARSupportType
from tests.helpers import make_identity

_GNUTON = "3004.388.8_2-gnuton1"
_MERLIN = "3004.388.8_2"
_STOCK = "3004_388_24000-g1a2b3c4"


def _identity(
    *capabilities: ARFirmwareCapability,
    firmware: str | None = _STOCK,
    router: bool = True,
) -> ARDeviceIdentity:
    """Build an identity with the firmware and its capabilities."""

    return make_identity(
        firmware=ARFirmware.from_string(firmware),
        support={
            ARSupportType.AIMESH_CAPABILITIES: {
                ARAiMeshCapability.ROUTER: router
            },
            ARSupportType.FIRMWARE_CAPABILITIES: dict.fromkeys(
                capabilities, True
            ),
        },
    )


_LIVE = ARFirmwareCapability.LIVE_UPDATE
_SYNC = ARFirmwareCapability.SYNC


@pytest.mark.parametrize(
    ("identity", "expected"),
    [
        pytest.param(_identity(_LIVE), True, id="supported"),
        pytest.param(_identity(_LIVE, firmware=_MERLIN), True, id="merlin"),
        pytest.param(_identity(), False, id="no_live_update"),
        pytest.param(ARDeviceIdentity(), False, id="unknown"),
        pytest.param(None, False, id="no_identity"),
    ],
)
def test_firmware_check_supported(
    identity: ARDeviceIdentity | None, expected: bool
) -> None:
    """Any firmware with live update can be checked."""

    assert firmware_check_supported(identity) is expected


@pytest.mark.parametrize(
    ("identity", "expected"),
    [
        pytest.param(_identity(_LIVE, _SYNC), True, id="group"),
        pytest.param(_identity(_LIVE), False, id="no_sync"),
        pytest.param(_identity(_LIVE, _SYNC, router=False), False, id="node"),
        pytest.param(
            _identity(_LIVE, _SYNC, firmware=_MERLIN), False, id="merlin"
        ),
        pytest.param(None, False, id="no_identity"),
    ],
)
def test_firmware_install_all_supported(
    identity: ARDeviceIdentity | None, expected: bool
) -> None:
    """Only a stock AiMesh router can update its group."""

    assert firmware_install_all_supported(identity) is expected


@pytest.mark.parametrize(
    ("identity", "expected"),
    [
        pytest.param(_identity(_LIVE), True, id="stock"),
        pytest.param(_identity(_LIVE, firmware=_MERLIN), False, id="merlin"),
        pytest.param(_identity(_LIVE, firmware=_GNUTON), False, id="gnuton"),
        pytest.param(_identity(_LIVE, firmware=None), False, id="no_firmware"),
        pytest.param(_identity(), False, id="no_live_update"),
        pytest.param(None, False, id="no_identity"),
    ],
)
def test_firmware_install_supported(
    identity: ARDeviceIdentity | None, expected: bool
) -> None:
    """Only stock firmware with live update can be installed."""

    assert firmware_install_supported(identity) is expected


@pytest.mark.parametrize(
    ("identity", "expected"),
    [
        pytest.param(_identity(), True, id="router"),
        pytest.param(_identity(firmware=_MERLIN), True, id="merlin"),
        pytest.param(_identity(router=False), False, id="not_router"),
        pytest.param(None, False, id="no_identity"),
    ],
)
def test_firmware_node_note_supported(
    identity: ARDeviceIdentity | None, expected: bool
) -> None:
    """Only an AiMesh router gets the release notes of its nodes."""

    assert firmware_node_note_supported(identity) is expected


@pytest.mark.parametrize(
    ("identity", "expected"),
    [
        pytest.param(_identity(_SYNC), True, id="sync"),
        pytest.param(_identity(_LIVE), False, id="single"),
        pytest.param(None, False, id="no_identity"),
    ],
)
def test_firmware_sync_supported(
    identity: ARDeviceIdentity | None, expected: bool
) -> None:
    """The group update follows its capability."""

    assert firmware_sync_supported(identity) is expected
