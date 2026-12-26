#!/usr/bin/env python3
"""What Home's keys ask of its page and groups (#5703), beside app/appkeys_test.py, which holds the shared ones to their
meaning: `.github/ci/check.py --test plugins/home/ownkeys_test.py`. The whole window offscreen, with a spy in the place
of what the keys call, so each key is pressed among cards and in rows, on what can be dimmed and what can't, and with
Claude over the page, and no real thing has to be there."""
import json
import re
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from drag_test import put_rooms, run_window  # noqa: E402

CALLS = (r"\b(page\.(?:move|ends|unfold|activate|step)|edits\.(?:add|remove|rename|turn|tint|widen|openMenu|move|moveAlong|moveSection)"
         r"|store\.switchRoom|claude\.(?:turn|focusForward)|win\.(?:showClaude|turnSidebar|newRoom|quit))\(")

KEYS = ["j", "k", "h", "l", "o", "g", "G", "a", "m", "n", "r", "d", "s", "x", "c", "v", "p", "t", "w", "-", "+", "=", "1", "2", "9", "/",
        "Up", "Down", "Left", "Right", "Return", "Enter", "Escape", "Tab", "Home", "End", "Delete", "Space", "F2", "Backspace",
        "shift+Left", "shift+Right", "shift+Up", "shift+Down", "shift+Backtab", "alt+Up", "alt+Down",
        "ctrl+Up", "ctrl+Down", "meta+Up", "meta+Down", "meta+Left", "meta+Right", "ctrl+Backspace", "meta+Backspace", "ctrl+Z", "meta+Z", "ctrl+shift+Z", "ctrl+N", "ctrl+shift+N", "ctrl+B",
        "ctrl+J", "ctrl+Q", "ctrl+A", "ctrl+F", "ctrl+R", "ctrl+C"]

DRIVER = r"""
    QtObject {
        id: spy
        property var calls: []
        property bool covered: false
        property bool cards: false
        property bool steps: false
        property bool moves: true       // whether there is one that way
        function call(name, ...args) {
            calls.push([name.split(".")[1], ...args.filter(a => typeof a === "number" || typeof a === "boolean")].join(" "))
            return moves
        }
    }
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "ownkeys"; parent: content.parent
        function press(chord) {
            const parts = chord.length > 1 ? chord.split("+") : [chord], name = parts.pop()
            let mods = Qt.NoModifier
            for (const m of parts) mods |= { ctrl: Qt.ControlModifier, meta: Qt.MetaModifier, shift: Qt.ShiftModifier, alt: Qt.AltModifier }[m]
            if (name.length > 1 || mods) keyClick(Qt["Key_" + name], mods)
            else keyClick(name, /[A-Z]/.test(name) ? Qt.ShiftModifier : mods)
        }
        function did(state, act) {
            win.pickRoom("cards"); win.inPage = state.page; keys.forceActiveFocus()
            spy.covered = !!state.covered; spy.cards = !!state.cards; spy.steps = !!state.steps; spy.moves = !state.edge
            spy.calls = []
            act()
            const out = spy.calls.slice()
            if (win.inPage !== state.page) out.push(win.inPage ? "to the page" : "to the groups")
            if (win.room.id !== "cards") out.push("group " + win.room.id)
            if (sheet.shown) { out.push("sheet"); sheet.shown = false }
            return out.join(", ")
        }
        function held(key, text) {
            shared.pressed({ key: key, text: text, modifiers: 0, isAutoRepeat: true, accepted: false })
        }
        function until(f, what) { for (const end = Date.now() + 30000; !f(); wait(30)) if (Date.now() > end) throw new Error("never came: " + what) }
        function go() {
            const out = {}
            try {
                until(() => store.loaded && page.places.length, "a page")
                const states = STATES
                for (const name in states) {
                    out[name] = {}
                    // j first lets go of a g that waits for its second
                    for (const k of KEYS) { const got = did(states[name], () => press(k)); if (got) out[name][k] = got; did(states[name], () => press("Up")) }
                    const pair = did(states[name], () => { Tokens.together = 1; press("g"); press("g"); Tokens.together = 0 }); if (pair) out[name].gg = pair
                    const help = did(states[name], () => press("?")); if (help) out[name]["?"] = help
                }
                // From Claude's field: ⌘Z is the page's while nothing is written there, and no other key takes from the page
                win.claudeShown = true; claude.focusForward()
                until(() => TextKeys.typing(keys.Window.activeFocusItem), "Claude's field")
                const field = k => { spy.calls = []; press(k); return spy.calls.join(", ") }
                spy.covered = false
                out.field = [field("meta+Z"), field("ctrl+Backspace"), field("ctrl+Down"), field("j"), claude.draft, field("meta+Z"), field("ctrl+N")]
                win.claudeShown = false
                if (HELD) out.held = [[Qt.Key_J, "j"], [Qt.Key_H, "h"], [Qt.Key_Right, ""], [Qt.Key_Minus, "-"], [Qt.Key_Space, " "], [Qt.Key_Return, ""],
                                      [Qt.Key_D, "d"], [Qt.Key_A, "a"]].map(k => did({ page: true, steps: true }, () => held(...k)))
            } catch (e) { out.error = String(e) + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""


def spied(shell):
    shell = re.sub(CALLS + r"(\)?)", lambda m: 'spy.call("%s"%s' % (m[1], ")" if m[2] else ", "), shell)
    for a, b in (("win.covered", "spy.covered"), ("page.inCards", "spy.cards"), ("page.steps", "spy.steps")):
        shell = shell.replace(a, b)
    return shell


def pressed(states, change=lambda shell: shell, held=True):
    put_rooms()
    driver = DRIVER.replace("STATES", json.dumps(states)).replace("KEYS", json.dumps(KEYS)).replace("HELD", json.dumps(held))
    return run_window(driver, imports='import "kit/KeyTokens.js" as Tokens\n', change=lambda shell: spied(change(shell)))


ANYWHERE = {"ctrl+Z": "turn true", "meta+Z": "turn true", "ctrl+shift+Z": "turn false", "ctrl+N": "add", "ctrl+shift+N": "newRoom",
            "ctrl+B": "turnSidebar", "ctrl+J": "turn false", "ctrl+Q": "quit", "?": "sheet"}
BOTH = {**ANYWHERE, "1": "group rows", "9": "group hall", "ctrl+Up": "group rows", "ctrl+Down": "group hall", "a": "switchRoom", "m": "openMenu",
        "n": "add", "r": "rename", "F2": "rename", "d": "remove", "Delete": "remove", "ctrl+Backspace": "remove", "meta+Backspace": "remove",
        "alt+Up": "move -1", "alt+Down": "move 1"}
GROUPS = {**BOTH, **dict.fromkeys(("k", "Up", "shift+Up", "Home", "gg"), "group rows"), **dict.fromkeys(("j", "Down", "shift+Down", "End", "G"), "group hall"),
          **dict.fromkeys(("l", "o", "Right", "Return", "Enter", "Tab", "shift+Backtab"), "to the page")}
PAGE = {**BOTH, **dict.fromkeys(("k", "Up", "shift+Up"), "move 0 -1"), **dict.fromkeys(("j", "Down", "shift+Down"), "move 0 1"),
        **dict.fromkeys(("h", "Left"), "move -1 0"), **dict.fromkeys(("l", "Right"), "move 1 0"), **dict.fromkeys(("Home", "gg"), "ends false"),
        **dict.fromkeys(("End", "G"), "ends true"), **dict.fromkeys(("Return", "Enter", "Space"), "activate"),
        **dict.fromkeys(("Escape", "Tab", "shift+Backtab"), "to the groups"), "o": "unfold", "t": "tint", "w": "widen",
        "-": "step -1 false", "+": "step 1 false", "=": "step 1 false", "shift+Left": "step -1 true", "shift+Right": "step 1 true"}
COVERED = {**ANYWHERE, "Return": "focusForward", "Enter": "focusForward", "Escape": "showClaude false"}
AWAY = "move -1 0, to the groups"

# A place on the page, what is picked there, and what each key does; a key not named does nothing
WANT = {
    "groups": ({"page": False}, GROUPS),
    "cards": ({"page": True, "cards": True, "steps": True}, PAGE),
    "the last card": ({"page": True, "cards": True, "steps": True, "edge": True}, {**PAGE, "h": AWAY, "Left": AWAY}),
    "rows": ({"page": True, "steps": True}, {**PAGE, "Left": "step -1 false", "Right": "step 1 false"}),
    "a row with nothing to set": ({"page": True}, PAGE),
    "one with none beside": ({"page": True, "edge": True}, {**PAGE, "h": AWAY, "l": "move 1 0, unfold"}),
    "the page under Claude": ({"page": True, "covered": True}, COVERED),
    "the groups under Claude": ({"page": False, "covered": True}, COVERED),
}


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class OwnKeys(unittest.TestCase):
    def test_keys(self):
        self.maxDiff = None
        got, log = pressed({name: state for name, (state, _) in WANT.items()})
        self.assertTrue(got, log[-4000:])
        self.assertNotIn("error", got, log[-2000:])
        for name, (_, want) in WANT.items():
            self.assertEqual(got[name], want, name)
        self.assertEqual(got["field"], ["turn true", "", "", "", "j", "", "add"])
        # What moves or steps goes on while held; what switches, removes or turns doesn't
        self.assertEqual(got["held"], ["move 0 1", "move -1 0", "step 1 false", "step -1 false", "", "", "", ""])
        self.assertNotIn("AppKeys: ", log)


if __name__ == "__main__":
    unittest.main()
