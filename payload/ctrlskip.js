/*:
 * @plugindesc RPGM Tools Ctrl Dialogue Skip - Hold Ctrl to skip MV & MZ dialogue
 * @target MZ
 * @author rpgmtools
 */

(function () {
    "use strict";

    if (window.__RPGMTOOLS_CTRLSKIP_LOADED__) {
        return;
    }
    window.__RPGMTOOLS_CTRLSKIP_LOADED__ = true;

    var ctrlState = { left: false, right: false, other: false };

    function setCtrlState(e, down) {
        if (e.code === "ControlLeft") {
            ctrlState.left = down;
        } else if (e.code === "ControlRight") {
            ctrlState.right = down;
        } else if (e.key === "Control" || e.keyCode === 17) {
            ctrlState.other = down;
        } else if (!e.ctrlKey && !down) {
            resetCtrlState();
        }
    }

    function resetCtrlState() {
        ctrlState.left = false;
        ctrlState.right = false;
        ctrlState.other = false;
    }

    function isTextInputFocused() {
        var el = document.activeElement;
        if (!el) return false;
        var tag = (el.tagName || "").toUpperCase();
        return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || !!el.isContentEditable;
    }

    function isOverlayOpen() {
        var backdrop = document.getElementById("rpgmtools-backdrop");
        return !!(backdrop && backdrop.classList && backdrop.classList.contains("open"));
    }

    function isSkipping() {
        if (!(ctrlState.left || ctrlState.right || ctrlState.other)) return false;
        if (isTextInputFocused() || isOverlayOpen()) return false;
        return true;
    }

    function isAnySubActive(win) {
        return !!(win && win.isAnySubWindowActive && win.isAnySubWindowActive());
    }

    function isInteractiveMessage() {
        if (typeof $gameMessage === "undefined" || !$gameMessage) return false;
        return !!(
            ($gameMessage.isChoice && $gameMessage.isChoice()) ||
            ($gameMessage.isNumberInput && $gameMessage.isNumberInput()) ||
            ($gameMessage.isItemChoice && $gameMessage.isItemChoice())
        );
    }

    window.addEventListener("keydown", function (e) { setCtrlState(e, true); }, true);
    window.addEventListener("keyup", function (e) { setCtrlState(e, false); }, true);
    window.addEventListener("blur", resetCtrlState);
    document.addEventListener("visibilitychange", function () {
        if (document.hidden) resetCtrlState();
    });

    function installHooks() {
        if (window.__RPGMTOOLS_CTRLSKIP_HOOKED__) return;
        if (typeof Window_Message === "undefined" || !Window_Message.prototype) return;
        window.__RPGMTOOLS_CTRLSKIP_HOOKED__ = true;

        var wm = Window_Message.prototype;

        if (wm.updateShowFast) {
            var _updateShowFast = wm.updateShowFast;
            wm.updateShowFast = function () {
                if (isSkipping() && !isAnySubActive(this)) {
                    this._showFast = true;
                    this._lineShowFast = true;
                }
                return _updateShowFast.call(this);
            };
        }

        if (wm.updateWait) {
            var _updateWait = wm.updateWait;
            wm.updateWait = function () {
                if (isSkipping() && this._waitCount > 0 && !isAnySubActive(this)) {
                    this._waitCount = 0;
                }
                return _updateWait.call(this);
            };
        }

        if (wm.updateInput) {
            var _updateInput = wm.updateInput;
            wm.updateInput = function () {
                if (isSkipping() && this.pause && !isAnySubActive(this) && !isInteractiveMessage()) {
                    this.pause = false;
                    if (!this._textState) {
                        this.terminateMessage();
                    }
                    return true;
                }
                return _updateInput.call(this);
            };
        }

        if (wm.updateOpen) {
            var _updateOpen = wm.updateOpen;
            wm.updateOpen = function () {
                if (this._opening && isSkipping()) {
                    this.openness = 255;
                }
                return _updateOpen.call(this);
            };
        }

        if (wm.updateClose) {
            var _updateClose = wm.updateClose;
            wm.updateClose = function () {
                if (this._closing && isSkipping()) {
                    this.openness = 0;
                }
                return _updateClose.call(this);
            };
        }

        if (typeof Window_ScrollText !== "undefined" && Window_ScrollText.prototype && Window_ScrollText.prototype.isFastForward) {
            var _isFastForward = Window_ScrollText.prototype.isFastForward;
            Window_ScrollText.prototype.isFastForward = function () {
                if (isSkipping()) return true;
                return _isFastForward.call(this);
            };
        }
    }

    installHooks();
    if (!window.__RPGMTOOLS_CTRLSKIP_HOOKED__) {
        window.addEventListener("DOMContentLoaded", installHooks);
        window.addEventListener("load", installHooks);
    }
})();
