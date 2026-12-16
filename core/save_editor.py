from typing import Any


def get_gold(save_data: dict) -> int:
    return int(save_data.get("party", {}).get("_gold", 0) or 0)


def set_gold(save_data: dict, amount: int) -> None:
    save_data.setdefault("party", {})["_gold"] = max(0, int(amount))


def get_player_pos(save_data: dict) -> tuple[int, int, int]:
    player = save_data.get("player", {})
    return (
        int(player.get("_mapId", 1) or 1),
        int(player.get("_x", 0) or 0),
        int(player.get("_y", 0) or 0),
    )


def set_player_pos(save_data: dict, map_id: int, x: int, y: int) -> None:
    player = save_data.setdefault("player", {})
    player["_mapId"] = int(map_id)
    player["_x"] = int(x)
    player["_y"] = int(y)
    if "_newMapId" in player:
        player["_newMapId"] = int(map_id)
        player["_newX"] = int(x)
        player["_newY"] = int(y)


def get_actor_list(save_data: dict) -> list[tuple[int, dict]]:
    actors_obj = save_data.get("actors", {})
    raw_list = actors_obj.get("_data", [])
    if not isinstance(raw_list, list):
        return []
    result: list[tuple[int, dict]] = []
    for idx, entry in enumerate(raw_list):
        if isinstance(entry, dict) and entry.get("_actorId") is not None:
            result.append((int(entry["_actorId"]), entry))
        elif isinstance(entry, dict) and idx > 0 and "_level" in entry:
            result.append((idx, entry))
    return result


def get_inventory(save_data: dict, category: str) -> dict[int, int]:
    key = {"items": "_items", "weapons": "_weapons", "armors": "_armors"}[category]
    raw = save_data.get("party", {}).get(key, {})
    if not isinstance(raw, dict):
        return {}
    out: dict[int, int] = {}
    for k, v in raw.items():
        if str(k).startswith("@"):
            continue
        try:
            out[int(k)] = int(v)
        except (TypeError, ValueError):
            continue
    return out


def set_inventory_item(save_data: dict, category: str, item_id: int, count: int) -> None:
    key = {"items": "_items", "weapons": "_weapons", "armors": "_armors"}[category]
    party = save_data.setdefault("party", {})
    bag = party.setdefault(key, {})
    if count <= 0:
        bag.pop(str(item_id), None)
    else:
        bag[str(item_id)] = int(count)


def _ensure_list_index(lst: list, idx: int, default: Any = None) -> None:
    while len(lst) <= idx:
        lst.append(default)


def get_switch(save_data: dict, switch_id: int) -> bool:
    data = save_data.get("switches", {}).get("_data", [])
    if isinstance(data, list) and 0 <= switch_id < len(data):
        return bool(data[switch_id])
    return False


def set_switch(save_data: dict, switch_id: int, value: bool) -> None:
    switches = save_data.setdefault("switches", {})
    data = switches.setdefault("_data", [None])
    if isinstance(data, list):
        _ensure_list_index(data, switch_id, None)
        data[switch_id] = bool(value)


def get_variable(save_data: dict, var_id: int) -> Any:
    data = save_data.get("variables", {}).get("_data", [])
    if isinstance(data, list) and 0 <= var_id < len(data):
        v = data[var_id]
        return 0 if v is None else v
    return 0


def set_variable(save_data: dict, var_id: int, value: Any) -> None:
    variables = save_data.setdefault("variables", {})
    data = variables.setdefault("_data", [None])
    if isinstance(data, list):
        _ensure_list_index(data, var_id, None)
        data[var_id] = value
