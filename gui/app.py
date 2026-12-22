import json
import os
import subprocess
import sys
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk

from core.detector import GameInfo, detect_game, list_save_files
from core.game_data import GameDatabase, load_database
from core.injector import (
    get_ctrlskip_status,
    get_injection_status,
    inject_cheat_plugin,
    inject_ctrlskip_plugin,
    uninstall_cheat_plugin,
    uninstall_ctrlskip_plugin,
)
from core.save_codec import load_save_file, save_save_file
from core.save_editor import (
    get_actor_list,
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

CONFIG_PATH = Path.home() / ".rpgmtools.json"


class _HoverTooltip:
    def __init__(self, widget: tk.Widget, text: str) -> None:
        self._widget = widget
        self._text = text
        self._tip: tk.Toplevel | None = None
        widget.bind("<Enter>", self._show, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")
        widget.bind("<Destroy>", self._hide, add="+")

    def _show(self, _event: tk.Event | None = None) -> None:
        if self._tip is not None:
            return
        tip = tk.Toplevel(self._widget)
        tip.wm_overrideredirect(True)
        tip.wm_attributes("-topmost", True)
        tip.configure(bg="#18181b", highlightthickness=1, highlightbackground="#3f3f46")

        label = tk.Label(
            tip,
            text=self._text,
            justify="left",
            bg="#18181b",
            fg="#e4e4e7",
            font=("Segoe UI", 10),
            padx=12,
            pady=10,
        )
        label.pack()

        tip.update_idletasks()
        x = self._widget.winfo_rootx() + self._widget.winfo_width() + 8
        y = self._widget.winfo_rooty()
        sw = tip.winfo_screenwidth()
        sh = tip.winfo_screenheight()
        tw = tip.winfo_reqwidth()
        th = tip.winfo_reqheight()
        if x + tw > sw - 12:
            x = max(12, self._widget.winfo_rootx() - tw - 8)
        if y + th > sh - 12:
            y = max(12, sh - th - 12)
        tip.wm_geometry(f"+{x}+{y}")
        self._tip = tip

    def _hide(self, _event: tk.Event | None = None) -> None:
        if self._tip is not None:
            tip = self._tip
            self._tip = None
            try:
                tip.destroy()
            except tk.TclError:
                pass


class RpgmToolsApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("RPGM Tools — Universal RPG Maker MV & MZ Toolkit")
        self.geometry("1040x700")
        self.minsize(900, 620)

        self.game: GameInfo | None = None
        self.db: GameDatabase = GameDatabase()
        self.current_save_path: Path | None = None
        self.save_data: dict | None = None
        self.save_format: str = "MV"
        self.recent_games: list[str] = self._load_recent()

        self._build_layout()
        if self.recent_games:
            last = Path(self.recent_games[0])
            if last.is_dir():
                try:
                    self._load_game(last)
                except Exception:
                    pass

    def _load_recent(self) -> list[str]:
        if not CONFIG_PATH.exists():
            return []
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            return [p for p in data.get("recent", []) if isinstance(p, str)]
        except Exception:
            return []

    def _save_recent(self, path: str) -> None:
        items = [path] + [p for p in self.recent_games if p != path]
        self.recent_games = items[:8]
        try:
            CONFIG_PATH.write_text(json.dumps({"recent": self.recent_games}, indent=2), encoding="utf-8")
        except Exception:
            pass
        if hasattr(self, "recent_menu"):
            self.recent_menu.configure(values=self.recent_games or ["(No recent games)"])

    def _build_layout(self) -> None:
        # Top bar: game selector
        top = ctk.CTkFrame(self, corner_radius=8)
        top.pack(fill="x", padx=12, pady=(12, 6))

        ctk.CTkLabel(top, text="Game Folder:", font=ctk.CTkFont(weight="bold")).pack(side="left", padx=(12, 6), pady=10)
        self.path_var = ctk.StringVar()
        self.path_entry = ctk.CTkEntry(top, textvariable=self.path_var, placeholder_text="Select RPG Maker MV / MZ game folder...")
        self.path_entry.pack(side="left", fill="x", expand=True, padx=6, pady=10)
        self.path_entry.bind("<Return>", lambda _e: self._on_load_path())

        ctk.CTkButton(top, text="Browse", width=90, command=self._browse_game).pack(side="left", padx=4)
        ctk.CTkButton(top, text="Load", width=70, command=self._on_load_path).pack(side="left", padx=4)

        self.recent_menu = ctk.CTkOptionMenu(
            top,
            width=180,
            values=self.recent_games or ["(No recent games)"],
            command=self._on_pick_recent,
        )
        self.recent_menu.pack(side="left", padx=(4, 12))

        # Game info strip
        self.info_label = ctk.CTkLabel(
            self,
            text="No game loaded. Pick any RPG Maker MV or MZ folder.",
            anchor="w",
            text_color="#a1a1aa",
        )
        self.info_label.pack(fill="x", padx=16, pady=(0, 4))

        # Main Tabs
        self.tabs = ctk.CTkTabview(self)
        self.tabs.pack(fill="both", expand=True, padx=12, pady=(4, 12))

        self.tab_injector = self.tabs.add("In-Game Cheat Injector")
        self.tab_save = self.tabs.add("Save File Editor")
        self.tab_db = self.tabs.add("Database Inspector")

        self._build_injector_tab()
        self._build_save_tab()
        self._build_db_tab()

    # ------------------------------------------------------------------
    # Tab 1: In-Game Cheat Injector
    # ------------------------------------------------------------------
    def _build_injector_tab(self) -> None:
        container = ctk.CTkFrame(self.tab_injector, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=10, pady=8)

        main_card = ctk.CTkFrame(container)
        main_card.pack(fill="x", pady=(0, 8))

        title_row = ctk.CTkFrame(main_card, fg_color="transparent")
        title_row.pack(fill="x", padx=16, pady=(12, 2))

        ctk.CTkLabel(
            title_row, text="RPGM Tools Live Overlay Injector", font=ctk.CTkFont(size=16, weight="bold")
        ).pack(side="left")

        info_badge = ctk.CTkLabel(
            title_row,
            text="ⓘ",
            width=26,
            height=26,
            corner_radius=13,
            fg_color="#27272a",
            text_color="#e4e4e7",
            font=ctk.CTkFont(size=15, weight="bold"),
            cursor="hand2",
        )
        info_badge.pack(side="left", padx=(8, 0))

        features = (
            "Included Live Cheats\n\n"
            "Combat:\n"
            "• God Mode (No Damage / No Death)\n"
            "• 1-Hit Kill Enemies\n"
            "• Infinite MP & TP (0 Skill Cost)\n"
            "• 100% Crit & 100% Hit / Ignore Evasion\n"
            "• No Random Encounters & 100% Escape\n"
            "• Instant Win / Escape Battle / Full Heal\n\n"
            "World & Player:\n"
            "• Walk Through Walls (NoClip)\n"
            "• Move Speed & Game Fast-Forward (up to 5x)\n"
            "• Save Anywhere & Menu Anywhere\n"
            "• Searchable Map Teleport (X/Y)\n\n"
            "Party, Items & Debug:\n"
            "• Level Up, Learn All Skills, Stat Booster\n"
            "• Gold & All Items/Weapons/Armors\n"
            "• Live Switches, Variables & Common Events\n"
            "• Built-in JS Eval Console"
        )
        _HoverTooltip(info_badge, features)

        ctk.CTkLabel(
            main_card,
            text="Universal non-destructive cheat menu for RPG Maker MV & MZ. Auto-backs up plugins.js / index.html.",
            justify="left",
            wraplength=780,
            text_color="#a1a1aa",
        ).pack(anchor="w", padx=16, pady=(0, 6))

        self.inj_status_label = ctk.CTkLabel(
            main_card, text="Status: Waiting for game...", font=ctk.CTkFont(size=13, weight="bold")
        )
        self.inj_status_label.pack(anchor="w", padx=16, pady=(0, 6))

        opts = ctk.CTkFrame(main_card)
        opts.pack(fill="x", padx=16, pady=4)

        ctk.CTkLabel(opts, text="Toggle Hotkey:").grid(row=0, column=0, padx=12, pady=6, sticky="w")
        self.hotkey_var = ctk.StringVar(value="F9")
        ctk.CTkOptionMenu(opts, variable=self.hotkey_var, values=["F9", "F8", "F10", "F11", "Home", "Insert"]).grid(
            row=0, column=1, padx=8, pady=6, sticky="w"
        )

        ctk.CTkLabel(opts, text="Injection Mode:").grid(row=0, column=2, padx=(24, 12), pady=6, sticky="w")
        self.mode_var = ctk.StringVar(value="auto")
        ctk.CTkOptionMenu(opts, variable=self.mode_var, values=["auto", "plugins", "html"]).grid(
            row=0, column=3, padx=8, pady=6, sticky="w"
        )

        self.float_btn_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(opts, text="Show floating RPGM Tools corner button", variable=self.float_btn_var).grid(
            row=1, column=0, columnspan=4, padx=12, pady=(2, 6), sticky="w"
        )

        btns = ctk.CTkFrame(main_card, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=(8, 10))

        self.inject_btn = ctk.CTkButton(
            btns, text="Inject / Update Cheat Menu", height=36, command=self._on_inject
        )
        self.inject_btn.pack(side="left", padx=(0, 8))

        self.uninstall_btn = ctk.CTkButton(
            btns, text="Uninstall Cheat", height=36, fg_color="#991b1b", hover_color="#7f1d1d", command=self._on_uninstall
        )
        self.uninstall_btn.pack(side="left", padx=8)

        self.launch_btn = ctk.CTkButton(
            btns, text="Launch Game", height=36, fg_color="#15803d", hover_color="#166534", command=self._on_launch_game
        )
        self.launch_btn.pack(side="left", padx=8)

        skip_card = ctk.CTkFrame(container)
        skip_card.pack(fill="x")

        ctk.CTkLabel(skip_card, text="Ctrl Dialogue Skip Injector", font=ctk.CTkFont(size=14, weight="bold")).pack(
            anchor="w", padx=16, pady=(12, 2)
        )
        ctk.CTkLabel(
            skip_card,
            text="Hold Ctrl to skip dialogue, message waits, and scrolling text. Stops at choices and input prompts.",
            justify="left",
            wraplength=780,
            text_color="#a1a1aa",
        ).pack(anchor="w", padx=16, pady=(0, 4))

        self.ctrlskip_status_label = ctk.CTkLabel(
            skip_card, text="Status: Waiting for game...", font=ctk.CTkFont(size=12, weight="bold")
        )
        self.ctrlskip_status_label.pack(anchor="w", padx=16, pady=(0, 6))

        skip_btns = ctk.CTkFrame(skip_card, fg_color="transparent")
        skip_btns.pack(fill="x", padx=16, pady=(0, 10))

        ctk.CTkButton(
            skip_btns, text="Inject Ctrl Skip", height=34, command=self._on_inject_ctrlskip
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            skip_btns, text="Uninstall Ctrl Skip", height=34, fg_color="#991b1b", hover_color="#7f1d1d", command=self._on_uninstall_ctrlskip
        ).pack(side="left", padx=8)

    # ------------------------------------------------------------------
    # Tab 2: Save File Editor
    # ------------------------------------------------------------------
    def _build_save_tab(self) -> None:
        top = ctk.CTkFrame(self.tab_save)
        top.pack(fill="x", padx=8, pady=(8, 4))

        ctk.CTkLabel(top, text="Save File:").pack(side="left", padx=(10, 6), pady=8)
        self.save_select = ctk.CTkOptionMenu(top, width=220, values=["(Load a game or open file)"], command=self._on_select_save)
        self.save_select.pack(side="left", padx=4, pady=8)

        ctk.CTkButton(top, text="Open File...", width=95, command=self._browse_save).pack(side="left", padx=4)
        ctk.CTkButton(top, text="Reload", width=75, command=self._reload_save).pack(side="left", padx=4)
        ctk.CTkButton(
            top, text="Save Changes (.bak auto-created)", fg_color="#15803d", hover_color="#166534", command=self._save_changes
        ).pack(side="right", padx=10)

        self.save_subtabs = ctk.CTkTabview(self.tab_save)
        self.save_subtabs.pack(fill="both", expand=True, padx=8, pady=(4, 8))

        self.sub_general = self.save_subtabs.add("Party & Position")
        self.sub_actors = self.save_subtabs.add("Actors & Stats")
        self.sub_inv = self.save_subtabs.add("Inventory")
        self.sub_sv = self.save_subtabs.add("Switches & Variables")

        self._build_save_general()
        self._build_save_actors()
        self._build_save_inventory()
        self._build_save_sv()

    def _build_save_general(self) -> None:
        frame = ctk.CTkFrame(self.sub_general)
        frame.pack(fill="x", padx=14, pady=14)

        ctk.CTkLabel(frame, text="Gold:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, padx=12, pady=10, sticky="w")
        self.gold_var = ctk.StringVar(value="0")
        ctk.CTkEntry(frame, textvariable=self.gold_var, width=160).grid(row=0, column=1, padx=8, pady=10, sticky="w")
        ctk.CTkButton(frame, text="+100k", width=70, command=lambda: self._bump_gold(100000)).grid(row=0, column=2, padx=4)
        ctk.CTkButton(frame, text="9,999,999", width=90, command=lambda: self.gold_var.set("9999999")).grid(row=0, column=3, padx=4)

        ctk.CTkLabel(frame, text="Player Map ID:", font=ctk.CTkFont(weight="bold")).grid(row=1, column=0, padx=12, pady=10, sticky="w")
        self.map_id_var = ctk.StringVar(value="1")
        ctk.CTkEntry(frame, textvariable=self.map_id_var, width=90).grid(row=1, column=1, padx=8, pady=10, sticky="w")

        ctk.CTkLabel(frame, text="X / Y:").grid(row=1, column=2, padx=4, sticky="e")
        pos_box = ctk.CTkFrame(frame, fg_color="transparent")
        pos_box.grid(row=1, column=3, padx=4, sticky="w")
        self.pos_x_var = ctk.StringVar(value="0")
        self.pos_y_var = ctk.StringVar(value="0")
        ctk.CTkEntry(pos_box, textvariable=self.pos_x_var, width=60).pack(side="left", padx=2)
        ctk.CTkEntry(pos_box, textvariable=self.pos_y_var, width=60).pack(side="left", padx=2)

    def _build_save_actors(self) -> None:
        top = ctk.CTkFrame(self.sub_actors, fg_color="transparent")
        top.pack(fill="x", padx=12, pady=8)
        ctk.CTkLabel(top, text="Actor:").pack(side="left", padx=(0, 8))
        self.actor_menu = ctk.CTkOptionMenu(top, width=220, values=["(None)"], command=self._on_pick_actor)
        self.actor_menu.pack(side="left")

        self.actor_form = ctk.CTkFrame(self.sub_actors)
        self.actor_form.pack(fill="both", expand=True, padx=12, pady=8)

        self.actor_fields: dict[str, ctk.StringVar] = {}
        labels = [
            ("Level (_level)", "_level"),
            ("HP (_hp)", "_hp"),
            ("MP (_mp)", "_mp"),
            ("TP (_tp)", "_tp"),
            ("+Max HP", "param_0"),
            ("+Max MP", "param_1"),
            ("+ATK", "param_2"),
            ("+DEF", "param_3"),
            ("+MAT", "param_4"),
            ("+MDF", "param_5"),
            ("+AGI", "param_6"),
            ("+LUK", "param_7"),
        ]
        for idx, (lbl, key) in enumerate(labels):
            r, c = divmod(idx, 2)
            ctk.CTkLabel(self.actor_form, text=lbl).grid(row=r, column=c * 2, padx=14, pady=8, sticky="w")
            var = ctk.StringVar(value="0")
            self.actor_fields[key] = var
            ctk.CTkEntry(self.actor_form, textvariable=var, width=130).grid(row=r, column=c * 2 + 1, padx=8, pady=8, sticky="w")

        ctk.CTkButton(self.actor_form, text="Apply Actor Changes to Memory", command=self._apply_actor_fields).grid(
            row=7, column=0, columnspan=4, padx=14, pady=12, sticky="w"
        )

    def _build_save_inventory(self) -> None:
        ctrl = ctk.CTkFrame(self.sub_inv, fg_color="transparent")
        ctrl.pack(fill="x", padx=10, pady=8)

        self.inv_cat_var = ctk.StringVar(value="items")
        ctk.CTkSegmentedButton(
            ctrl, values=["items", "weapons", "armors"], variable=self.inv_cat_var, command=lambda _v: self._refresh_inv_list()
        ).pack(side="left", padx=(0, 8))

        self.inv_search_var = ctk.StringVar()
        ent = ctk.CTkEntry(ctrl, textvariable=self.inv_search_var, placeholder_text="Search item ID or name...")
        ent.pack(side="left", fill="x", expand=True, padx=4)
        ent.bind("<KeyRelease>", lambda _e: self._refresh_inv_list())

        self.inv_scroll = ctk.CTkScrollableFrame(self.sub_inv)
        self.inv_scroll.pack(fill="both", expand=True, padx=10, pady=(0, 8))

    def _build_save_sv(self) -> None:
        ctrl = ctk.CTkFrame(self.sub_sv, fg_color="transparent")
        ctrl.pack(fill="x", padx=10, pady=8)

        self.sv_cat_var = ctk.StringVar(value="switches")
        ctk.CTkSegmentedButton(
            ctrl, values=["switches", "variables"], variable=self.sv_cat_var, command=lambda _v: self._refresh_sv_list()
        ).pack(side="left", padx=(0, 8))

        self.sv_search_var = ctk.StringVar()
        ent = ctk.CTkEntry(ctrl, textvariable=self.sv_search_var, placeholder_text="Search switch/variable ID or name...")
        ent.pack(side="left", fill="x", expand=True, padx=4)
        ent.bind("<KeyRelease>", lambda _e: self._refresh_sv_list())

        self.sv_scroll = ctk.CTkScrollableFrame(self.sub_sv)
        self.sv_scroll.pack(fill="both", expand=True, padx=10, pady=(0, 8))

    # ------------------------------------------------------------------
    # Tab 3: Database Inspector
    # ------------------------------------------------------------------
    def _build_db_tab(self) -> None:
        ctrl = ctk.CTkFrame(self.tab_db, fg_color="transparent")
        ctrl.pack(fill="x", padx=10, pady=8)

        self.db_cat_var = ctk.StringVar(value="items")
        ctk.CTkOptionMenu(
            ctrl,
            variable=self.db_cat_var,
            values=["items", "weapons", "armors", "skills", "actors", "maps", "common_events", "switches", "variables"],
            command=lambda _v: self._refresh_db_view(),
        ).pack(side="left", padx=(0, 8))

        self.db_search_var = ctk.StringVar()
        ent = ctk.CTkEntry(ctrl, textvariable=self.db_search_var, placeholder_text="Filter database...")
        ent.pack(side="left", fill="x", expand=True)
        ent.bind("<KeyRelease>", lambda _e: self._refresh_db_view())

        self.db_text = ctk.CTkTextbox(self.tab_db, font=ctk.CTkFont(family="Consolas", size=12))
        self.db_text.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    # ------------------------------------------------------------------
    # Actions & State Updates
    # ------------------------------------------------------------------
    def _browse_game(self) -> None:
        folder = filedialog.askdirectory(title="Select RPG Maker MV/MZ Game Folder")
        if folder:
            self.path_var.set(folder)
            self._on_load_path()

    def _on_pick_recent(self, value: str) -> None:
        if value and value != "(No recent games)":
            self.path_var.set(value)
            self._on_load_path()

    def _on_load_path(self) -> None:
        raw = self.path_var.get().strip()
        if not raw:
            return
        try:
            self._load_game(Path(raw))
        except Exception as exc:
            messagebox.showerror("Invalid Game Folder", str(exc))

    def _load_game(self, folder: Path) -> None:
        game = detect_game(folder)
        self.game = game
        self.path_var.set(str(game.root_dir))
        self._save_recent(str(game.root_dir))
        self.db = load_database(game.data_dir)

        enc_note = " | Encrypted Assets" if game.has_encrypted_files else ""
        exe_note = f" | Exe: {game.executable.name}" if game.executable else " | Exe: Not found"
        self.info_label.configure(
            text=f"{game.title}  —  Engine: RPG Maker {game.engine}  |  Content: {game.content_dir}{exe_note}{enc_note}",
            text_color="#e4e4e7",
        )
        self._refresh_injection_status()
        self._refresh_save_dropdown()
        self._refresh_db_view()

    def _refresh_injection_status(self) -> None:
        if not self.game:
            return
        st = get_injection_status(self.game)
        if st.is_installed:
            via = "plugins.js" if st.via_plugins_js else "index.html"
            self.inj_status_label.configure(text=f"Status: INSTALLED (via {via})", text_color="#4ade80")
        else:
            self.inj_status_label.configure(text="Status: Not Installed", text_color="#facc15")

        skip_st = get_ctrlskip_status(self.game)
        if skip_st.is_installed:
            via = "plugins.js" if skip_st.via_plugins_js else "index.html"
            self.ctrlskip_status_label.configure(text=f"Status: INSTALLED (via {via})", text_color="#4ade80")
        else:
            self.ctrlskip_status_label.configure(text="Status: Not Installed", text_color="#facc15")

    def _on_inject(self) -> None:
        if not self.game:
            messagebox.showwarning("No Game", "Load an RPG Maker MV or MZ game folder first.")
            return
        try:
            msg = inject_cheat_plugin(
                self.game,
                hotkey=self.hotkey_var.get(),
                show_float_button=self.float_btn_var.get(),
                mode=self.mode_var.get(),
            )
            self._refresh_injection_status()
            messagebox.showinfo("Injected", msg)
        except Exception as exc:
            messagebox.showerror("Injection Failed", str(exc))

    def _on_uninstall(self) -> None:
        if not self.game:
            return
        try:
            msg = uninstall_cheat_plugin(self.game)
            self._refresh_injection_status()
            messagebox.showinfo("Uninstalled", msg)
        except Exception as exc:
            messagebox.showerror("Uninstall Failed", str(exc))

    def _on_inject_ctrlskip(self) -> None:
        if not self.game:
            messagebox.showwarning("No Game", "Load an RPG Maker MV or MZ game folder first.")
            return
        try:
            msg = inject_ctrlskip_plugin(self.game, mode=self.mode_var.get())
            self._refresh_injection_status()
            messagebox.showinfo("Injected", msg)
        except Exception as exc:
            messagebox.showerror("Injection Failed", str(exc))

    def _on_uninstall_ctrlskip(self) -> None:
        if not self.game:
            return
        try:
            msg = uninstall_ctrlskip_plugin(self.game)
            self._refresh_injection_status()
            messagebox.showinfo("Uninstalled", msg)
        except Exception as exc:
            messagebox.showerror("Uninstall Failed", str(exc))

    def _on_launch_game(self) -> None:
        if not self.game:
            messagebox.showwarning("No Game", "Load an RPG Maker MV or MZ game folder first.")
            return
        exe = self.game.executable
        if not exe or not exe.exists():
            picked = filedialog.askopenfilename(
                title="Select Game Executable",
                initialdir=str(self.game.root_dir),
                filetypes=[("Executables", "*.exe"), ("All Files", "*.*")],
            )
            if not picked:
                return
            exe = Path(picked)
            self.game.executable = exe
        try:
            if sys.platform == "win32":
                os.startfile(str(exe), cwd=str(exe.parent))
            else:
                subprocess.Popen([str(exe)], cwd=str(exe.parent))
        except Exception as exc:
            messagebox.showerror("Launch Failed", f"Could not launch {exe.name}:\n{exc}")

    def _refresh_save_dropdown(self) -> None:
        if not self.game:
            return
        saves = list_save_files(self.game)
        if not saves:
            self.save_select.configure(values=["(No save files found)"])
            self.save_select.set("(No save files found)")
            return
        names = [p.name for p in saves]
        self.save_select.configure(values=names)
        self.save_select.set(names[0])
        self._load_save_path(saves[0])

    def _on_select_save(self, name: str) -> None:
        if not self.game or name.startswith("("):
            return
        self._load_save_path(self.game.save_dir / name)

    def _browse_save(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Open RPG Maker Save File",
            filetypes=[("RPG Maker Saves", "*.rpgsave *.rmmzsave"), ("All Files", "*.*")],
        )
        if file_path:
            self._load_save_path(Path(file_path))

    def _reload_save(self) -> None:
        if self.current_save_path:
            self._load_save_path(self.current_save_path)

    def _load_save_path(self, path: Path) -> None:
        try:
            data, fmt = load_save_file(path)
        except Exception as exc:
            messagebox.showerror("Save Load Failed", str(exc))
            return
        self.current_save_path = path
        self.save_data = data
        self.save_format = fmt
        self._populate_save_ui()

    def _populate_save_ui(self) -> None:
        if not self.save_data:
            return
        self.gold_var.set(str(get_gold(self.save_data)))
        mid, px, py = get_player_pos(self.save_data)
        self.map_id_var.set(str(mid))
        self.pos_x_var.set(str(px))
        self.pos_y_var.set(str(py))

        actors = get_actor_list(self.save_data)
        if actors:
            labels = [f"{aid}: {a.get('_name') or self.db.actors.get(aid, f'Actor {aid}')}" for aid, a in actors]
            self.actor_menu.configure(values=labels)
            self.actor_menu.set(labels[0])
            self._on_pick_actor(labels[0])
        else:
            self.actor_menu.configure(values=["(None)"])
            self.actor_menu.set("(None)")

        self._refresh_inv_list()
        self._refresh_sv_list()

    def _bump_gold(self, delta: int) -> None:
        try:
            cur = int(self.gold_var.get() or 0)
        except ValueError:
            cur = 0
        self.gold_var.set(str(cur + delta))

    def _on_pick_actor(self, label: str) -> None:
        if not self.save_data or label.startswith("("):
            return
        aid = int(label.split(":", 1)[0])
        for actor_id, obj in get_actor_list(self.save_data):
            if actor_id == aid:
                self.actor_fields["_level"].set(str(obj.get("_level", 1)))
                self.actor_fields["_hp"].set(str(obj.get("_hp", 0)))
                self.actor_fields["_mp"].set(str(obj.get("_mp", 0)))
                self.actor_fields["_tp"].set(str(obj.get("_tp", 0)))
                plus = obj.get("_paramPlus") or [0] * 8
                for i in range(8):
                    val = plus[i] if i < len(plus) else 0
                    self.actor_fields[f"param_{i}"].set(str(val))
                break

    def _apply_actor_fields(self) -> None:
        if not self.save_data:
            return
        label = self.actor_menu.get()
        if label.startswith("("):
            return
        aid = int(label.split(":", 1)[0])
        for actor_id, obj in get_actor_list(self.save_data):
            if actor_id == aid:
                for key in ("_level", "_hp", "_mp", "_tp"):
                    try:
                        obj[key] = int(self.actor_fields[key].get())
                    except ValueError:
                        pass
                plus = obj.setdefault("_paramPlus", [0] * 8)
                for i in range(8):
                    while len(plus) <= i:
                        plus.append(0)
                    try:
                        plus[i] = int(self.actor_fields[f"param_{i}"].get())
                    except ValueError:
                        pass
                messagebox.showinfo("Updated", f"Updated Actor #{aid} in memory. Click 'Save Changes' to write file.")
                break

    def _refresh_inv_list(self) -> None:
        for w in self.inv_scroll.winfo_children():
            w.destroy()
        if not self.save_data:
            return

        cat = self.inv_cat_var.get()
        q = self.inv_search_var.get().strip().lower()
        owned = get_inventory(self.save_data, cat)
        db_map = getattr(self.db, cat)

        all_ids = sorted(set(db_map.keys()) | set(owned.keys()))
        shown = 0
        for item_id in all_ids:
            name = db_map.get(item_id, f"#{item_id}")
            if q and q not in name.lower() and q != str(item_id):
                continue
            count = owned.get(item_id, 0)

            row = ctk.CTkFrame(self.inv_scroll)
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=f"[{item_id}] {name}", anchor="w").pack(side="left", padx=8, fill="x", expand=True)

            var = ctk.StringVar(value=str(count))
            ctk.CTkEntry(row, textvariable=var, width=65).pack(side="left", padx=4)

            def make_setter(iid: int, v: ctk.StringVar):
                def _apply():
                    try:
                        val = int(v.get() or 0)
                    except ValueError:
                        val = 0
                    set_inventory_item(self.save_data, cat, iid, val)
                return _apply

            ctk.CTkButton(row, text="Set", width=48, command=make_setter(item_id, var)).pack(side="left", padx=2)
            ctk.CTkButton(
                row,
                text="99",
                width=42,
                command=lambda iid=item_id, v=var: (v.set("99"), set_inventory_item(self.save_data, cat, iid, 99)),
            ).pack(side="left", padx=(2, 6))

            shown += 1
            if shown >= 80:
                break

    def _refresh_sv_list(self) -> None:
        for w in self.sv_scroll.winfo_children():
            w.destroy()
        if not self.save_data:
            return

        cat = self.sv_cat_var.get()
        q = self.sv_search_var.get().strip().lower()
        names = self.db.switches if cat == "switches" else self.db.variables

        max_id = max(len(names) - 1, 100)
        shown = 0
        for idx in range(1, max_id + 1):
            name = names[idx] if idx < len(names) and names[idx] else f"#{idx}"
            if q and q not in name.lower() and q != str(idx):
                continue

            row = ctk.CTkFrame(self.sv_scroll)
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=f"[{idx}] {name}", anchor="w").pack(side="left", padx=8, fill="x", expand=True)

            if cat == "switches":
                state = get_switch(self.save_data, idx)
                btn_var = ctk.StringVar(value="ON" if state else "OFF")

                def toggle_sw(sid: int, bvar: ctk.StringVar, btn: ctk.CTkButton):
                    new_val = not get_switch(self.save_data, sid)
                    set_switch(self.save_data, sid, new_val)
                    bvar.set("ON" if new_val else "OFF")
                    btn.configure(fg_color="#1d4ed8" if new_val else "#3f3f46")

                btn = ctk.CTkButton(
                    row,
                    textvariable=btn_var,
                    width=65,
                    fg_color="#1d4ed8" if state else "#3f3f46",
                )
                btn.configure(command=lambda sid=idx, bv=btn_var, b=btn: toggle_sw(sid, bv, b))
                btn.pack(side="right", padx=8)
            else:
                val = get_variable(self.save_data, idx)
                vvar = ctk.StringVar(value=str(val))
                ctk.CTkEntry(row, textvariable=vvar, width=100).pack(side="left", padx=4)

                def apply_var(vid: int, vv: ctk.StringVar):
                    raw = vv.get()
                    try:
                        parsed = int(raw) if "." not in raw else float(raw)
                    except ValueError:
                        parsed = raw
                    set_variable(self.save_data, vid, parsed)

                ctk.CTkButton(row, text="Set", width=55, command=lambda vid=idx, vv=vvar: apply_var(vid, vv)).pack(
                    side="left", padx=(2, 8)
                )

            shown += 1
            if shown >= 80:
                break

    def _save_changes(self) -> None:
        if not self.save_data or not self.current_save_path:
            messagebox.showwarning("No Save Loaded", "Open a save file first.")
            return
        try:
            set_gold(self.save_data, int(self.gold_var.get() or 0))
            set_player_pos(
                self.save_data,
                int(self.map_id_var.get() or 1),
                int(self.pos_x_var.get() or 0),
                int(self.pos_y_var.get() or 0),
            )
            bak = save_save_file(self.current_save_path, self.save_data, self.save_format, create_backup=True)
            note = f"\nBackup saved: {bak.name}" if bak else ""
            messagebox.showinfo("Saved", f"Updated {self.current_save_path.name} ({self.save_format}).{note}")
        except Exception as exc:
            messagebox.showerror("Save Failed", str(exc))

    def _refresh_db_view(self) -> None:
        self.db_text.delete("1.0", "end")
        cat = self.db_cat_var.get()
        q = self.db_search_var.get().strip().lower()
        lines: list[str] = []

        if cat in ("switches", "variables"):
            seq = self.db.switches if cat == "switches" else self.db.variables
            for idx, name in enumerate(seq):
                if idx == 0:
                    continue
                label = name or f"({cat[:-1]} {idx})"
                if q and q not in label.lower() and q != str(idx):
                    continue
                lines.append(f"[{idx:>4}] {label}")
        else:
            mapping: dict[int, str] = getattr(self.db, cat)
            for idx, name in sorted(mapping.items()):
                if q and q not in name.lower() and q != str(idx):
                    continue
                lines.append(f"[{idx:>4}] {name}")

        self.db_text.insert("1.0", "\n".join(lines) if lines else "(No entries found)")


def run_app() -> None:
    app = RpgmToolsApp()
    app.mainloop()
