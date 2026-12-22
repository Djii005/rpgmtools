from dataclasses import dataclass
import json
from pathlib import Path
import re
import shutil

from core.detector import GameInfo

PAYLOAD_DIR = Path(__file__).resolve().parent.parent / "payload"

PLUGIN_NAME = "rpgmtools"
PAYLOAD_PATH = PAYLOAD_DIR / "rpgmtools.js"
HTML_MARKER_START = "<!-- RPGMTOOLS_START -->"
HTML_MARKER_END = "<!-- RPGMTOOLS_END -->"

CTRLSKIP_PLUGIN_NAME = "ctrlskip"
CTRLSKIP_PAYLOAD_PATH = PAYLOAD_DIR / "ctrlskip.js"
CTRLSKIP_HTML_MARKER_START = "<!-- RPGMTOOLS_CTRLSKIP_START -->"
CTRLSKIP_HTML_MARKER_END = "<!-- RPGMTOOLS_CTRLSKIP_END -->"


@dataclass
class InjectionStatus:
    via_plugins_js: bool
    via_index_html: bool
    plugin_file_exists: bool
    has_backup: bool

    @property
    def is_installed(self) -> bool:
        return self.via_plugins_js or self.via_index_html


def _parse_plugins_js(content: str) -> tuple[str, list[dict], str]:
    match = re.search(r"var\s+\$plugins\s*=\s*(\[[\s\S]*\])\s*;?", content)
    if not match:
        raise ValueError("Could not parse $plugins array in plugins.js")
    prefix = content[: match.start(1)]
    suffix = content[match.end(1) :]
    plugins = json.loads(match.group(1))
    if not isinstance(plugins, list):
        raise ValueError("$plugins is not a JSON list")
    return prefix, plugins, suffix


def _write_plugins_js(path: Path, prefix: str, plugins: list[dict], suffix: str) -> None:
    formatted = json.dumps(plugins, indent=4, ensure_ascii=False)
    new_content = f"{prefix}{formatted}{suffix}"
    if not new_content.rstrip().endswith(";"):
        new_content = new_content.rstrip() + ";\n"
    path.write_text(new_content, encoding="utf-8")


def _strip_html_block(html: str, marker_start: str, marker_end: str) -> str:
    pattern = re.compile(
        re.escape(marker_start) + r"[\s\S]*?" + re.escape(marker_end) + r"\r?\n?",
        re.MULTILINE,
    )
    return pattern.sub("", html)


def _remove_html_marker(index_html: Path, marker_start: str, marker_end: str) -> None:
    if not index_html.exists():
        return
    html = index_html.read_text(encoding="utf-8-sig")
    cleaned = _strip_html_block(html, marker_start, marker_end)
    if cleaned != html:
        index_html.write_text(cleaned, encoding="utf-8")


def _get_plugin_status(game: GameInfo, plugin_name: str, html_marker_start: str) -> InjectionStatus:
    via_plugins = False
    if game.plugins_js.exists():
        raw = game.plugins_js.read_text(encoding="utf-8-sig", errors="ignore")
        try:
            _, plugins, _ = _parse_plugins_js(raw)
            via_plugins = any(p.get("name") == plugin_name and p.get("status") for p in plugins)
        except Exception:
            via_plugins = plugin_name in raw

    via_html = False
    if game.index_html.exists():
        html = game.index_html.read_text(encoding="utf-8", errors="ignore")
        via_html = html_marker_start in html

    plugin_exists = (game.plugins_dir / f"{plugin_name}.js").exists()
    has_backup = (
        game.plugins_js.with_suffix(".js.rpgmtools.bak").exists()
        or game.index_html.with_suffix(".html.rpgmtools.bak").exists()
    )

    return InjectionStatus(
        via_plugins_js=via_plugins,
        via_index_html=via_html,
        plugin_file_exists=plugin_exists,
        has_backup=has_backup,
    )


def _inject_plugin(
    game: GameInfo,
    plugin_name: str,
    payload_path: Path,
    description: str,
    parameters: dict[str, str],
    html_marker_start: str,
    html_marker_end: str,
    config_global: str | None = None,
    config_payload: dict | None = None,
    mode: str = "auto",
    detail: str = "",
) -> str:
    if not payload_path.exists():
        raise FileNotFoundError(f"Payload missing: {payload_path}")

    game.plugins_dir.mkdir(parents=True, exist_ok=True)
    target_plugin = game.plugins_dir / f"{plugin_name}.js"
    shutil.copy2(payload_path, target_plugin)

    use_html = mode == "html"
    if mode == "auto":
        use_html = not game.plugins_js.exists()

    suffix_info = f" ({detail})" if detail else ""

    if not use_html:
        raw = game.plugins_js.read_text(encoding="utf-8-sig")
        bak = game.plugins_js.with_suffix(".js.rpgmtools.bak")
        if not bak.exists():
            bak.write_text(raw, encoding="utf-8")

        try:
            prefix, plugins, suffix = _parse_plugins_js(raw)
        except ValueError:
            if mode == "plugins":
                raise
            use_html = True
        else:
            entry = {
                "name": plugin_name,
                "status": True,
                "description": description,
                "parameters": parameters,
            }
            for idx, item in enumerate(plugins):
                if item.get("name") == plugin_name:
                    plugins[idx] = entry
                    break
            else:
                plugins.append(entry)

            _write_plugins_js(game.plugins_js, prefix, plugins, suffix)
            _remove_html_marker(game.index_html, html_marker_start, html_marker_end)
            return f"Injected {plugin_name} via plugins.js{suffix_info}"

    if not game.index_html.exists():
        raise FileNotFoundError("Neither plugins.js nor index.html could be patched.")

    html = game.index_html.read_text(encoding="utf-8-sig")
    bak_html = game.index_html.with_suffix(".html.rpgmtools.bak")
    if not bak_html.exists():
        bak_html.write_text(html, encoding="utf-8")

    html = _strip_html_block(html, html_marker_start, html_marker_end)
    lines = [html_marker_start]
    if config_global and config_payload is not None:
        cfg_json = json.dumps(config_payload)
        lines.append(f"<script>window.{config_global} = {cfg_json};</script>")
    lines.append(f'<script type="text/javascript" src="js/plugins/{plugin_name}.js"></script>')
    lines.append(html_marker_end)
    snippet = "\n".join(lines)

    if "</body>" in html.lower():
        html = re.sub(r"</body>", f"{snippet}\n</body>", html, count=1, flags=re.IGNORECASE)
    else:
        html = f"{html}\n{snippet}\n"

    game.index_html.write_text(html, encoding="utf-8")
    return f"Injected {plugin_name} via index.html fallback{suffix_info}"


def _uninstall_plugin(
    game: GameInfo,
    plugin_name: str,
    label: str,
    html_marker_start: str,
    html_marker_end: str,
) -> str:
    removed_parts: list[str] = []

    if game.plugins_js.exists():
        raw = game.plugins_js.read_text(encoding="utf-8-sig")
        try:
            prefix, plugins, suffix = _parse_plugins_js(raw)
            filtered = [p for p in plugins if p.get("name") != plugin_name]
            if len(filtered) != len(plugins):
                _write_plugins_js(game.plugins_js, prefix, filtered, suffix)
                removed_parts.append("plugins.js")
        except Exception:
            pass

    if game.index_html.exists():
        html = game.index_html.read_text(encoding="utf-8-sig")
        cleaned = _strip_html_block(html, html_marker_start, html_marker_end)
        if cleaned != html:
            game.index_html.write_text(cleaned, encoding="utf-8")
            removed_parts.append("index.html")

    plugin_file = game.plugins_dir / f"{plugin_name}.js"
    if plugin_file.exists():
        plugin_file.unlink()
        removed_parts.append(f"{plugin_name}.js")

    if not removed_parts:
        return f"{label} was not installed."
    return f"Removed {label} from: " + ", ".join(removed_parts)


def get_injection_status(game: GameInfo) -> InjectionStatus:
    return _get_plugin_status(game, PLUGIN_NAME, HTML_MARKER_START)


def inject_cheat_plugin(
    game: GameInfo,
    hotkey: str = "F9",
    show_float_button: bool = True,
    mode: str = "auto",  # "auto" | "plugins" | "html"
) -> str:
    return _inject_plugin(
        game=game,
        plugin_name=PLUGIN_NAME,
        payload_path=PAYLOAD_PATH,
        description="RPGM Tools Universal In-Game Cheat Menu",
        parameters={
            "hotkey": hotkey,
            "showFloatButton": "true" if show_float_button else "false",
        },
        html_marker_start=HTML_MARKER_START,
        html_marker_end=HTML_MARKER_END,
        config_global="__RPGMTOOLS_CONFIG__",
        config_payload={"hotkey": hotkey, "showFloatButton": show_float_button},
        mode=mode,
        detail=f"Hotkey: {hotkey}",
    )


def uninstall_cheat_plugin(game: GameInfo) -> str:
    return _uninstall_plugin(game, PLUGIN_NAME, "RPGM Tools", HTML_MARKER_START, HTML_MARKER_END)


def get_ctrlskip_status(game: GameInfo) -> InjectionStatus:
    return _get_plugin_status(game, CTRLSKIP_PLUGIN_NAME, CTRLSKIP_HTML_MARKER_START)


def inject_ctrlskip_plugin(game: GameInfo, mode: str = "auto") -> str:
    return _inject_plugin(
        game=game,
        plugin_name=CTRLSKIP_PLUGIN_NAME,
        payload_path=CTRLSKIP_PAYLOAD_PATH,
        description="RPGM Tools Ctrl Dialogue Skip",
        parameters={},
        html_marker_start=CTRLSKIP_HTML_MARKER_START,
        html_marker_end=CTRLSKIP_HTML_MARKER_END,
        mode=mode,
        detail="Hold Ctrl to skip dialogue",
    )


def uninstall_ctrlskip_plugin(game: GameInfo) -> str:
    return _uninstall_plugin(
        game,
        CTRLSKIP_PLUGIN_NAME,
        "Ctrl Dialogue Skip",
        CTRLSKIP_HTML_MARKER_START,
        CTRLSKIP_HTML_MARKER_END,
    )
