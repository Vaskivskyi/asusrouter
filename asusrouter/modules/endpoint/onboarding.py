"""Onboarding endpoint module."""

from __future__ import annotations

from typing import Any

from asusrouter.modules.aimesh import AiMeshDevice
from asusrouter.modules.data import AsusData
from asusrouter.tools.converters import safe_bool, safe_int, safe_return
from asusrouter.tools.readers import read_js_variables as read

__all__ = ["read"]

CONNECTION_TYPE = {
    "2G": 1,
    "5G": 2,
    "5G1": 3,
    "5G2": 3,
    "6G": 4,
}


CONST_AP = {
    "2g": "2ghz",
    "5g": "5ghz",
    "5g1": "5ghz2",
    "6g": "6ghz",
    "dwb": "dwb",
}

CONST_FREQ = [
    "2g",
    "5g",
    "6g",
]


def process(data: dict[str, Any]) -> dict[AsusData, Any]:
    """Process the onboarding data."""

    state: dict[AsusData, Any] = {}

    # AiMesh nodes state
    state[AsusData.AIMESH] = {
        node.mac: node
        for device in data.get("get_cfg_clientlist", [[]])[0]
        for node in [process_aimesh_node(device)]
    }

    # Client list
    clients: dict[str, dict[str, Any]] = {}
    client_list = data.get("get_allclientlist", [{}])[0]
    depth = _node_depth(client_list)
    for node in client_list:
        for connection in client_list[node]:
            convert = process_connection(connection)
            for mac in client_list[node][connection]:
                description = {
                    "connection_type": convert.get("connection_type"),
                    "guest": convert.get("guest"),
                    "ip": safe_return(
                        client_list[node][connection][mac].get("ip", None)
                    ),
                    "mac": mac,
                    "node": node,
                    "online": True,
                    "rssi": client_list[node][connection][mac].get(
                        "rssi", None
                    ),
                }
                # A client can be listed under more than one unit.
                # Keep the entry that says where it really is
                existing = clients.get(mac)
                if existing is not None and _rank(description, depth) < _rank(
                    existing, depth
                ):
                    continue
                clients[mac] = description

    state[AsusData.CLIENTS] = clients

    return state


def _node_depth(client_list: dict[str, Any]) -> dict[str, int]:
    """Get how far down the wired AiMesh tree each unit is.

    A unit on a cable is listed among the wired clients (`wired_mac`)
    of the unit it hangs off, which gives each wired unit its parent.
    The router and units with no wired parent are at 0.
    """

    units = {str(node).upper() for node in client_list}
    parent: dict[str, str] = {}
    for node, connections in client_list.items():
        if not isinstance(connections, dict):
            continue
        wired = connections.get("wired_mac")
        if not isinstance(wired, dict):
            continue
        for mac in wired:
            unit = str(mac).upper()
            if unit in units and unit != str(node).upper():
                parent[unit] = str(node).upper()

    depth: dict[str, int] = {}
    for unit in units:
        level, current, seen = 0, unit, {unit}
        while current in parent and parent[current] not in seen:
            current = parent[current]
            seen.add(current)
            level += 1
        depth[unit] = level
    return depth


def _rank(
    description: dict[str, Any], depth: dict[str, int]
) -> tuple[bool, int]:
    """Rank an entry for a client listed under more than one unit.

    The router also lists the clients of the units it feeds over a cable
    as its own wired clients. So a Wi-Fi entry beats a wired one, and of
    two wired entries the one on the unit further down the tree wins.
    """

    if description.get("connection_type"):
        return (True, 0)
    return (False, depth.get(str(description.get("node")).upper(), 0))


def process_aimesh_node(data: dict[str, Any]) -> AiMeshDevice:
    """Process AiMesh node data."""

    # Get the list of WLAN APs
    ap = {}
    for el, value in CONST_AP.items():
        if f"ap{el}" in data and data[f"ap{el}"] != "":
            ap[value] = data[f"ap{el}"]

    # Get the parent data
    parent = {}
    for el in CONST_FREQ:
        if f"pap{el}" in data and data[f"pap{el}"] != "":
            parent["connection"] = CONST_AP[el]
            parent["mac"] = data[f"pap{el}"]
            parent["rssi"] = safe_return(data.get(f"rssi{el}"))
            parent["ssid"] = safe_return(data.get(f"pap{el}_ssid"))

            # Stop the loop since we found the parent
            break

    level = safe_int(data.get("level", "0"))
    node_type = "router" if level == 0 else "node"

    return AiMeshDevice(
        status=safe_bool(data.get("online", 0)) or False,
        alias=data.get("alias"),
        model=data.get("ui_model_name", data.get("model_name")),
        product_id=data.get("product_id"),
        ip=data.get("ip"),
        fw=data.get("fwver"),
        fw_new=safe_return(data.get("newfwver")),
        mac=data.get("mac"),
        ap=ap,
        parent=parent,
        type=node_type,
        level=level,
        config=data.get("config"),
    )


def process_connection(data: str) -> dict[str, int]:
    """Process connection data."""

    # Check that the data is not empty
    if not isinstance(data, str) or data == "":
        return {}

    if data == "wired_mac":
        return {"connection_type": 0, "guest": 0}

    temp = data.split("_")
    return {
        "connection_type": CONNECTION_TYPE.get(temp[0]) or 0,
        "guest": safe_int(temp[1], 0) if len(temp) > 1 else 0,
    }
