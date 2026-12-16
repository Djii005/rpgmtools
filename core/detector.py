from dataclasses import dataclass
import json
from pathlib import Path


@dataclass
class GameInfo:
    root_dir: Path
    engine: str  # "MV" or "MZ"
    content_dir: Path  # root/www for MV, root for MZ
    data_dir: Path
    js_dir: Path
    plugins_dir: Path
    plugins_js: Path
    index_html: Path
    save_dir: Path
    title: str
    executable: Path | None
    has_encrypted_files: bool


def _read_game_title(data_dir: Path) -> str:
    sys_file = data_dir / "System.json"
    if not sys_file.exists():
        return "Unknown RPG Maker Game"
    try:
        data = json.loads(sys_file.read_text(encoding="utf-8"))
        return data.get("gameTitle") or "Untitled Game"
    except Exception:
        return "Unknown RPG Maker Game"


_IGNORED_EXE_TOKENS = (
    "unins",
    "crash",
    "notification_helper",
    "crashpad",
    "nacl",
    "payload",
    "minidump",
    "chromedriver",
    "dxsetup",
    "dxwebsetup",
    "vcredist",
    "vc_redist",
    "dotnet",
)


def _find_executable(root_dir: Path) -> Path | None:
    search_dirs = [root_dir]
    if root_dir.parent != root_dir and (root_dir.parent / "package.json").exists():
        search_dirs.append(root_dir.parent)

    for folder in search_dirs:
        for candidate in ("Game.exe", "nw.exe"):
            exe = folder / candidate
            if exe.exists():
                return exe

        candidates = [
            exe
            for exe in folder.glob("*.exe")
            if not any(tok in exe.name.lower() for tok in _IGNORED_EXE_TOKENS)
        ]
        if candidates:
            # Prefer largest executable (game binary vs small helper tools)
            return max(candidates, key=lambda p: p.stat().st_size)
    return None


def _detect_content_dir(root_dir: Path) -> Path | None:
    # User may pick either the game root or the www/ subfolder directly
    if (root_dir / "www" / "data").is_dir() and (root_dir / "www" / "js").is_dir():
        return root_dir / "www"
    if (root_dir / "data").is_dir() and (root_dir / "js").is_dir():
        return root_dir
    return None


def _detect_engine(content_dir: Path) -> str:
    js_dir = content_dir / "js"
    if (js_dir / "rmmz_core.js").exists() or (js_dir / "libs" / "pako.min.js").exists():
        return "MZ"
    if (js_dir / "rpg_core.js").exists() or (js_dir / "libs" / "lz-string.js").exists():
        return "MV"
    # Check index.html if core script names were customized
    index_html = content_dir / "index.html"
    if index_html.exists():
        html = index_html.read_text(encoding="utf-8", errors="ignore")
        if "rmmz_" in html:
            return "MZ"
        if "rpg_" in html:
            return "MV"
    return "MZ" if content_dir.name.lower() != "www" else "MV"


def detect_game(selected_path: str | Path) -> GameInfo:
    path = Path(selected_path).resolve()
    if not path.is_dir():
        raise ValueError(f"Directory does not exist: {path}")

    content_dir = _detect_content_dir(path)
    if content_dir is None:
        raise ValueError(
            "Not a valid RPG Maker MV/MZ folder (could not find data/ and js/ directories). "
            "If the game is packed into a single executable (Enigma Virtual Box), unpack it first."
        )

    root_dir = content_dir.parent if content_dir.name.lower() == "www" else content_dir
    engine = _detect_engine(content_dir)

    data_dir = content_dir / "data"
    js_dir = content_dir / "js"
    plugins_dir = js_dir / "plugins"
    plugins_js = js_dir / "plugins.js"
    index_html = content_dir / "index.html"
    save_dir = content_dir / "save"

    has_encrypted = any(content_dir.rglob("*.rpgmvp")) or any(content_dir.rglob("*.rpgmvo")) or any(
        content_dir.rglob("*.png_")
    )

    return GameInfo(
        root_dir=root_dir,
        engine=engine,
        content_dir=content_dir,
        data_dir=data_dir,
        js_dir=js_dir,
        plugins_dir=plugins_dir,
        plugins_js=plugins_js,
        index_html=index_html,
        save_dir=save_dir,
        title=_read_game_title(data_dir),
        executable=_find_executable(root_dir),
        has_encrypted_files=has_encrypted,
    )


def list_save_files(game: GameInfo) -> list[Path]:
    if not game.save_dir.is_dir():
        return []
    pattern = "*.rmmzsave" if game.engine == "MZ" else "*.rpgsave"
    saves = [
        p
        for p in game.save_dir.glob(pattern)
        if p.stem.lower() not in ("config", "global") and not p.name.endswith(".bak")
    ]
    # Also include the other extension if present
    other_pattern = "*.rpgsave" if game.engine == "MZ" else "*.rmmzsave"
    for p in game.save_dir.glob(other_pattern):
        if p.stem.lower() not in ("config", "global") and not p.name.endswith(".bak"):
            saves.append(p)
    return sorted(saves, key=lambda p: p.name.lower())
