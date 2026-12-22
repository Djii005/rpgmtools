import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest

from core.detector import detect_game, list_save_files
from core.game_data import load_database
from core.injector import (
    get_ctrlskip_status,
    get_injection_status,
    inject_cheat_plugin,
    inject_ctrlskip_plugin,
    uninstall_cheat_plugin,
    uninstall_ctrlskip_plugin,
)
from core.save_codec import compress_to_base64, decompress_from_base64, load_save_file, save_save_file
from core.save_editor import (
    get_gold,
    get_inventory,
    get_player_pos,
    get_switch,
    get_variable,
    set_gold,
    set_inventory_item,
    set_player_pos,
    set_switch,
    set_variable,
)


def _make_fake_game(base: Path, engine: str) -> Path:
    content = base / "www" if engine == "MV" else base
    (content / "data").mkdir(parents=True)
    (content / "js" / "plugins").mkdir(parents=True)
    (content / "save").mkdir(parents=True)

    core_js = "rpg_core.js" if engine == "MV" else "rmmz_core.js"
    (content / "js" / core_js).write_text("// core", encoding="utf-8")
    (content / "js" / "plugins.js").write_text("var $plugins = [];\n", encoding="utf-8")
    (content / "index.html").write_text("<html><body></body></html>", encoding="utf-8")
    (content / "data" / "System.json").write_text(
        json.dumps({"gameTitle": f"Test {engine}", "switches": [None, "BossDead"], "variables": [None, "Score"]}),
        encoding="utf-8",
    )
    (content / "data" / "Items.json").write_text(
        json.dumps([None, {"id": 1, "name": "Potion"}]),
        encoding="utf-8",
    )
    return base


def test_lzstring_roundtrip_ascii_and_unicode():
    sample = '{"party":{"_gold":12345},"name":"勇者Hero★"}'
    encoded = compress_to_base64(sample)
    assert decompress_from_base64(encoded) == sample


def test_save_codec_mv_and_mz(tmp_path: Path):
    payload = {"party": {"_gold": 500, "_items": {"1": 3}}, "switches": {"_data": [None, True]}}

    mv_path = tmp_path / "file1.rpgsave"
    save_save_file(mv_path, payload, format_hint="MV")
    loaded_mv, fmt_mv = load_save_file(mv_path)
    assert fmt_mv == "MV"
    assert loaded_mv == payload

    # Modifying again creates .bak
    payload["party"]["_gold"] = 9999
    bak = save_save_file(mv_path, payload, format_hint="MV", create_backup=True)
    assert bak is not None and bak.exists()

    mz_path = tmp_path / "file1.rmmzsave"
    save_save_file(mz_path, payload, format_hint="MZ")
    loaded_mz, fmt_mz = load_save_file(mz_path)
    assert fmt_mz == "MZ"
    assert loaded_mz == payload

    # Standard RPG Maker MZ NW.js save: level-1 deflate bytes Latin1->UTF8
    mz_utf8_path = tmp_path / "file_nwjs.rmmzsave"
    payload_unicode = {"party": {"_gold": 987654, "_items": {str(i): i for i in range(1, 40)}}, "name": "勇者★"}
    save_save_file(mz_utf8_path, payload_unicode, format_hint="MZ_UTF8")
    loaded_mz_utf8, fmt_mz_utf8 = load_save_file(mz_utf8_path)
    assert fmt_mz_utf8 == "MZ_UTF8"
    assert loaded_mz_utf8 == payload_unicode


def test_detector_and_database(tmp_path: Path):
    mv_root = _make_fake_game(tmp_path / "mv_game", "MV")
    mz_root = _make_fake_game(tmp_path / "mz_game", "MZ")

    mv_info = detect_game(mv_root)
    assert mv_info.engine == "MV"
    assert mv_info.title == "Test MV"
    assert mv_info.content_dir == mv_root / "www"

    mz_info = detect_game(mz_root)
    assert mz_info.engine == "MZ"
    assert mz_info.title == "Test MZ"
    assert mz_info.content_dir == mz_root

    db = load_database(mz_info.data_dir)
    assert db.items[1] == "Potion"
    assert db.switches[1] == "BossDead"
    assert db.variables[1] == "Score"

    with pytest.raises(ValueError):
        detect_game(tmp_path)


def test_detector_skips_nwjs_helper_executables(tmp_path: Path):
    mz_root = _make_fake_game(tmp_path / "mz_exe", "MZ")
    (mz_root / "notification_helper.exe").write_bytes(b"helper" * 100)
    (mz_root / "crashpad_handler.exe").write_bytes(b"crash" * 100)
    (mz_root / "SuperRPG.exe").write_bytes(b"game" * 500)

    info = detect_game(mz_root)
    assert info.executable is not None
    assert info.executable.name == "SuperRPG.exe"


def test_injector_plugins_and_html_fallback(tmp_path: Path):
    mz_root = _make_fake_game(tmp_path / "mz_inj", "MZ")
    game = detect_game(mz_root)

    assert not get_injection_status(game).is_installed
    inject_cheat_plugin(game, hotkey="F8", mode="plugins")
    st = get_injection_status(game)
    assert st.is_installed and st.via_plugins_js and st.plugin_file_exists

    # Idempotent update
    inject_cheat_plugin(game, hotkey="F10", mode="plugins")
    plugins_txt = game.plugins_js.read_text(encoding="utf-8")
    assert plugins_txt.count('"rpgmtools"') == 1
    assert '"F10"' in plugins_txt

    uninstall_cheat_plugin(game)
    assert not get_injection_status(game).is_installed

    # HTML fallback mode
    inject_cheat_plugin(game, hotkey="Home", mode="html")
    st_html = get_injection_status(game)
    assert st_html.is_installed and st_html.via_index_html
    assert "rpgmtools.js" in game.index_html.read_text(encoding="utf-8")

    uninstall_cheat_plugin(game)
    assert not get_injection_status(game).is_installed


def test_ctrlskip_injector_isolated_from_cheat_plugin(tmp_path: Path):
    mz_root = _make_fake_game(tmp_path / "mz_ctrlskip", "MZ")
    game = detect_game(mz_root)

    inject_cheat_plugin(game, hotkey="F9", mode="plugins")
    inject_ctrlskip_plugin(game, mode="plugins")
    assert get_injection_status(game).is_installed
    assert get_ctrlskip_status(game).is_installed
    assert (game.plugins_dir / "ctrlskip.js").exists()

    # Re-injecting stays idempotent
    inject_ctrlskip_plugin(game, mode="plugins")
    plugins_txt = game.plugins_js.read_text(encoding="utf-8")
    assert plugins_txt.count('"ctrlskip"') == 1
    assert plugins_txt.count('"rpgmtools"') == 1

    uninstall_ctrlskip_plugin(game)
    assert not get_ctrlskip_status(game).is_installed
    assert get_injection_status(game).is_installed

    # HTML fallback mode works without touching cheat plugin HTML/plugins.js
    inject_ctrlskip_plugin(game, mode="html")
    assert get_ctrlskip_status(game).via_index_html
    html = game.index_html.read_text(encoding="utf-8")
    assert "ctrlskip.js" in html
    assert "__RPGMTOOLS_CONFIG__" not in html

    uninstall_ctrlskip_plugin(game)
    assert not get_ctrlskip_status(game).is_installed
    assert get_injection_status(game).is_installed


def test_save_editor_mutations(tmp_path: Path):
    data: dict = {}
    set_gold(data, 7777)
    assert get_gold(data) == 7777

    set_player_pos(data, 5, 12, 34)
    assert get_player_pos(data) == (5, 12, 34)

    set_inventory_item(data, "items", 3, 25)
    assert get_inventory(data, "items")[3] == 25
    set_inventory_item(data, "items", 3, 0)
    assert 3 not in get_inventory(data, "items")

    set_switch(data, 12, True)
    assert get_switch(data, 12) is True

    set_variable(data, 7, 42)
    assert get_variable(data, 7) == 42

    # Save list ignores config/global
    mz_root = _make_fake_game(tmp_path / "mz_saves", "MZ")
    game = detect_game(mz_root)
    save_save_file(game.save_dir / "config.rmmzsave", {}, "MZ")
    save_save_file(game.save_dir / "file1.rmmzsave", data, "MZ")
    saves = list_save_files(game)
    assert [p.name for p in saves] == ["file1.rmmzsave"]
