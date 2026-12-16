from dataclasses import dataclass
import json
from pathlib import Path
import re
import shutil

from core.detector import GameInfo

PLUGIN_NAME = "rpgmtools"
PAYLOAD_PATH = Path(__file__).resolve().parent.parent / "payload" / "rpgmtools.js"
HTML_MARKER_START = "<!-- RPGMTOOLS_START -->"
HTML_MARKER_END = "<!-- RPGMTOOLS_END -->"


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


def get_injection_status(game: GameInfo) -> InjectionStatus:
    via_plugins = False
    if game.plugins_js.exists():
        try:
            _, plugins, _ = _parse_plugins_js(game.plugins_js.read_text(encoding="utf-8-sig"))
            via_plugins = any(p.get("name") == PLUGIN_NAME and p.get("status") for p in plugins)
        except Exception:
            via_plugins = PLUGIN_NAME in game.plugins_js.read_text(encoding="utf-8", errors="ignore")

    via_html = False
    if game.index_html.exists():
        html = game.index_html.read_text(encoding="utf-8", errors="ignore")
        via_html = HTML_MARKER_START in html

    plugin_exists = (game.plugins_dir / f"{PLUGIN_NAME}.js").exists()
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


def inject_cheat_plugin(
    game: GameInfo,
    hotkey: str = "F9",
    show_float_button: bool = True,
    mode: str = "auto",  # "auto" | "plugins" | "html"
) -> str:
    if not PAYLOAD_PATH.exists():
        raise FileNotFoundError(f"Payload missing: {PAYLOAD_PATH}")

    game.plugins_dir.mkdir(parents=True, exist_ok=True)
    target_plugin = game.plugins_dir / f"{PLUGIN_NAME}.js"
    shutil.copy2(PAYLOAD_PATH, target_plugin)

    use_html = mode == "html"
    if mode == "auto":
        use_html = not game.plugins_js.exists()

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
                "name": PLUGIN_NAME,
                "status": True,
                "description": "RPGM Tools Universal In-Game Cheat Menu",
                "parameters": {
                    "hotkey": hotkey,
                    "showFloatButton": "true" if show_float_button else "false",
                },
            }
            replaced = False
            for idx, item in enumerate(plugins):
                if item.get("name") == PLUGIN_NAME:
                    plugins[idx] = entry
                    replaced = True
                    break
            if not replaced:
                plugins.append(entry)

            formatted = json.dumps(plugins, indent=4, ensure_ascii=False)
            new_content = f"{prefix}{formatted}{suffix}"
            if not new_content.rstrip().endswith(";"):
                new_content = new_content.rstrip() + ";\n"
            game.plugins_js.write_text(new_content, encoding="utf-8")
            _remove_html_marker(game.index_html)
            return f"Injected via plugins.js (Hotkey: {hotkey})"

    # Fallback: inject directly into index.html
    if not game.index_html.exists():
        raise FileNotFoundError("Neither plugins.js nor index.html could be patched.")

    html = game.index_html.read_text(encoding="utf-8-sig")
    bak_html = game.index_html.with_suffix(".html.rpgmtools.bak")
    if not bak_html.exists():
        bak_html.write_text(html, encoding="utf-8")

    html = _strip_html_block(html)
    cfg_json = json.dumps({"hotkey": hotkey, "showFloatButton": show_float_button})
    snippet = (
        f"{HTML_MARKER_START}\n"
        f"<script>window.__RPGMTOOLS_CONFIG__ = {cfg_json};</script>\n"
        f'<script type="text/javascript" src="js/plugins/{PLUGIN_NAME}.js"></script>\n'
        f"{HTML_MARKER_END}"
    )

    if "</body>" in html.lower():
        html = re.sub(r"</body>", f"{snippet}\n</body>", html, count=1, flags=re.IGNORECASE)
    else:
        html = f"{html}\n{snippet}\n"

    game.index_html.write_text(html, encoding="utf-8")
    return f"Injected via index.html fallback (Hotkey: {hotkey})"


def _strip_html_block(html: str) -> str:
    pattern = re.compile(
        re.escape(HTML_MARKER_START) + r"[\s\S]*?" + re.escape(HTML_MARKER_END) + r"\r?\n?",
        re.MULTILINE,
    )
    return pattern.sub("", html)


def _remove_html_marker(index_html: Path) -> None:
    if not index_html.exists():
        return
    html = index_html.read_text(encoding="utf-8-sig")
    cleaned = _strip_html_block(html)
    if cleaned != html:
        index_html.write_text(cleaned, encoding="utf-8")


def uninstall_cheat_plugin(game: GameInfo) -> str:
    removed_parts: list[str] = []

    if game.plugins_js.exists():
        raw = game.plugins_js.read_text(encoding="utf-8-sig")
        try:
            prefix, plugins, suffix = _parse_plugins_js(raw)
            filtered = [p for p in plugins if p.get("name") != PLUGIN_NAME]
            if len(filtered) != len(plugins):
                formatted = json.dumps(filtered, indent=4, ensure_ascii=False)
                new_content = f"{prefix}{formatted}{suffix}"
                if not new_content.rstrip().endswith(";"):
                    new_content = new_content.rstrip() + ";\n"
                game.plugins_js.write_text(new_content, encoding="utf-8")
                removed_parts.append("plugins.js")
        except Exception:
            pass

    if game.index_html.exists():
        html = game.index_html.read_text(encoding="utf-8-sig")
        cleaned = _strip_html_block(html)
        if cleaned != html:
            game.index_html.write_text(cleaned, encoding="utf-8")
            removed_parts.append("index.html")

    plugin_file = game.plugins_dir / f"{PLUGIN_NAME}.js"
    if plugin_file.exists():
        plugin_file.unlink()
        removed_parts.append(f"{PLUGIN_NAME}.js")

    if not removed_parts:
        return "RPGM Tools was not installed."
    return "Removed RPGM Tools from: " + ", ".join(removed_parts)
