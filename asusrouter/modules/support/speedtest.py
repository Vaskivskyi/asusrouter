"""Supported SpeedTest."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.speedtest import ARSpeedTestCapability
from asusrouter.modules.support.flag import ARSupportValue
from asusrouter.modules.support.helpers import make_list_translator
from asusrouter.tools.readers import is_true_in_dict


def translate_speedtest(data: dict[str, Any]) -> bool:
    """Translate the SpeedTest support, False once the service has ended."""

    return is_true_in_dict(
        ARSupportValue.SPEEDTEST.value, data
    ) and not is_true_in_dict(ARSupportValue.SPEEDTEST_EOS.value, data)


translate_speedtest_capabilities = make_list_translator(
    {
        ARSupportValue.SPEEDTEST_10G.value: ARSpeedTestCapability.SPEED_10G,
    }
)
