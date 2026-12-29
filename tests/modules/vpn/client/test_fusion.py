"""Tests for the VPN Fusion client backend."""

from __future__ import annotations

from typing import Any

import pytest

from asusrouter.modules.common.wan import ARWanStopReason
from asusrouter.modules.firmware import ARFirmware, ARFirmwareType
from asusrouter.modules.support.flag import ARSupportType
from asusrouter.modules.vpn.client import fusion, wireguard
from asusrouter.modules.vpn.enums import (
    ARVpnCapability,
    ARVpnClientField,
    ARVpnError,
    ARVpnProtocol,
    ARVpnState,
)
from asusrouter.tools.identifiers import IpInterface, Password, Username
from tests.helpers import make_identity

# Three profiles (fake identifiers): a connected WireGuard client, a connecting
# OpenVPN client on the default WAN, and a failed, inactive PPTP client
_DATA: dict[str, Any] = {
    # The device HTML-encodes the `<` / `>` list delimiters (&#60 / &#62)
    "get_vpnc_status": "2&#620&#625&#601&#620&#626&#604&#622&#627",
    "get_vpnc_nondef_wan_prof_list": "5&#620&#606&#621&#607&#620",
    "vpnc_default_wan": "6",
    "vpnc_pptp_options_x_list": "&#60auto&#60auto&#60dhcp",
    "vpnc_clientlist": (
        "Home/WG&#62WireGuard&#622&#62&#62&#621&#625&#62&#62&#620&#620&#62Web"
        "&#60OVPN&#62OpenVPN&#623&#62user1&#62pass1&#621&#626"
        "&#62region1&#62&#620&#620&#62Web"
        "&#60MyPPTP&#62PPTP&#62vpn.example.test&#62puser&#62ppass"
        "&#620&#627&#62&#62&#620&#620&#62Web"
    ),
    "wgc2_priv": "cHJpdmZha2U=",
    "wgc2_addr": "10.9.0.2/32",
    "wgc2_dns": "10.9.0.1",
    "wgc2_mtu": "1420",
    "wgc2_ppub": "cHViZmFrZQ==",
    "wgc2_psk": "",
    "wgc2_aips": "0.0.0.0/0",
    "wgc2_ep_addr": "203.0.113.5",
    "wgc2_ep_port": "51820",
    "wgc2_alive": "25",
    "wgc2_nat": "1",
}

# Pre-Fusion 5-column profile (`name>type>server>username>password`)
_CLASSIC_LIST = "Office>PPTP>vpn.example.com>user>pass"


@pytest.mark.parametrize(
    ("support", "clientlist", "expected"),
    [
        # The `vpn_fusion` flag decides, whatever the clientlist
        ({ARVpnCapability.FUSION: True}, None, True),
        ({ARVpnCapability.CLIENT: True}, _CLASSIC_LIST, False),
        ({}, _CLASSIC_LIST, False),
        # Support not known: a filled clientlist means Fusion
        (None, _CLASSIC_LIST, True),
        (None, "", False),
        (None, None, False),
    ],
)
def test_in_use(
    support: dict[ARVpnCapability, Any] | None,
    clientlist: str | None,
    expected: bool,
) -> None:
    """The support flag picks the backend, the clientlist only without it."""

    identity = make_identity(
        support=(
            {}
            if support is None
            else {ARSupportType.VPN_CAPABILITIES: support}
        )
    )
    assert fusion.in_use(clientlist, identity) is expected


@pytest.mark.parametrize(
    ("version", "firmware_type", "expected"),
    [
        ("3.0.0.6.102.10_0", ARFirmwareType.MERLIN, False),
        ("3.0.0.4.388.8_2-gnuton1", ARFirmwareType.GNUTON, True),
        ("3.0.0.6.102_37094", ARFirmwareType.STOCK, True),
    ],
)
def test_in_use_firmware(
    version: str, firmware_type: ARFirmwareType, expected: bool
) -> None:
    """Merlin runs the classic clients although it sets the flag."""

    firmware = ARFirmware.from_string(version)
    assert firmware.firmware_type is firmware_type
    identity = make_identity(
        firmware=firmware,
        support={
            ARSupportType.VPN_CAPABILITIES: {ARVpnCapability.FUSION: True}
        },
    )
    assert fusion.in_use(None, identity) is expected


def test_in_use_without_identity() -> None:
    """Without an identity, the clientlist decides."""

    assert fusion.in_use(_CLASSIC_LIST, None) is True


@pytest.mark.parametrize(
    ("support", "expected"),
    [
        (
            {
                ARSupportType.VPN_CAPABILITIES: {
                    ARVpnCapability.FUSION: True,
                    ARVpnCapability.FUSION_CONNECTIONS: 4,
                }
            },
            4,
        ),
        ({ARSupportType.VPN_CAPABILITIES: {}}, None),
        ({}, None),
        (None, None),
    ],
)
def test_max_active(support: dict[Any, Any] | None, expected: Any) -> None:
    """The limit comes from the capabilities, None when not known."""

    identity = None if support is None else make_identity(support=support)
    assert fusion.max_active(identity) == expected


class TestNvramItems:
    """Tests for nvram_items."""

    def test_contains(self) -> None:
        """Items cover the clientlist plus every WireGuard client unit."""

        keys = [item.as_hook()[1] for item in fusion.nvram_items()]
        assert "vpnc_clientlist" in keys
        assert "vpnc_default_wan" in keys
        assert "vpn_client1_errno" in keys
        assert "wgc1_priv" in keys
        assert f"wgc{wireguard.UNITS[-1]}_nat" in keys


class TestStatus:
    """Tests for _status."""

    def test_maps_by_vpnc_idx(self) -> None:
        """Each status row maps vpnc_idx to (state, reason)."""

        status = fusion._status(_DATA)
        assert status[5] == (ARVpnState.CONNECTED, 0)
        assert status[6] == (ARVpnState.CONNECTING, 0)
        assert status[7] == (ARVpnState.ERROR, 2)

    def test_skips_bad_rows(self) -> None:
        """Rows without a vpnc_idx are skipped; unknown codes are UNKNOWN."""

        status = fusion._status({"get_vpnc_status": "2>0><9>0>3"})
        assert 3 in status
        assert status[3][0] is ARVpnState.UNKNOWN
        assert len(status) == 1

    def test_absent(self) -> None:
        """No status hook yields an empty map."""

        assert fusion._status({}) == {}


class TestDefaultWanSupport:
    """Tests for _default_wan_support."""

    def test_maps(self) -> None:
        """`0` means allowed on the default WAN; anything else is not."""

        support = fusion._default_wan_support(_DATA)
        assert support == {5: True, 6: False, 7: True}

    def test_absent(self) -> None:
        """No hook yields an empty map."""

        assert fusion._default_wan_support({}) == {}

    def test_skips_bad_rows(self) -> None:
        """Rows without a numeric vpnc_idx are skipped."""

        support = fusion._default_wan_support(
            {"get_vpnc_nondef_wan_prof_list": ">0<5>0"}
        )
        assert support == {5: True}


class TestTranslate:
    """Tests for translate."""

    def test_empty(self) -> None:
        """No clientlist yields an empty result."""

        assert fusion.translate({}) == {}

    def test_groups_by_protocol(self) -> None:
        """Profiles group by protocol, keyed by vpnc_idx."""

        result = fusion.translate(_DATA)
        assert set(result) == {
            ARVpnProtocol.WIREGUARD,
            ARVpnProtocol.OPENVPN,
            ARVpnProtocol.PPTP,
        }
        assert set(result[ARVpnProtocol.WIREGUARD]) == {5}

    def test_wireguard_profile(self) -> None:
        """The WireGuard profile carries three ids, status and peer config."""

        wg = fusion.translate(_DATA)[ARVpnProtocol.WIREGUARD][5]
        assert wg[ARVpnClientField.NAME] == "Home/WG"
        assert wg[ARVpnClientField.POSITION] == 0  # control target
        assert wg[ARVpnClientField.UNIT] == 2  # per-protocol unit
        assert ARVpnClientField.SERVER not in wg
        assert wg[ARVpnClientField.VPNC_INDEX] == 5  # status key
        assert wg[ARVpnClientField.ENABLED] is True
        assert wg[ARVpnClientField.STATE] is ARVpnState.CONNECTED
        assert wg[ARVpnClientField.DEFAULT_WAN_SUPPORT] is True
        assert wg[ARVpnClientField.DEFAULT_WAN] is False
        assert wg[ARVpnClientField.ALLOWED_IPS] == [IpInterface("0.0.0.0/0")]
        assert ARVpnClientField.STATE_REASON not in wg  # connected, no reason

    def test_openvpn_profile(self) -> None:
        """The OpenVPN profile carries clientlist auth and default WAN."""

        ovpn = fusion.translate(_DATA)[ARVpnProtocol.OPENVPN][6]
        assert ovpn[ARVpnClientField.POSITION] == 1
        assert ovpn[ARVpnClientField.UNIT] == 3
        assert ovpn[ARVpnClientField.USERNAME] == Username("user1")
        assert isinstance(ovpn[ARVpnClientField.USERNAME], Username)
        assert isinstance(ovpn[ARVpnClientField.PASSWORD], Password)
        assert ovpn[ARVpnClientField.REGION] == "region1"
        assert ovpn[ARVpnClientField.STATE] is ARVpnState.CONNECTING
        assert ovpn[ARVpnClientField.DEFAULT_WAN] is True
        assert ovpn[ARVpnClientField.DEFAULT_WAN_SUPPORT] is False
        # OpenVPN keeps no wgc peer config
        assert ARVpnClientField.PRIVATE_KEY not in ovpn

    def test_pptp_profile(self) -> None:
        """PPTP keeps a host server, custom options, error state and reason."""

        pptp = fusion.translate(_DATA)[ARVpnProtocol.PPTP][7]
        assert pptp[ARVpnClientField.SERVER] == "vpn.example.test"
        assert pptp[ARVpnClientField.POSITION] == 2
        assert ARVpnClientField.UNIT not in pptp
        assert pptp[ARVpnClientField.ENABLED] is False
        assert pptp[ARVpnClientField.PPTP_OPTIONS] == "dhcp"
        assert pptp[ARVpnClientField.STATE] is ARVpnState.ERROR
        assert (
            pptp[ARVpnClientField.STATE_REASON]
            is ARWanStopReason.PPP_AUTH_FAIL
        )

    def test_openvpn_error_reason(self) -> None:
        """A failed OpenVPN profile reads the full error of its unit."""

        data = {
            **_DATA,
            "get_vpnc_status": "4&#622&#626",
            "vpn_client3_errno": "6",
        }
        ovpn = fusion.translate(data)[ARVpnProtocol.OPENVPN][6]
        assert ovpn[ARVpnClientField.STATE] is ARVpnState.ERROR
        assert ovpn[ARVpnClientField.STATE_REASON] is ARVpnError.AUTHENTICATION

    def test_skips_empty_rows(self) -> None:
        """Empty clientlist rows are skipped without advancing protocols."""

        data = dict(_DATA)
        data["vpnc_clientlist"] = "<OVPN>OpenVPN>3>u>p>1>6>>>0>0>Web<"
        result = fusion.translate(data)
        assert set(result) == {ARVpnProtocol.OPENVPN}

    def test_skips_nameless_row(self) -> None:
        """A row with an empty name is dropped."""

        data = dict(_DATA)
        data["vpnc_clientlist"] = ">OpenVPN>3>u>p>1>6>>>0>0>Web"
        assert fusion.translate(data) == {}


# Active NordVPN, OpenVPN and an inactive profile of each other kind
_LIMIT_LIST = (
    "N1>NordVPN>5>>>1>5>US<N2>NordVPN>4>>>0>6>US<O1>OpenVPN>1>u>p>1>7>"
    "<S1>Surfshark>3>>>0>8><W1>WireGuard>2>>>0>9>"
)


@pytest.mark.parametrize(
    ("protocol", "maximum", "expected"),
    [
        # One active profile per provider
        (ARVpnProtocol.NORDVPN, None, False),
        (ARVpnProtocol.NORDVPN, 4, False),
        (ARVpnProtocol.SURFSHARK, 4, True),
        # Other protocols can have more
        (ARVpnProtocol.OPENVPN, 3, True),
        (ARVpnProtocol.WIREGUARD, None, True),
        # Two profiles are active already
        (ARVpnProtocol.WIREGUARD, 2, False),
        (ARVpnProtocol.WIREGUARD, 3, True),
    ],
)
def test_can_enable(
    protocol: ARVpnProtocol, maximum: int | None, expected: bool
) -> None:
    """The limits of the web UI apply to one more active profile."""

    rows = _LIMIT_LIST.split("<")
    assert fusion._can_enable(rows, protocol, maximum) is expected


class TestBuildTogglePayload:
    """Tests for build_toggle_payload."""

    def test_enable_over_limit(self) -> None:
        """A second active profile of a provider yields None."""

        assert (
            fusion.build_toggle_payload(
                _LIMIT_LIST, ARVpnProtocol.NORDVPN, 4, True
            )
            is None
        )

    @pytest.mark.parametrize("state", [True, False])
    def test_active_at_limit(self, state: bool) -> None:
        """An active profile is restarted and stopped at the limit."""

        payload = fusion.build_toggle_payload(
            _LIMIT_LIST, ARVpnProtocol.NORDVPN, 5, state, 2
        )
        assert payload is not None
        assert payload[1]["vpnc_unit"] == 0

    def test_disable_over_limit(self) -> None:
        """An inactive profile can be set to stop over the limit."""

        assert (
            fusion.build_toggle_payload(
                _LIMIT_LIST, ARVpnProtocol.NORDVPN, 4, False, 1
            )
            is not None
        )

    def test_skips_leading_empty_row(self) -> None:
        """A leading empty clientlist row is skipped when locating the unit."""

        clientlist = "<Prtn>OpenVPN>4>u>p>0>6>>>0>0>Web"
        services, arguments = fusion.build_toggle_payload(
            clientlist, ARVpnProtocol.OPENVPN, 4, True
        )
        assert arguments["vpnc_unit"] == 0
        assert ">1>6>" in arguments["vpnc_clientlist"]

    def test_missing_unit(self) -> None:
        """A protocol/unit not in the clientlist yields None."""

        assert (
            fusion.build_toggle_payload(
                "A>OpenVPN>1>>>0>2>", ARVpnProtocol.WIREGUARD, 1, True
            )
            is None
        )


def _ctx(
    status: dict[int, tuple[ARVpnState, int | None]] | None = None,
    support: dict[int, bool] | None = None,
    default_wan: int | None = None,
) -> Any:
    """Build a translate context with the given router-global data."""

    return fusion._Context(
        data={},
        pptp_options=[],
        status=status or {},
        support=support or {},
        default_wan=default_wan,
    )


class TestBaseFields:
    """Tests for _base_fields."""

    def test_unit_profile(self) -> None:
        """A numeric server column is the client unit."""

        parts = ["VPN", "OpenVPN", "3", "user", "pass", "1", "9", "eu"]
        fields = fusion._base_fields(parts, 4)
        assert fields[ARVpnClientField.NAME] == "VPN"
        assert fields[ARVpnClientField.PROTOCOL] is ARVpnProtocol.OPENVPN
        assert fields[ARVpnClientField.POSITION] == 4
        assert fields[ARVpnClientField.ENABLED] is True
        assert fields[ARVpnClientField.UNIT] == 3
        assert fields[ARVpnClientField.VPNC_INDEX] == 9
        assert fields[ARVpnClientField.REGION] == "eu"
        assert ARVpnClientField.SERVER not in fields

    def test_server_profile(self) -> None:
        """A host in the server column is the server; blanks are absent."""

        parts = ["P", "PPTP", "vpn.example.test", "", "", "0"]
        fields = fusion._base_fields(parts, 0)
        assert fields[ARVpnClientField.SERVER] == "vpn.example.test"
        assert fields[ARVpnClientField.ENABLED] is False
        assert ARVpnClientField.UNIT not in fields
        assert ARVpnClientField.VPNC_INDEX not in fields
        assert ARVpnClientField.USERNAME not in fields


@pytest.mark.parametrize(
    ("fields", "code", "data", "expected"),
    [
        # OpenVPN reads the full error of its unit, not the folded code
        (
            {
                ARVpnClientField.PROTOCOL: ARVpnProtocol.OPENVPN,
                ARVpnClientField.UNIT: 2,
            },
            2,
            {"vpn_client2_errno": "4"},
            ARVpnError.SSL,
        ),
        (
            {
                ARVpnClientField.PROTOCOL: ARVpnProtocol.OPENVPN,
                ARVpnClientField.UNIT: 2,
            },
            1,
            {"vpn_client2_errno": "3"},
            ARVpnError.UNKNOWN,
        ),
        (
            {
                ARVpnClientField.PROTOCOL: ARVpnProtocol.OPENVPN,
                ARVpnClientField.UNIT: 2,
            },
            1,
            {},
            None,
        ),
        ({ARVpnClientField.PROTOCOL: ARVpnProtocol.OPENVPN}, 1, {}, None),
        (
            {ARVpnClientField.PROTOCOL: ARVpnProtocol.L2TP},
            1,
            {},
            ARWanStopReason.PPP_NO_RESPONSE,
        ),
        ({ARVpnClientField.PROTOCOL: ARVpnProtocol.IPSEC}, None, {}, None),
        ({ARVpnClientField.PROTOCOL: ARVpnProtocol.WIREGUARD}, 0, {}, None),
    ],
)
def test_reason(
    fields: dict[ARVpnClientField, Any],
    code: int | None,
    data: dict[str, Any],
    expected: Any,
) -> None:
    """The failure reason depends on the profile protocol."""

    assert fusion._reason(fields, code, data) is expected


class TestApplyRouting:
    """Tests for _apply_routing."""

    def test_error_with_reason(self) -> None:
        """A failed profile carries its reason; routing flags are set."""

        fields: dict[ARVpnClientField, Any] = {
            ARVpnClientField.PROTOCOL: ARVpnProtocol.PPTP
        }
        ctx = _ctx({5: (ARVpnState.ERROR, 2)}, {5: True}, default_wan=5)
        fusion._apply_routing(fields, 5, ctx)
        assert fields == {
            ARVpnClientField.PROTOCOL: ARVpnProtocol.PPTP,
            ARVpnClientField.STATE: ARVpnState.ERROR,
            ARVpnClientField.STATE_REASON: ARWanStopReason.PPP_AUTH_FAIL,
            ARVpnClientField.DEFAULT_WAN_SUPPORT: True,
            ARVpnClientField.DEFAULT_WAN: True,
        }

    def test_connected_drops_reason(self) -> None:
        """The reason is dropped unless the profile failed."""

        fields: dict[ARVpnClientField, Any] = {}
        fusion._apply_routing(
            fields, 5, _ctx({5: (ARVpnState.CONNECTED, 0)}, default_wan=6)
        )
        assert fields == {
            ARVpnClientField.STATE: ARVpnState.CONNECTED,
            ARVpnClientField.DEFAULT_WAN: False,
        }

    def test_no_data(self) -> None:
        """Without router data nothing is added."""

        fields: dict[ARVpnClientField, Any] = {}
        fusion._apply_routing(fields, 5, _ctx())
        assert fields == {}
