/*:
 * @plugindesc RPGM Tools v1.0 - Universal RPG Maker MV & MZ In-Game Cheat Menu
 * @target MZ
 * @author rpgmtools
 *
 * @param hotkey
 * @text Toggle Hotkey
 * @desc Key to open/close the cheat overlay (F9, F8, F10, Home, Insert)
 * @default F9
 *
 * @param showFloatButton
 * @text Show Floating Button
 * @type boolean
 * @default true
 */

(function () {
    "use strict";

    if (window.__RPGMTOOLS_LOADED__) {
        return;
    }
    window.__RPGMTOOLS_LOADED__ = true;

    var params = {};
    if (typeof PluginManager !== "undefined" && PluginManager.parameters) {
        try {
            params = PluginManager.parameters("rpgmtools") || {};
        } catch (e) {
            params = {};
        }
    }
    var extCfg = window.__RPGMTOOLS_CONFIG__ || {};
    var CONFIG = {
        hotkey: (extCfg.hotkey || params.hotkey || "F9").toUpperCase(),
        showFloatButton: extCfg.showFloatButton !== undefined
            ? !!extCfg.showFloatButton
            : String(params.showFloatButton || "true") !== "false"
    };

    var STATE = {
        open: false,
        activeTab: "combat",
        godMode: false,
        oneHitKill: false,
        infMp: false,
        infTp: false,
        alwaysCrit: false,
        alwaysHit: false,
        noEncounters: false,
        alwaysEscape: false,
        noclip: false,
        saveAnywhere: false,
        menuAnywhere: false,
        moveSpeedBonus: 0,
        gameSpeed: 1,
        selectedActorId: 0,
        invCategory: "items",
        invSearch: "",
        svCategory: "switches",
        svSearch: "",
        svOnlyActive: false,
        mapSearch: "",
        ceSearch: ""
    };

    var KEY_MAP = {
        F8: 119,
        F9: 120,
        F10: 121,
        F11: 122,
        HOME: 36,
        INSERT: 45,
        BACKQUOTE: 192
    };

    function isHotkeyEvent(e) {
        var code = KEY_MAP[CONFIG.hotkey] || 120;
        var keyUpper = (e.key || "").toUpperCase();
        return e.keyCode === code || keyUpper === CONFIG.hotkey;
    }

    function ready() {
        return typeof $gameParty !== "undefined" && $gameParty && typeof $dataSystem !== "undefined" && $dataSystem;
    }

    function isInsideRoot(target) {
        return !!(target && target.closest && target.closest("#rpgmtools-root"));
    }

    function clearGameInput() {
        if (typeof Input !== "undefined" && Input.clear) Input.clear();
        if (typeof TouchInput !== "undefined" && TouchInput.clear) TouchInput.clear();
        if (typeof $gameTemp !== "undefined" && $gameTemp && $gameTemp.clearDestination) {
            $gameTemp.clearDestination();
        }
    }

    var BLOCKED_UI_EVENTS = [
        "keydown", "keyup", "keypress",
        "mousedown", "mouseup", "mousemove", "click", "dblclick", "auxclick", "contextmenu", "wheel",
        "pointerdown", "pointerup", "pointermove",
        "touchstart", "touchmove", "touchend", "touchcancel"
    ];

    // -------------------------------------------------------------------------
    // Engine Hooks (MV & MZ compatible)
    // -------------------------------------------------------------------------
    function installHooks() {
        if (window.__RPGMTOOLS_HOOKED__) return;
        window.__RPGMTOOLS_HOOKED__ = true;

        // Input isolation when overlay is open
        if (typeof Input !== "undefined") {
            if (Input._onKeyDown) {
                var _Input_onKeyDown = Input._onKeyDown;
                Input._onKeyDown = function (event) {
                    if (STATE.open && !isHotkeyEvent(event)) {
                        return;
                    }
                    _Input_onKeyDown.call(this, event);
                };
            }
            if (Input._onKeyUp) {
                var _Input_onKeyUp = Input._onKeyUp;
                Input._onKeyUp = function (event) {
                    if (STATE.open) {
                        return;
                    }
                    _Input_onKeyUp.call(this, event);
                };
            }
            if (Input._shouldPreventDefault) {
                var _Input_shouldPreventDefault = Input._shouldPreventDefault;
                Input._shouldPreventDefault = function (keyCode) {
                    if (STATE.open) {
                        return false;
                    }
                    return _Input_shouldPreventDefault.call(this, keyCode);
                };
            }
        }

        if (typeof TouchInput !== "undefined") {
            var blockTouch = function (fnName) {
                if (!TouchInput[fnName]) return;
                var orig = TouchInput[fnName];
                TouchInput[fnName] = function (event) {
                    if (STATE.open || isInsideRoot(event && event.target)) {
                        return;
                    }
                    orig.call(this, event);
                };
            };
            [
                "_onMouseDown", "_onMouseMove", "_onMouseUp", "_onWheel",
                "_onTouchStart", "_onTouchMove", "_onTouchEnd", "_onTouchCancel",
                "_onPointerDown", "_onPointerMove", "_onPointerUp",
                "_onLeftButtonDown", "_onRightButtonDown", "_onMiddleButtonDown"
            ].forEach(blockTouch);
        }

        if (typeof Game_Temp !== "undefined" && Game_Temp.prototype && Game_Temp.prototype.setDestination) {
            var _setDestination = Game_Temp.prototype.setDestination;
            Game_Temp.prototype.setDestination = function (x, y) {
                if (STATE.open) return;
                _setDestination.call(this, x, y);
            };
        }

        if (typeof Scene_Map !== "undefined" && Scene_Map.prototype && Scene_Map.prototype.processMapTouch) {
            var _processMapTouch = Scene_Map.prototype.processMapTouch;
            Scene_Map.prototype.processMapTouch = function () {
                if (STATE.open) return;
                _processMapTouch.call(this);
            };
        }

        // Combat hooks
        if (typeof Game_Action !== "undefined") {
            var _executeHpDamage = Game_Action.prototype.executeHpDamage;
            Game_Action.prototype.executeHpDamage = function (target, value) {
                if (target && target.isActor && target.isActor()) {
                    if (STATE.godMode && value > 0) {
                        value = 0;
                    }
                } else if (target && STATE.oneHitKill && this.subject() && this.subject().isActor && this.subject().isActor()) {
                    if (value > 0 || this.isDamage()) {
                        value = Math.max(value, target.hp || 9999999);
                    }
                }
                _executeHpDamage.call(this, target, value);
            };

            var _itemCri = Game_Action.prototype.itemCri;
            Game_Action.prototype.itemCri = function (target) {
                if (STATE.alwaysCrit && this.subject() && this.subject().isActor && this.subject().isActor()) {
                    return 1;
                }
                return _itemCri.call(this, target);
            };

            var _itemHit = Game_Action.prototype.itemHit;
            Game_Action.prototype.itemHit = function (target) {
                if (STATE.alwaysHit && this.subject() && this.subject().isActor && this.subject().isActor()) {
                    return 1;
                }
                return _itemHit.call(this, target);
            };

            var _itemEva = Game_Action.prototype.itemEva;
            Game_Action.prototype.itemEva = function (target) {
                if (STATE.alwaysHit && this.subject() && this.subject().isActor && this.subject().isActor()) {
                    return 0;
                }
                return _itemEva.call(this, target);
            };
        }

        if (typeof Game_BattlerBase !== "undefined") {
            var _skillMpCost = Game_BattlerBase.prototype.skillMpCost;
            Game_BattlerBase.prototype.skillMpCost = function (skill) {
                if (STATE.infMp && this.isActor && this.isActor()) return 0;
                return _skillMpCost.call(this, skill);
            };

            var _skillTpCost = Game_BattlerBase.prototype.skillTpCost;
            Game_BattlerBase.prototype.skillTpCost = function (skill) {
                if (STATE.infTp && this.isActor && this.isActor()) return 0;
                return _skillTpCost.call(this, skill);
            };

            var _die = Game_BattlerBase.prototype.die;
            Game_BattlerBase.prototype.die = function () {
                if (STATE.godMode && this.isActor && this.isActor()) {
                    this.setHp(Math.max(1, this.mhp || 1));
                    return;
                }
                _die.call(this);
            };
        }

        if (typeof Game_Battler !== "undefined") {
            var _onTurnEnd = Game_Battler.prototype.onTurnEnd;
            Game_Battler.prototype.onTurnEnd = function () {
                _onTurnEnd.call(this);
                if (this.isActor && this.isActor()) {
                    if (STATE.godMode) this.setHp(this.mhp);
                    if (STATE.infMp) this.setMp(this.mmp);
                    if (STATE.infTp) this.setTp(this.maxTp ? this.maxTp() : 100);
                }
            };
        }

        if (typeof BattleManager !== "undefined") {
            var _processEscape = BattleManager.processEscape;
            BattleManager.processEscape = function () {
                if (STATE.alwaysEscape) {
                    this._escapeRatio = 1;
                }
                return _processEscape.call(this);
            };
        }

        // Player & Movement hooks
        if (typeof Game_Player !== "undefined") {
            var _isThrough = Game_Player.prototype.isThrough;
            Game_Player.prototype.isThrough = function () {
                if (STATE.noclip) return true;
                return _isThrough.call(this);
            };

            var _canEncounter = Game_Player.prototype.canEncounter;
            Game_Player.prototype.canEncounter = function () {
                if (STATE.noEncounters) return false;
                return _canEncounter.call(this);
            };

            var _realMoveSpeed = Game_Player.prototype.realMoveSpeed;
            Game_Player.prototype.realMoveSpeed = function () {
                return _realMoveSpeed.call(this) + (STATE.moveSpeedBonus || 0);
            };
        }

        // System hooks
        if (typeof Game_System !== "undefined") {
            var _isSaveEnabled = Game_System.prototype.isSaveEnabled;
            Game_System.prototype.isSaveEnabled = function () {
                if (STATE.saveAnywhere) return true;
                return _isSaveEnabled.call(this);
            };

            var _isMenuEnabled = Game_System.prototype.isMenuEnabled;
            Game_System.prototype.isMenuEnabled = function () {
                if (STATE.menuAnywhere) return true;
                return _isMenuEnabled.call(this);
            };
        }

        // Fast-forward game speed hook
        if (typeof SceneManager !== "undefined") {
            var _updateScene = SceneManager.updateScene;
            if (_updateScene) {
                SceneManager.updateScene = function () {
                    _updateScene.call(this);
                    if (!STATE.open && STATE.gameSpeed > 1) {
                        var extra = Math.min(STATE.gameSpeed - 1, 7);
                        for (var i = 0; i < extra; i++) {
                            if (this._scene && this._scene.update) {
                                this._scene.update();
                            }
                        }
                    }
                };
            }
        }
    }

    // -------------------------------------------------------------------------
    // UI Styles & DOM
    // -------------------------------------------------------------------------
    var CSS = [
        "#rpgmtools-root{position:fixed;inset:0;z-index:2147483647;pointer-events:none;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;font-size:13px;color:#e4e4e7;}",
        "#rpgmtools-root *{box-sizing:border-box;}",
        "#rpgmtools-fab{position:fixed;right:14px;bottom:14px;pointer-events:auto;background:rgba(24,24,27,0.88);border:1px solid #3f3f46;color:#f4f4f5;padding:6px 12px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:600;box-shadow:0 4px 16px rgba(0,0,0,0.45);backdrop-filter:blur(6px);transition:transform .12s,border-color .12s;}",
        "#rpgmtools-fab:hover{border-color:#6366f1;transform:translateY(-1px);}",
        "#rpgmtools-backdrop{position:fixed;inset:0;background:rgba(0,0,0,0.55);pointer-events:auto;display:none;align-items:center;justify-content:center;padding:16px;}",
        "#rpgmtools-backdrop.open{display:flex;}",
        "#rpgmtools-modal{width:760px;max-width:96vw;height:540px;max-height:90vh;background:#111114;border:1px solid #27272a;border-radius:12px;display:flex;flex-direction:column;overflow:hidden;box-shadow:0 24px 60px rgba(0,0,0,0.7);}",
        ".rt-header{display:flex;align-items:center;justify-content:space-between;padding:12px 16px;background:#18181b;border-bottom:1px solid #27272a;}",
        ".rt-title{font-weight:700;font-size:14px;display:flex;align-items:center;gap:8px;}",
        ".rt-badge{font-size:10px;background:#4f46e5;color:#fff;padding:2px 6px;border-radius:4px;font-weight:600;}",
        ".rt-close{background:#27272a;border:none;color:#d4d4d8;padding:4px 10px;border-radius:6px;cursor:pointer;font-size:12px;}",
        ".rt-close:hover{background:#3f3f46;}",
        ".rt-body{display:flex;flex:1;min-height:0;}",
        ".rt-nav{width:155px;background:#141418;border-right:1px solid #27272a;padding:8px;display:flex;flex-direction:column;gap:4px;}",
        ".rt-nav-btn{text-align:left;background:transparent;border:none;color:#a1a1aa;padding:8px 10px;border-radius:6px;cursor:pointer;font-size:12.5px;font-weight:500;}",
        ".rt-nav-btn:hover{background:#1f1f25;color:#f4f4f5;}",
        ".rt-nav-btn.active{background:#4f46e5;color:#fff;font-weight:600;}",
        ".rt-content{flex:1;padding:14px 16px;overflow-y:auto;display:flex;flex-direction:column;gap:12px;}",
        ".rt-section{background:#18181b;border:1px solid #27272a;border-radius:8px;padding:12px;}",
        ".rt-section h4{margin:0 0 10px 0;font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:#a1a1aa;}",
        ".rt-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;}",
        ".rt-toggle{display:flex;align-items:center;justify-content:space-between;background:#111114;border:1px solid #27272a;padding:8px 10px;border-radius:6px;cursor:pointer;user-select:none;}",
        ".rt-toggle.on{border-color:#4f46e5;background:rgba(79,70,229,0.12);}",
        ".rt-pill{font-size:11px;padding:2px 7px;border-radius:999px;background:#27272a;color:#a1a1aa;font-weight:600;}",
        ".rt-toggle.on .rt-pill{background:#4f46e5;color:#fff;}",
        ".rt-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap;}",
        ".rt-btn{background:#27272a;border:1px solid #3f3f46;color:#f4f4f5;padding:6px 10px;border-radius:6px;cursor:pointer;font-size:12px;font-weight:500;}",
        ".rt-btn:hover{background:#3f3f46;}",
        ".rt-btn.primary{background:#4f46e5;border-color:#6366f1;}",
        ".rt-btn.primary:hover{background:#4338ca;}",
        ".rt-btn.danger{background:#991b1b;border-color:#b91c1c;}",
        ".rt-input, .rt-select{background:#09090b;border:1px solid #3f3f46;color:#f4f4f5;padding:6px 8px;border-radius:6px;font-size:12px;}",
        ".rt-input:focus, .rt-select:focus{outline:none;border-color:#6366f1;}",
        ".rt-list{display:flex;flex-direction:column;gap:4px;max-height:290px;overflow-y:auto;}",
        ".rt-list-item{display:flex;align-items:center;justify-content:space-between;background:#111114;border:1px solid #27272a;padding:6px 10px;border-radius:6px;gap:8px;}",
        ".rt-list-name{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}",
        ".rt-muted{color:#71717a;font-size:11px;}"
    ].join("");

    var rootEl, backdropEl, contentEl, navEl, toastEl;

    function notify(msg) {
        if (!toastEl) return;
        toastEl.textContent = msg;
        toastEl.style.opacity = "1";
        clearTimeout(notify._t);
        notify._t = setTimeout(function () {
            toastEl.style.opacity = "0";
        }, 1600);
    }

    function esc(s) {
        return String(s == null ? "" : s)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");
    }

    function toggleBtn(key, label) {
        var on = !!STATE[key];
        return '<div class="rt-toggle ' + (on ? "on" : "") + '" data-toggle="' + key + '">' +
            '<span>' + esc(label) + '</span>' +
            '<span class="rt-pill">' + (on ? "ON" : "OFF") + '</span>' +
            '</div>';
    }

    function renderCombat() {
        var inBattle = typeof $gameParty !== "undefined" && $gameParty && $gameParty.inBattle && $gameParty.inBattle();
        return '' +
            '<div class="rt-section"><h4>Combat &amp; Survival</h4>' +
            '<div class="rt-grid">' +
            toggleBtn("godMode", "God Mode (No Damage / Death)") +
            toggleBtn("oneHitKill", "1-Hit Kill Enemies") +
            toggleBtn("infMp", "Infinite MP (0 Cost)") +
            toggleBtn("infTp", "Infinite TP (0 Cost)") +
            toggleBtn("alwaysCrit", "100% Critical Hits") +
            toggleBtn("alwaysHit", "100% Hit / Ignore Evasion") +
            toggleBtn("noEncounters", "No Random Encounters") +
            toggleBtn("alwaysEscape", "100% Escape Chance") +
            '</div></div>' +
            '<div class="rt-section"><h4>Quick Battle Actions</h4>' +
            '<div class="rt-row">' +
            '<button class="rt-btn primary" data-action="healAll">Full Heal Party</button>' +
            '<button class="rt-btn" data-action="winBattle" ' + (inBattle ? "" : "disabled style='opacity:0.45'") + '>Win Current Battle</button>' +
            '<button class="rt-btn danger" data-action="escapeBattle" ' + (inBattle ? "" : "disabled style='opacity:0.45'") + '>Force Escape Battle</button>' +
            '</div></div>';
    }

    function renderMovement() {
        var curMap = ($gameMap && $gameMap.mapId) ? $gameMap.mapId() : 0;
        var curX = ($gamePlayer && $gamePlayer.x != null) ? $gamePlayer.x : 0;
        var curY = ($gamePlayer && $gamePlayer.y != null) ? $gamePlayer.y : 0;

        var mapsHtml = "";
        if (typeof $dataMapInfos !== "undefined" && Array.isArray($dataMapInfos)) {
            var q = STATE.mapSearch.toLowerCase();
            var shown = 0;
            for (var i = 1; i < $dataMapInfos.length; i++) {
                var m = $dataMapInfos[i];
                if (!m) continue;
                var label = "[" + m.id + "] " + (m.name || "Map " + m.id);
                if (q && label.toLowerCase().indexOf(q) === -1) continue;
                mapsHtml += '<div class="rt-list-item">' +
                    '<span class="rt-list-name">' + esc(label) + '</span>' +
                    '<button class="rt-btn" data-pick-map="' + m.id + '">Select</button>' +
                    '</div>';
                shown++;
                if (shown >= 80) break;
            }
        }

        return '' +
            '<div class="rt-section"><h4>Movement &amp; World</h4>' +
            '<div class="rt-grid">' +
            toggleBtn("noclip", "Walk Through Walls (NoClip)") +
            toggleBtn("saveAnywhere", "Save Anywhere") +
            toggleBtn("menuAnywhere", "Open Menu Anywhere") +
            '</div>' +
            '<div class="rt-row" style="margin-top:10px;">' +
            '<span class="rt-muted">Move Speed Bonus:</span>' +
            [0, 1, 2, 3].map(function (v) {
                return '<button class="rt-btn ' + (STATE.moveSpeedBonus === v ? "primary" : "") + '" data-movespeed="' + v + '">' + (v === 0 ? "Normal" : "+" + v) + '</button>';
            }).join("") +
            '<span class="rt-muted" style="margin-left:10px;">Game Speed:</span>' +
            [1, 2, 3, 5].map(function (v) {
                return '<button class="rt-btn ' + (STATE.gameSpeed === v ? "primary" : "") + '" data-gamespeed="' + v + '">' + v + 'x</button>';
            }).join("") +
            '</div>' +
            '<div class="rt-row" style="margin-top:10px;">' +
            '<button class="rt-btn" data-action="openSave">Open Save Screen</button>' +
            '</div></div>' +
            '<div class="rt-section"><h4>Teleport (Current: Map ' + curMap + ' @ ' + curX + ',' + curY + ')</h4>' +
            '<div class="rt-row" style="margin-bottom:8px;">' +
            '<input id="rt-tp-map" class="rt-input" type="number" style="width:90px" value="' + curMap + '" placeholder="Map ID" />' +
            '<input id="rt-tp-x" class="rt-input" type="number" style="width:70px" value="' + curX + '" placeholder="X" />' +
            '<input id="rt-tp-y" class="rt-input" type="number" style="width:70px" value="' + curY + '" placeholder="Y" />' +
            '<button class="rt-btn primary" data-action="teleport">Teleport</button>' +
            '<input id="rt-map-search" class="rt-input" style="flex:1" placeholder="Search map name or ID..." value="' + esc(STATE.mapSearch) + '" />' +
            '</div>' +
            '<div class="rt-list" style="max-height:170px;">' + (mapsHtml || '<div class="rt-muted">No matching maps.</div>') + '</div>' +
            '</div>';
    }

    function renderParty() {
        var members = $gameParty.members();
        if (!members.length) return '<div class="rt-section">No active party members.</div>';
        if (!STATE.selectedActorId || !members.some(function (a) { return a.actorId() === STATE.selectedActorId; })) {
            STATE.selectedActorId = members[0].actorId();
        }
        var actor = $gameActors.actor(STATE.selectedActorId);
        var opts = members.map(function (a) {
            return '<option value="' + a.actorId() + '" ' + (a.actorId() === STATE.selectedActorId ? "selected" : "") + '>' +
                esc(a.name()) + ' (Lv ' + a.level + ')</option>';
        }).join("");

        var paramNames = ["Max HP", "Max MP", "ATK", "DEF", "MAT", "MDF", "AGI", "LUK"];
        var paramRows = paramNames.map(function (name, idx) {
            return '<div class="rt-list-item">' +
                '<span>' + name + ': <b>' + actor.param(idx) + '</b></span>' +
                '<div class="rt-row">' +
                '<button class="rt-btn" data-addparam="' + idx + ':10">+10</button>' +
                '<button class="rt-btn" data-addparam="' + idx + ':100">+100</button>' +
                '<button class="rt-btn" data-addparam="' + idx + ':1000">+1k</button>' +
                '</div></div>';
        }).join("");

        return '' +
            '<div class="rt-section"><h4>Actor Editor</h4>' +
            '<div class="rt-row" style="margin-bottom:10px;">' +
            '<select id="rt-actor-select" class="rt-select">' + opts + '</select>' +
            '<button class="rt-btn primary" data-action="actorLv1">+1 Level</button>' +
            '<button class="rt-btn primary" data-action="actorLv10">+10 Levels</button>' +
            '<button class="rt-btn" data-action="actorHeal">Full HP/MP/TP</button>' +
            '<button class="rt-btn" data-action="actorLearnAll">Learn All Skills</button>' +
            '</div>' +
            '<div class="rt-row" style="margin-bottom:10px;">' +
            '<span class="rt-muted">HP: ' + actor.hp + '/' + actor.mhp + ' | MP: ' + actor.mp + '/' + actor.mmp + ' | EXP: ' + actor.currentExp() + '</span>' +
            '</div>' +
            '<div class="rt-grid">' + paramRows + '</div></div>';
    }

    function renderInventory() {
        var cat = STATE.invCategory;
        var list = cat === "items" ? $dataItems : (cat === "weapons" ? $dataWeapons : $dataArmors);
        var q = STATE.invSearch.toLowerCase();
        var rows = [];

        if (Array.isArray(list)) {
            for (var i = 1; i < list.length; i++) {
                var item = list[i];
                if (!item || !item.name) continue;
                if (q && item.name.toLowerCase().indexOf(q) === -1 && String(item.id) !== q) continue;
                var owned = $gameParty.numItems(item);
                rows.push(
                    '<div class="rt-list-item">' +
                    '<span class="rt-list-name">[' + item.id + '] ' + esc(item.name) + ' <span class="rt-muted">(Owned: ' + owned + ')</span></span>' +
                    '<button class="rt-btn" data-give="' + cat + ':' + item.id + ':1">+1</button>' +
                    '<button class="rt-btn" data-give="' + cat + ':' + item.id + ':10">+10</button>' +
                    '<button class="rt-btn primary" data-give="' + cat + ':' + item.id + ':99">+99</button>' +
                    '</div>'
                );
                if (rows.length >= 100) break;
            }
        }

        return '' +
            '<div class="rt-section"><h4>Gold</h4>' +
            '<div class="rt-row">' +
            '<b>' + $gameParty.gold() + '</b>' +
            '<button class="rt-btn" data-gold="1000">+1k</button>' +
            '<button class="rt-btn" data-gold="100000">+100k</button>' +
            '<button class="rt-btn primary" data-gold="9999999">+9.99M</button>' +
            '<input id="rt-gold-input" class="rt-input" type="number" style="width:120px" value="' + $gameParty.gold() + '" />' +
            '<button class="rt-btn" data-action="setGold">Set</button>' +
            '</div></div>' +
            '<div class="rt-section"><h4>Inventory</h4>' +
            '<div class="rt-row" style="margin-bottom:8px;">' +
            '<button class="rt-btn ' + (cat === "items" ? "primary" : "") + '" data-invcat="items">Items</button>' +
            '<button class="rt-btn ' + (cat === "weapons" ? "primary" : "") + '" data-invcat="weapons">Weapons</button>' +
            '<button class="rt-btn ' + (cat === "armors" ? "primary" : "") + '" data-invcat="armors">Armors</button>' +
            '<input id="rt-inv-search" class="rt-input" style="flex:1" placeholder="Search name or ID..." value="' + esc(STATE.invSearch) + '" />' +
            '<button class="rt-btn danger" data-action="giveAllCat">All +10</button>' +
            '</div>' +
            '<div class="rt-list">' + (rows.join("") || '<div class="rt-muted">No matching entries.</div>') + '</div></div>';
    }

    function renderSwitchesVars() {
        var isSw = STATE.svCategory === "switches";
        var names = isSw ? ($dataSystem.switches || []) : ($dataSystem.variables || []);
        var q = STATE.svSearch.toLowerCase();
        var rows = [];

        for (var i = 1; i < names.length; i++) {
            var name = names[i] || ("#" + i);
            var val = isSw ? $gameSwitches.value(i) : $gameVariables.value(i);
            if (STATE.svOnlyActive && !val) continue;
            if (q && name.toLowerCase().indexOf(q) === -1 && String(i) !== q) continue;

            if (isSw) {
                rows.push(
                    '<div class="rt-list-item">' +
                    '<span class="rt-list-name">[' + i + '] ' + esc(name) + '</span>' +
                    '<button class="rt-btn ' + (val ? "primary" : "") + '" data-sw="' + i + '">' + (val ? "ON" : "OFF") + '</button>' +
                    '</div>'
                );
            } else {
                rows.push(
                    '<div class="rt-list-item">' +
                    '<span class="rt-list-name">[' + i + '] ' + esc(name) + '</span>' +
                    '<input class="rt-input" style="width:110px" data-var-input="' + i + '" value="' + esc(val) + '" />' +
                    '<button class="rt-btn primary" data-var-set="' + i + '">Set</button>' +
                    '</div>'
                );
            }
            if (rows.length >= 120) break;
        }

        return '' +
            '<div class="rt-section"><h4>Switches &amp; Variables</h4>' +
            '<div class="rt-row" style="margin-bottom:8px;">' +
            '<button class="rt-btn ' + (isSw ? "primary" : "") + '" data-svcat="switches">Switches</button>' +
            '<button class="rt-btn ' + (!isSw ? "primary" : "") + '" data-svcat="variables">Variables</button>' +
            '<button class="rt-btn ' + (STATE.svOnlyActive ? "primary" : "") + '" data-action="toggleSvActive">Active Only</button>' +
            '<input id="rt-sv-search" class="rt-input" style="flex:1" placeholder="Filter by ID or name..." value="' + esc(STATE.svSearch) + '" />' +
            '</div>' +
            '<div class="rt-list">' + (rows.join("") || '<div class="rt-muted">No matching entries.</div>') + '</div></div>';
    }

    function renderDebug() {
        var q = STATE.ceSearch.toLowerCase();
        var ceRows = [];
        if (typeof $dataCommonEvents !== "undefined" && Array.isArray($dataCommonEvents)) {
            for (var i = 1; i < $dataCommonEvents.length; i++) {
                var ce = $dataCommonEvents[i];
                if (!ce || !ce.name) continue;
                if (q && ce.name.toLowerCase().indexOf(q) === -1 && String(ce.id) !== q) continue;
                ceRows.push(
                    '<div class="rt-list-item">' +
                    '<span class="rt-list-name">[' + ce.id + '] ' + esc(ce.name) + '</span>' +
                    '<button class="rt-btn primary" data-ce="' + ce.id + '">Run</button>' +
                    '</div>'
                );
                if (ceRows.length >= 80) break;
            }
        }

        return '' +
            '<div class="rt-section"><h4>Common Events</h4>' +
            '<div class="rt-row" style="margin-bottom:8px;">' +
            '<input id="rt-ce-search" class="rt-input" style="flex:1" placeholder="Search common events..." value="' + esc(STATE.ceSearch) + '" />' +
            '</div>' +
            '<div class="rt-list" style="max-height:190px;">' + (ceRows.join("") || '<div class="rt-muted">No matching common events.</div>') + '</div></div>' +
            '<div class="rt-section"><h4>Run JavaScript</h4>' +
            '<div class="rt-row">' +
            '<input id="rt-eval-input" class="rt-input" style="flex:1" placeholder="e.g. $gameParty.gainGold(5000)" />' +
            '<button class="rt-btn primary" data-action="runEval">Execute</button>' +
            '</div></div>';
    }

    function renderContent() {
        if (!contentEl) return;
        if (!ready()) {
            contentEl.innerHTML = '<div class="rt-section">Game data still loading. Start or load a save first.</div>';
            return;
        }
        var focusId = document.activeElement && document.activeElement.id ? document.activeElement.id : null;
        var selStart = document.activeElement && document.activeElement.selectionStart;

        var html = "";
        if (STATE.activeTab === "combat") html = renderCombat();
        else if (STATE.activeTab === "movement") html = renderMovement();
        else if (STATE.activeTab === "party") html = renderParty();
        else if (STATE.activeTab === "inventory") html = renderInventory();
        else if (STATE.activeTab === "switches") html = renderSwitchesVars();
        else if (STATE.activeTab === "debug") html = renderDebug();

        contentEl.innerHTML = html;

        var navBtns = navEl.querySelectorAll(".rt-nav-btn");
        for (var i = 0; i < navBtns.length; i++) {
            navBtns[i].classList.toggle("active", navBtns[i].getAttribute("data-tab") === STATE.activeTab);
        }

        if (focusId) {
            var el = document.getElementById(focusId);
            if (el) {
                el.focus();
                if (typeof selStart === "number" && el.setSelectionRange) {
                    try { el.setSelectionRange(selStart, selStart); } catch (e) {}
                }
            }
        }
    }

    function setOpen(val) {
        STATE.open = !!val;
        if (backdropEl) {
            backdropEl.classList.toggle("open", STATE.open);
        }
        clearGameInput();
        if (STATE.open) {
            renderContent();
        }
    }

    function buildUI() {
        if (document.getElementById("rpgmtools-root")) return;

        var style = document.createElement("style");
        style.textContent = CSS;
        document.head.appendChild(style);

        rootEl = document.createElement("div");
        rootEl.id = "rpgmtools-root";

        var engineName = (typeof Utils !== "undefined" && Utils.RPGMAKER_NAME) ? Utils.RPGMAKER_NAME : "RPGM";

        rootEl.innerHTML = '' +
            (CONFIG.showFloatButton ? '<button id="rpgmtools-fab" title="Hotkey: ' + esc(CONFIG.hotkey) + '">RPGM Tools [' + esc(CONFIG.hotkey) + ']</button>' : '') +
            '<div id="rpgmtools-backdrop">' +
            '  <div id="rpgmtools-modal">' +
            '    <div class="rt-header">' +
            '      <div class="rt-title">RPGM Tools <span class="rt-badge">' + esc(engineName) + '</span> <span id="rt-toast" class="rt-muted" style="transition:opacity .2s;opacity:0;"></span></div>' +
            '      <button class="rt-close" id="rt-close-btn">Close (' + esc(CONFIG.hotkey) + ')</button>' +
            '    </div>' +
            '    <div class="rt-body">' +
            '      <div class="rt-nav" id="rt-nav">' +
            '        <button class="rt-nav-btn" data-tab="combat">Combat</button>' +
            '        <button class="rt-nav-btn" data-tab="movement">World &amp; Teleport</button>' +
            '        <button class="rt-nav-btn" data-tab="party">Party &amp; Stats</button>' +
            '        <button class="rt-nav-btn" data-tab="inventory">Gold &amp; Items</button>' +
            '        <button class="rt-nav-btn" data-tab="switches">Switches &amp; Vars</button>' +
            '        <button class="rt-nav-btn" data-tab="debug">Events &amp; JS</button>' +
            '      </div>' +
            '      <div class="rt-content" id="rt-content"></div>' +
            '    </div>' +
            '  </div>' +
            '</div>';

        document.body.appendChild(rootEl);

        // Stop events inside the overlay from bubbling to RPG Maker's document listeners
        // without calling preventDefault, so Backspace/arrows/clicks/scroll work natively.
        BLOCKED_UI_EVENTS.forEach(function (evName) {
            rootEl.addEventListener(evName, function (e) {
                e.stopPropagation();
            });
        });

        backdropEl = document.getElementById("rpgmtools-backdrop");
        contentEl = document.getElementById("rt-content");
        navEl = document.getElementById("rt-nav");
        toastEl = document.getElementById("rt-toast");

        var fab = document.getElementById("rpgmtools-fab");
        if (fab) fab.addEventListener("click", function () { setOpen(!STATE.open); });
        document.getElementById("rt-close-btn").addEventListener("click", function () { setOpen(false); });
        backdropEl.addEventListener("click", function (e) {
            if (e.target === backdropEl) setOpen(false);
        });

        navEl.addEventListener("click", function (e) {
            var btn = e.target.closest("[data-tab]");
            if (!btn) return;
            STATE.activeTab = btn.getAttribute("data-tab");
            renderContent();
        });

        contentEl.addEventListener("input", function (e) {
            if (e.target.id === "rt-inv-search") { STATE.invSearch = e.target.value; renderContent(); }
            else if (e.target.id === "rt-sv-search") { STATE.svSearch = e.target.value; renderContent(); }
            else if (e.target.id === "rt-map-search") { STATE.mapSearch = e.target.value; renderContent(); }
            else if (e.target.id === "rt-ce-search") { STATE.ceSearch = e.target.value; renderContent(); }
        });

        contentEl.addEventListener("change", function (e) {
            if (e.target.id === "rt-actor-select") {
                STATE.selectedActorId = Number(e.target.value);
                renderContent();
            }
        });

        contentEl.addEventListener("click", function (e) {
            if (!ready()) return;
            var t = e.target.closest("button, [data-toggle]");
            if (!t) return;

            var tog = t.getAttribute("data-toggle");
            if (tog) {
                STATE[tog] = !STATE[tog];
                renderContent();
                return;
            }

            var invCat = t.getAttribute("data-invcat");
            if (invCat) { STATE.invCategory = invCat; renderContent(); return; }

            var svCat = t.getAttribute("data-svcat");
            if (svCat) { STATE.svCategory = svCat; renderContent(); return; }

            var ms = t.getAttribute("data-movespeed");
            if (ms !== null) { STATE.moveSpeedBonus = Number(ms); renderContent(); return; }

            var gs = t.getAttribute("data-gamespeed");
            if (gs !== null) { STATE.gameSpeed = Number(gs); renderContent(); return; }

            var goldDelta = t.getAttribute("data-gold");
            if (goldDelta !== null) {
                $gameParty.gainGold(Number(goldDelta));
                notify("Added " + goldDelta + " Gold");
                renderContent();
                return;
            }

            var give = t.getAttribute("data-give");
            if (give) {
                var p = give.split(":");
                var db = p[0] === "items" ? $dataItems : (p[0] === "weapons" ? $dataWeapons : $dataArmors);
                var obj = db[Number(p[1])];
                if (obj) {
                    $gameParty.gainItem(obj, Number(p[2]));
                    notify("+" + p[2] + " " + obj.name);
                    renderContent();
                }
                return;
            }

            var addParam = t.getAttribute("data-addparam");
            if (addParam) {
                var ap = addParam.split(":");
                var actor = $gameActors.actor(STATE.selectedActorId);
                if (actor) {
                    actor.addParam(Number(ap[0]), Number(ap[1]));
                    notify("Stat increased +" + ap[1]);
                    renderContent();
                }
                return;
            }

            var swId = t.getAttribute("data-sw");
            if (swId) {
                var id = Number(swId);
                $gameSwitches.setValue(id, !$gameSwitches.value(id));
                renderContent();
                return;
            }

            var varSet = t.getAttribute("data-var-set");
            if (varSet) {
                var vid = Number(varSet);
                var inp = contentEl.querySelector('[data-var-input="' + vid + '"]');
                if (inp) {
                    var raw = inp.value;
                    var parsed = (raw !== "" && !isNaN(Number(raw))) ? Number(raw) : raw;
                    $gameVariables.setValue(vid, parsed);
                    notify("Var #" + vid + " = " + parsed);
                }
                return;
            }

            var pickMap = t.getAttribute("data-pick-map");
            if (pickMap) {
                var mapInp = document.getElementById("rt-tp-map");
                if (mapInp) mapInp.value = pickMap;
                return;
            }

            var ceId = t.getAttribute("data-ce");
            if (ceId) {
                $gameTemp.reserveCommonEvent(Number(ceId));
                notify("Queued Common Event #" + ceId);
                return;
            }

            var action = t.getAttribute("data-action");
            if (!action) return;

            if (action === "healAll") {
                $gameParty.members().forEach(function (a) { a.recoverAll(); });
                notify("Party healed");
            } else if (action === "winBattle" && $gameParty.inBattle()) {
                setOpen(false);
                BattleManager.processVictory();
            } else if (action === "escapeBattle" && $gameParty.inBattle()) {
                setOpen(false);
                BattleManager.processAbort();
            } else if (action === "openSave") {
                setOpen(false);
                SceneManager.push(Scene_Save);
            } else if (action === "teleport") {
                var mid = Number(document.getElementById("rt-tp-map").value || 1);
                var tx = Number(document.getElementById("rt-tp-x").value || 0);
                var ty = Number(document.getElementById("rt-tp-y").value || 0);
                setOpen(false);
                $gamePlayer.reserveTransfer(mid, tx, ty, 2, 0);
            } else if (action === "actorLv1" || action === "actorLv10") {
                var a = $gameActors.actor(STATE.selectedActorId);
                if (a) {
                    var count = action === "actorLv1" ? 1 : 10;
                    for (var lv = 0; lv < count; lv++) a.levelUp();
                    a.recoverAll();
                    notify(a.name() + " -> Lv " + a.level);
                    renderContent();
                }
            } else if (action === "actorHeal") {
                var ah = $gameActors.actor(STATE.selectedActorId);
                if (ah) { ah.recoverAll(); ah.setTp(100); notify("Healed " + ah.name()); renderContent(); }
            } else if (action === "actorLearnAll") {
                var al = $gameActors.actor(STATE.selectedActorId);
                if (al && Array.isArray($dataSkills)) {
                    $dataSkills.forEach(function (sk) {
                        if (sk && sk.id && sk.name) al.learnSkill(sk.id);
                    });
                    notify("Learned all skills");
                }
            } else if (action === "setGold") {
                var gVal = Number(document.getElementById("rt-gold-input").value || 0);
                $gameParty._gold = Math.max(0, gVal);
                notify("Gold set to " + $gameParty._gold);
                renderContent();
            } else if (action === "giveAllCat") {
                var dbAll = STATE.invCategory === "items" ? $dataItems : (STATE.invCategory === "weapons" ? $dataWeapons : $dataArmors);
                var added = 0;
                if (Array.isArray(dbAll)) {
                    dbAll.forEach(function (it) {
                        if (it && it.name) { $gameParty.gainItem(it, 10); added++; }
                    });
                }
                notify("Added +10 to " + added + " entries");
                renderContent();
            } else if (action === "toggleSvActive") {
                STATE.svOnlyActive = !STATE.svOnlyActive;
                renderContent();
            } else if (action === "runEval") {
                var code = (document.getElementById("rt-eval-input").value || "").trim();
                if (code) {
                    try {
                        var res = (0, eval)(code);
                        notify("OK: " + String(res));
                        renderContent();
                    } catch (err) {
                        notify("Err: " + err.message);
                    }
                }
            }
        });
    }

    window.addEventListener("keydown", function (e) {
        if (isHotkeyEvent(e)) {
            e.preventDefault();
            e.stopPropagation();
            if (!document.getElementById("rpgmtools-root")) buildUI();
            setOpen(!STATE.open);
        } else if (e.key === "Escape" && STATE.open) {
            e.preventDefault();
            e.stopPropagation();
            setOpen(false);
        } else if (STATE.open && !isInsideRoot(e.target)) {
            e.stopPropagation();
        }
    }, true);

    BLOCKED_UI_EVENTS.forEach(function (evName) {
        if (evName === "keydown") return;
        window.addEventListener(evName, function (e) {
            if (STATE.open && !isInsideRoot(e.target)) {
                e.stopPropagation();
            }
        }, true);
    });

    function bootstrap() {
        installHooks();
        if (document.body) {
            buildUI();
        } else {
            window.addEventListener("DOMContentLoaded", function () {
                installHooks();
                buildUI();
            });
        }
    }

    bootstrap();
})();
