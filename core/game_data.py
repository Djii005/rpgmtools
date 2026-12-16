from dataclasses import dataclass, field
import json
from pathlib import Path


@dataclass
class GameDatabase:
    actors: dict[int, str] = field(default_factory=dict)
    items: dict[int, str] = field(default_factory=dict)
    weapons: dict[int, str] = field(default_factory=dict)
    armors: dict[int, str] = field(default_factory=dict)
    skills: dict[int, str] = field(default_factory=dict)
    maps: dict[int, str] = field(default_factory=dict)
    common_events: dict[int, str] = field(default_factory=dict)
    switches: list[str] = field(default_factory=list)
    variables: list[str] = field(default_factory=list)
    currency_unit: str = "G"


def _load_json(path: Path) -> list | dict | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return None


def _extract_id_name_map(entries: list | dict | None) -> dict[int, str]:
    out: dict[int, str] = {}
    if not isinstance(entries, list):
        return out
    for entry in entries:
        if isinstance(entry, dict) and entry.get("id") is not None:
            name = entry.get("name") or ""
            if name:
                out[int(entry["id"])] = str(name)
    return out


def load_database(data_dir: Path) -> GameDatabase:
    db = GameDatabase()
    db.actors = _extract_id_name_map(_load_json(data_dir / "Actors.json"))
    db.items = _extract_id_name_map(_load_json(data_dir / "Items.json"))
    db.weapons = _extract_id_name_map(_load_json(data_dir / "Weapons.json"))
    db.armors = _extract_id_name_map(_load_json(data_dir / "Armors.json"))
    db.skills = _extract_id_name_map(_load_json(data_dir / "Skills.json"))
    db.maps = _extract_id_name_map(_load_json(data_dir / "MapInfos.json"))
    db.common_events = _extract_id_name_map(_load_json(data_dir / "CommonEvents.json"))

    system = _load_json(data_dir / "System.json")
    if isinstance(system, dict):
        db.switches = [str(s or "") for s in (system.get("switches") or [])]
        db.variables = [str(v or "") for v in (system.get("variables") or [])]
        db.currency_unit = str(system.get("currencyUnit") or "G")

    return db
