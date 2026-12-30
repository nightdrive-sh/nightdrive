#!/usr/bin/env python3
"""What each of Tasks' keys does (#5691), beside appkeys_test.py, which holds the shared ones to their meaning: in the list, the
sidebar, Quick tasks, a task's page and the tasks inside it, the message fields, a narrow window and a task's own window. Each
key is pressed from the same state, on made-up tasks; what it asks for (a change, a menu, a session) is written down in place
of being done, so nothing moves. APPKEYS_ROOT: another checkout's app, `--table`: what they did."""
import json
import os
import re
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
sys.path.insert(0, str(ROOT / "plugins/tasks/app"))
import appkeys  # noqa: E402
import appkeys_test  # noqa: E402

HERE = Path(os.environ.get("APPKEYS_ROOT") or ROOT)
APP = "plugins/tasks/app/"
KIT = "config/quickshell/kit/"
# What the keys ask for, by file: said, not done
ASKED = {
    "shell.qml": "focusPm startPm openWindow openActions openSettings openSearch load stepHistory",
    "TaskWindow.qml": "load back",
    "TaskPage.qml": "editNote toggleNote focusMessage focusForward threadToEnd pasteFiles turnClaude",
    "TaskEdits.qml": "rename finish toggleDoneAll acknowledge trash trashAll add copyNumber copyNote togglePriority later",
    "TaskRuns.qml": "enterKey start startAll terminal tryIt land",
    "ListEdits.qml": "create rename remove",
    "UndoSteps.qml": "undo",
    "CutTasks.qml": "cut paste",
    "Reorder.qml": "step",
    "ProjectPins.qml": "toggle step",
    "InnerFold.qml": "toggle",
    "JumpMenu.qml": "newTask",
    "AppGoTo.qml": "show",
    "QuickData.qml": "open run clear",
    "DueMenu.qml": "open",
    "DuePanel.qml": "open",
    "KindMenu.qml": "pick pickFilter",
    "AskMenu.qml": "open",
}
# In the program's one copy of a library: whether the keys' work is written down now, and what has been
SAID = r"""
var on = false
var asked = []
function word(a) {
    if (Array.isArray(a)) return a.map(word).join(",")
    if (a === null) return "none"
    if (typeof a !== "object") return typeof a === "function" || a === undefined || a === "" ? "" : String(a)
    return a.number ? "#" + a.number : a.title || a.name || ""
}
function said(what, args) {
    if (!on) return false
    asked.push([what].concat(Array.from(args).map(word).filter(w => w)).join(" "))
    return true
}
"""
EACH = r"""
        // What each of keys changes from place, by the key: all of it happens at once, as nothing asked for is done
        function did(place: string, keys: string): string {
            const out = {}
            for (const chord of keys.split(" ")) {
                put(place)
                const was = JSON.parse(state())
                const typed = chord === "gg" ? ["g", "g"] : [chord]
                if (PRESS.type) PRESS.type(typed); else typed.forEach(k => PRESS.press(k))     // an older APPKEYS_ROOT has no type()
                const now = JSON.parse(state()), d = {}
                for (const k in now) if (JSON.stringify(now[k]) !== JSON.stringify(was[k])) d[k] = now[k]
                if (Object.keys(d).length) out[chord] = d
            }
            return JSON.stringify(out)
        }
"""
PROBE = r"""
        IpcHandler {
            target: "probe"
            function put(text: string): void {
                const s = JSON.parse(text), f = keyRoot.Window.activeFocusItem
                Said.on = false
                if (f && f !== keyRoot && f.readOnly === false) f.text = ""
                toast.hide(); markSet.clear(); cutTasks.own = {}; kindMenu.filter = ""
                pmPane.made().endAsking = false     // closed first: the question takes the focus as it shows
                win.searching = false; win.query = ""; win.sidebarChoice = null; win.pmChoice = s.pm === undefined ? null : s.pm
                if (win.pmKept !== undefined) win.pmKept = null
                win.openId = ""; win.sideOpen = false
                win.source = win.sources.findIndex(x => x.name === (s.view || "Today"))
                quickData.all = [{ id: "q1", title: "One", kind: "notification", cmd: "true" }, { id: "q2", title: "Two", kind: "notification" },
                                 { id: "q3", title: "Three", kind: "notification", cmd: "true" }]
                quickData.current = s.view === "Quick tasks" ? s.at : -1
                if (s.words) { win.searching = true; win.query = s.words }
                win.current = s.at === undefined ? -1 : s.at; win.keys = s.at !== undefined
                if (s.open) win.openId = win.tasks.find(t => t.number === s.open).id
                win.pane = "list"
                taskPage.made().pane = 0
                win.keysBack()
                for (const i of s.marks || []) markSet.toggleAt(i)
                if (s.cut) cutTasks.own = { [win.tasks.find(t => t.number === 5).id]: true }
                const inner = win.find(taskPage, i => i.pickAt !== undefined)
                if (inner && s.open) inner.pickAt(s.inside === undefined ? -1 : s.inside)
                if (s.side) { if (win.narrow) win.sideOpen = true; win.pane = "side" }
                if (s.field) (s.open ? taskPage : pmPane).focusForward()
                if (s.note) taskPage.editNote()
                if (s.card) taskPage.forceActiveFocus()
                pmPane.made().endAsking = !!s.ending
                if (s.search) taskList.searchBar.focusField()
                panels.parts.settings.made().visible = !!s.settings
                if (s.settings) panels.parts.settings.item.forceActiveFocus()
                if (s.menu) priorityMenu.open(null, [{ text: "High", id: "normal" }, { text: "Low", id: "normal" }])
                else if (priorityMenu.shown) priorityMenu.close()
                sheet.shown = !!s.sheet
                Said.asked = []; Said.on = true
            }
            function state(): string {
                const f = keyRoot.Window.activeFocusItem, inner = win.openTask ? win.find(taskPage, i => i.pickAt !== undefined) : null
                return JSON.stringify({ asked: Said.asked, view: win.view.name || "", at: win.keys ? win.current : -1, side: win.pane === "side",
                    open: win.openTask ? win.openTask.number : 0, inside: inner ? inner.picked : -1, quick: quickData.current,
                    marks: markSet.count, cut: cutTasks.count, folders: win.sidebarShown, pm: win.pmShown, sheet: sheet.shown,
                    menu: priorityMenu.shown || panels.parts.settings.item.visible,
                    on: f === keyRoot ? "keys" : taskPage.writing ? "note" : taskPage.messaging ? "message" : pmPane.typing ? "pm" : f && f.readOnly === false ? "field" : "",
                    typed: f && f.readOnly === false ? (taskPage.writing ? "" : String(f.text)) : "", toast: toast.shown ? toast.text : "" })
            }
            EACH
            function apart(): void { taskWindows.open(win.tasks.find(t => t.number === 1)) }
        }
        function find(item, test) {
            if (test(item)) return item
            for (const ch of item.children) { const f = find(ch, test); if (f) return f }
            return null
        }
"""
# In a task's own window: keys pressed there, its Shortcuts its own
APART_PROBE = r"""
    AppTestProbe { id: probe }
    IpcHandler {
        target: "apart"
        function put(text: string): void {
            const s = JSON.parse(text), f = keyRoot.Window.activeFocusItem
            Said.on = false
            probe.Window.window.requestActivate()
            if (f && f !== keyRoot && f.readOnly === false) f.text = ""
            tw.trail = s.trail ? [tw.tasks.find(t => t.number === 2).id] : []
            const inner = main.find(taskPage, i => i.pickAt !== undefined)
            tw.openId = tw.tasks.find(t => t.number === 1).id
            inner.pickAt(s.inside === undefined ? -1 : s.inside)
            tw.keysBack()
            if (s.field) taskPage.focusForward()
            sheet.shown = !!s.sheet
            Said.asked = []; Said.on = true
        }
        function state(): string {
            const f = keyRoot.Window.activeFocusItem, inner = main.find(taskPage, i => i.pickAt !== undefined)
            return JSON.stringify({ asked: Said.asked, open: tw.openTask ? tw.openTask.number : 0, inside: inner.picked, sheet: sheet.shown, visible: tw.visible,
                on: f === keyRoot ? "keys" : taskPage.messaging ? "message" : "", typed: f && f.readOnly === false ? String(f.text) : "" })
        }
        EACH
    }
"""


def stand_ins(apart):
    out = {KIT + "AppTestProbe.js": (HERE / KIT / "AppTestProbe.js").read_text() + SAID}
    for name, names in ASKED.items():
        path = (KIT if name.startswith("App") else APP) + name
        text = (HERE / path).read_text()
        for f in names.split():
            text, n = re.subn(r"^(\s*function %s\(.*?\) \{)" % f, r'\1 if (Said.said("%s %s", arguments)) return true;' % (name[:-4], f),
                              text, count=1, flags=re.M)
            assert n == 1, (name, f)
        out[path] = 'import "%sAppTestProbe.js" as Said\n' % ("" if path.startswith(KIT) else "kit/") + text
    shell, window, keys = APP + "shell.qml", APP + "TaskWindow.qml", KIT + "AppTestKeys.qml"
    mark = "AppTestKeys {}"
    assert mark in out[shell] and mark in out[window]
    out[shell] = out[shell].replace(mark, PROBE.replace("EACH", EACH.replace("PRESS", "testKeys.probe")) + "        AppTestKeys { id: testKeys }", 1)
    out[window] = "import Quickshell.Io\n" + out[window].replace(mark, APART_PROBE.replace("EACH", EACH.replace("PRESS", "probe")) + "    //", 1)
    text = (HERE / keys).read_text().replace("Loader { active: keys.testwin",
                                             "readonly property alias probe: loader.item\n    Loader { id: loader; active: keys.testwin")
    # A task's own window has only its own Shortcuts, as on the desktop: AppTestKeys gives the program's to each
    out[keys] = text.replace("if (testwin && Window.contentItem) widen(Window.contentItem, 0)", "") if apart else text
    return out


KEYS = ("j k h l o g G t n r d s x c v p e a f m i w b z u 1 2 7 9 / ? ! J K N O P S M A C T W Up Down Left Right Return Tab Home End Delete "
        "BackSpace F2 Space Prior Next shift+Up shift+Down shift+Tab shift+Return alt+Up alt+Down alt+Left alt+Right ctrl+Up ctrl+Down meta+Up "
        "ctrl+BackSpace meta+BackSpace ctrl+Delete ctrl+n meta+n ctrl+shift+n ctrl+f meta+f ctrl+b meta+b ctrl+j meta+j ctrl+r ctrl+k meta+k "
        "ctrl+z meta+z ctrl+a meta+a ctrl+c meta+c ctrl+Insert ctrl+x ctrl+v meta+v shift+Insert ctrl+, ctrl+q ctrl+d ctrl+shift+d ctrl+l "
        "ctrl+End ctrl+? shift+Left shift+Home shift+Prior shift+Delete shift+Escape gg Escape").split()
# In a text a letter is written: one stands for them all
TEXT = [k for k in KEYS if len(k) > 1 or k in "j?1"]
# Where little differs from the list, the page or the sidebar: the keys that may, and some that mustn't
FEW = ("j s d v m a J O 7 ? / Up Down Return Tab shift+Tab Space Next alt+Up ctrl+Up meta+BackSpace ctrl+n ctrl+f ctrl+b ctrl+j ctrl+r ctrl+k "
       "ctrl+z ctrl+a ctrl+c shift+Insert ctrl+, ctrl+q ctrl+d ctrl+shift+d ctrl+l ctrl+End ctrl+? gg Escape").split()
# A place: the window's width, how it is put and its keys, if not all
PLACES = {
    "list": (1500, {"at": 1}),
    "list, none picked": (1500, {}, FEW),
    "project": (1500, {"view": "Plain", "at": 1}),
    "project's last": (1500, {"view": "Plain", "at": 4}, FEW),
    "project, no manager": (1500, {"view": "Plain", "at": 4, "pm": False}, FEW),
    "empty project": (1500, {"view": "Other"}, FEW),
    "marked": (1500, {"view": "Plain", "at": 1, "marks": [2, 3]}, FEW),
    "cut": (1500, {"view": "Plain", "at": 1, "cut": True}, FEW),
    "searched": (1500, {"words": "r", "at": 1}, FEW),
    "quick": (1500, {"view": "Quick tasks", "at": 1}),
    "quick, a command": (1500, {"view": "Quick tasks", "at": 0}, ["r", "F2"]),
    "sidebar": (1500, {"at": 1, "side": True}),
    "sidebar's project": (1500, {"view": "Plain", "side": True}, [*FEW, "M"]),
    "sidebar by a page": (1500, {"view": "Plain", "at": 0, "open": 1, "side": True}, FEW),
    "page": (1500, {"at": 1, "open": 2}),
    "page, tasks inside": (1500, {"at": 0, "open": 1}, FEW),
    "page, one inside picked": (1500, {"at": 0, "open": 1, "inside": 1}, [*FEW, "k", "h", "l", "o", "Left", "shift+Return"]),
    "page's field": (1500, {"at": 1, "open": 2, "field": True}, TEXT),
    "page's note": (1500, {"at": 1, "open": 2, "note": True}, TEXT),
    "manager's field": (1500, {"view": "Plain", "at": 1, "field": True}, TEXT),
    "manager's field, sidebar": (1500, {"view": "Plain", "side": True, "field": True}, TEXT),
    # Claude's card has the focus, and passes on what isn't its own: any item of the page's stands for it
    "page's card": (1500, {"at": 1, "open": 2, "card": True}, FEW),
    "manager's question": (1500, {"view": "Plain", "at": 1, "ending": True}, [k for k in FEW if k not in ("Return", "Escape")]),
    "search's field": (1500, {"words": "r", "search": True}, TEXT),
    "settings": (1500, {"at": 1, "settings": True}, FEW),
    "a menu": (1500, {"at": 1, "open": 2, "menu": True}, TEXT),
    "narrow list": (560, {"view": "Plain", "at": 1}, FEW),
    "narrow sidebar": (560, {"view": "Plain", "at": 1, "side": True}, FEW),
    "narrow page": (560, {"at": 1, "open": 2}, FEW),
    "sheet": (1500, {"at": 1, "sheet": True}, FEW),
    "sheet, sidebar": (1500, {"at": 1, "side": True, "sheet": True}, FEW),
    "sheet, page": (1500, {"at": 1, "open": 2, "sheet": True}, FEW),
    "sheet, field": (1500, {"at": 1, "open": 2, "field": True, "sheet": True}, TEXT),
}
APARTS = {
    "window": ({},),
    "window, one inside picked": ({"inside": 0}, [*FEW, "h", "l", "shift+Return"]),
    "window after another": ({"trail": True}, [*FEW, "h", "BackSpace"]),
    "window's field": ({"field": True}, TEXT),
    "window's sheet": ({"sheet": True}, FEW),
}

# What each key changes in a place, as in the base but for the keys named; one that is in neither does nothing
LIST = {
    "j Down": {"at": 2}, "k Up Home Prior gg": {"at": 0}, "h Left Tab shift+Tab": {"side": True}, "l o Right Return": {"open": 2},
    "G End Next": {"at": 4}, "t": {"asked": ["TaskRuns tryIt #2 none"]}, "n ctrl+n meta+n": {"asked": ["JumpMenu newTask"]},
    "r F2": {"asked": ["TaskEdits rename #2"]}, "d Delete ctrl+BackSpace meta+BackSpace ctrl+Delete": {"asked": ["TaskEdits trash #2"]},
    "s": {"at": 2, "marks": 1}, "x ctrl+x": {"asked": ["CutTasks cut #2"]}, "c ctrl+c meta+c ctrl+Insert": {"asked": ["TaskEdits copyNumber #2"]},
    "v p ctrl+v meta+v shift+Insert": {"asked": ["CutTasks paste"]}, "e": {"asked": ["TaskPage editNote"], "open": 2},
    "a": {"asked": ["AskMenu open #2"]}, "f": {"asked": ["KindMenu pickFilter"]}, "m i": {"asked": ["shell focusPm"]},
    "1": {"view": "Needs you", "at": -1}, "2": {"view": "Quick tasks", "at": -1}, "7": {"view": "Plain", "at": -1, "pm": True},
    "w": {"asked": ["DueMenu open #2"]}, "b": {"asked": ["KindMenu pick #2"]}, "z": {"asked": ["TaskEdits later #2"]},
    "/ ctrl+f meta+f": {"asked": ["shell openSearch"]}, "? ctrl+?": {"sheet": True}, "!": {"asked": ["TaskEdits togglePriority #2"]},
    "J shift+Down": {"at": 2, "marks": 2}, "K shift+Up": {"at": 0, "marks": 2}, "N ctrl+shift+n": {"asked": ["ListEdits create"]},
    "O": {"asked": ["shell openWindow #2"]}, "P": {"asked": ["TaskRuns start plan"], "open": 2}, "S": {"asked": ["shell startPm"]},
    "A": {"asked": ["shell openActions"]}, "C": {"asked": ["TaskEdits copyNote #2"]}, "T": {"asked": ["TaskRuns terminal #2"]},
    "W": {"asked": ["DuePanel open #2"]}, "Space": {"asked": ["InnerFold toggle #2"]}, "shift+Return": {"asked": ["TaskRuns start do #2"]},
    "alt+Up": {"asked": ["Reorder step -1"]}, "alt+Down": {"asked": ["Reorder step 1"]}, "alt+Left": {"asked": ["shell stepHistory -1"]},
    "alt+Right": {"asked": ["shell stepHistory 1"]}, "ctrl+Up meta+Up": {"view": "Running", "at": -1}, "ctrl+Down": {"view": "Upcoming", "at": -1},
    "ctrl+b meta+b": {"folders": False}, "ctrl+r": {"asked": ["shell load"]}, "ctrl+k meta+k": {"asked": ["AppGoTo show"]},
    "ctrl+z meta+z": {"asked": ["UndoSteps undo"]}, "ctrl+a meta+a": {"marks": 5}, "ctrl+,": {"asked": ["shell openSettings"]},
    "ctrl+d": {"asked": ["TaskEdits finish #2"]}, "ctrl+shift+d": {"asked": ["TaskEdits acknowledge #2"]},
    "ctrl+l": {"toast": "#2 has nothing waiting to land"}
}
SIDE = {
    "j Down shift+Down ctrl+Down": {"view": "Upcoming", "at": -1}, "k Up shift+Up ctrl+Up meta+Up": {"view": "Running", "at": -1},
    "h l o Left Right Return Tab shift+Tab shift+Return Escape": {"side": False}, "G End": {"view": "Done", "at": -1},
    "n ctrl+n meta+n": {"asked": ["JumpMenu newTask"]}, "r F2": {"asked": ["ListEdits rename Today"]},
    "d Delete ctrl+BackSpace meta+BackSpace ctrl+Delete": {"asked": ["ListEdits remove Today"]}, "a N ctrl+shift+n": {"asked": ["ListEdits create"]},
    "m i": {"asked": ["shell focusPm"]}, "1 Home gg": {"view": "Needs you", "at": -1}, "2": {"view": "Quick tasks", "at": -1},
    "7": {"view": "Plain", "at": -1, "pm": True}, "/ ctrl+f meta+f": {"asked": ["shell openSearch"]}, "? ctrl+?": {"sheet": True},
    "A": {"asked": ["shell openActions"], "side": False}, "Space": {"asked": ["ProjectPins toggle"]}, "alt+Up": {"asked": ["ProjectPins step -1"]},
    "alt+Down": {"asked": ["ProjectPins step 1"]}, "alt+Left": {"asked": ["shell stepHistory -1"]}, "alt+Right": {"asked": ["shell stepHistory 1"]},
    "ctrl+b meta+b": {"side": False, "folders": False}, "ctrl+r": {"asked": ["shell load"]}, "ctrl+k meta+k": {"asked": ["AppGoTo show"]},
    "ctrl+z meta+z": {"asked": ["UndoSteps undo"]}, "ctrl+c meta+c ctrl+Insert": {"asked": ["TaskEdits copyNumber #2"]},
    "ctrl+,": {"asked": ["shell openSettings"]}
}
PAGE = {
    "h Left BackSpace Escape": {"open": 0}, "l Right": {"asked": ["TaskPage focusForward"]}, "t": {"asked": ["TaskRuns tryIt"]},
    "n ctrl+n meta+n": {"asked": ["JumpMenu newTask"]}, "r F2": {"asked": ["TaskEdits rename #2"]},
    "d Delete ctrl+BackSpace meta+BackSpace ctrl+Delete": {"asked": ["TaskEdits trash #2"]}, "x ctrl+x": {"asked": ["CutTasks cut #2"]},
    "c ctrl+c meta+c ctrl+Insert": {"asked": ["TaskEdits copyNumber #2"]}, "v p": {"asked": ["CutTasks paste"]},
    "e": {"asked": ["TaskPage editNote"]}, "a": {"asked": ["AskMenu open #2"]}, "m i shift+Tab": {"asked": ["TaskPage focusMessage"]},
    "1": {"view": "Needs you", "at": -1, "open": 0}, "2": {"view": "Quick tasks", "at": -1, "open": 0},
    "7": {"view": "Plain", "at": -1, "open": 0, "pm": True}, "w": {"asked": ["DueMenu open #2"]}, "b": {"asked": ["KindMenu pick #2"]},
    "z": {"asked": ["TaskEdits later #2"]}, "/ ctrl+f meta+f": {"asked": ["shell openSearch"]}, "? ctrl+?": {"sheet": True},
    "!": {"asked": ["TaskEdits togglePriority #2"]}, "N": {"asked": ["TaskEdits add made-up-1"]}, "O": {"asked": ["shell openWindow #2"], "open": 0},
    "P": {"asked": ["TaskRuns start plan"]}, "C": {"asked": ["TaskEdits copyNote #2"]}, "T": {"asked": ["TaskRuns terminal #2"]},
    "W": {"asked": ["DuePanel open #2"]}, "Return shift+Return": {"asked": ["TaskRuns enterKey"]}, "Tab": {"side": True},
    "Space": {"asked": ["TaskPage toggleNote"]}, "alt+Left": {"asked": ["shell stepHistory -1"]}, "alt+Right": {"asked": ["shell stepHistory 1"]},
    "ctrl+Up meta+Up": {"view": "Running", "at": -1, "open": 0}, "ctrl+Down": {"view": "Upcoming", "at": -1, "open": 0},
    "ctrl+shift+n": {"asked": ["ListEdits create"]}, "ctrl+b meta+b": {"folders": False}, "ctrl+j meta+j": {"asked": ["TaskPage turnClaude"]},
    "ctrl+r": {"asked": ["shell load"]}, "ctrl+k meta+k": {"asked": ["AppGoTo show"]}, "ctrl+z meta+z": {"asked": ["UndoSteps undo"]},
    "ctrl+v meta+v shift+Insert": {"asked": ["TaskPage pasteFiles"]}, "ctrl+,": {"asked": ["shell openSettings"]},
    "ctrl+d": {"asked": ["TaskEdits finish #2"]}, "ctrl+shift+d": {"asked": ["TaskEdits acknowledge #2"]},
    "ctrl+l": {"toast": "#2 has nothing waiting to land"}, "ctrl+End": {"asked": ["TaskPage threadToEnd"]}
}
FIELD = {
    "Left shift+Escape Escape": {"on": "keys"}, "shift+Tab": {"asked": ["TaskPage editNote"]},
    "ctrl+Up meta+Up": {"view": "Running", "at": -1, "open": 0}, "ctrl+Down": {"view": "Upcoming", "at": -1, "open": 0},
    "ctrl+n meta+n": {"asked": ["JumpMenu newTask"]}, "ctrl+shift+n": {"asked": ["ListEdits create"]},
    "ctrl+f meta+f": {"asked": ["shell openSearch"]}, "ctrl+b meta+b": {"folders": False},
    "ctrl+j meta+j": {"asked": ["TaskPage turnClaude"], "on": "keys"}, "ctrl+r": {"asked": ["shell load"]},
    "ctrl+k meta+k": {"asked": ["AppGoTo show"]}, "ctrl+,": {"asked": ["shell openSettings"]}, "ctrl+d": {"asked": ["TaskEdits finish #2"]},
    "ctrl+shift+d": {"asked": ["TaskEdits acknowledge #2"]}, "ctrl+l": {"toast": "#2 has nothing waiting to land"}, "ctrl+?": {"sheet": True}
}
APART = {
    "j Down": {"inside": 0}, "l Right": {"asked": ["TaskPage focusForward"]}, "t": {"asked": ["TaskRuns tryIt"]},
    "r F2": {"asked": ["TaskEdits rename #1"]}, "d Delete ctrl+BackSpace meta+BackSpace ctrl+Delete": {"asked": ["TaskEdits trash #1"]},
    "x ctrl+x": {"asked": ["CutTasks cut #1"]}, "c ctrl+c meta+c ctrl+Insert": {"asked": ["TaskEdits copyNumber #1"]},
    "v p": {"asked": ["CutTasks paste"]}, "e": {"asked": ["TaskPage editNote"]}, "a": {"asked": ["AskMenu open #1"]},
    "m i shift+Tab": {"asked": ["TaskPage focusMessage"]}, "w": {"asked": ["DueMenu open #1"]}, "b": {"asked": ["KindMenu pick #1"]},
    "z": {"asked": ["TaskEdits later #1"]}, "? ctrl+?": {"sheet": True}, "!": {"asked": ["TaskEdits togglePriority #1"]},
    "N": {"asked": ["TaskEdits add made-up-0"]}, "P": {"asked": ["TaskRuns start plan"]}, "C": {"asked": ["TaskEdits copyNote #1"]},
    "T": {"asked": ["TaskRuns terminal #1"]}, "W": {"asked": ["DuePanel open #1"]}, "Return shift+Return": {"asked": ["TaskRuns enterKey"]},
    "Space": {"asked": ["TaskPage toggleNote"]}, "ctrl+j meta+j": {"asked": ["TaskPage turnClaude"]}, "ctrl+r": {"asked": ["TaskWindow load"]},
    "ctrl+z meta+z": {"asked": ["UndoSteps undo"]}, "ctrl+v meta+v shift+Insert": {"asked": ["TaskPage pasteFiles"]},
    "ctrl+d": {"asked": ["TaskEdits finish #1"]}, "ctrl+shift+d": {"asked": ["TaskEdits acknowledge #1"]}, "Escape": {"asked": ["TaskWindow back"]}
}
DOES = {
    "list": (LIST, {}),
    "list, none picked": (LIST, {
        "j s J Down Next": {"at": 0}, "d meta+BackSpace": {"asked": ["TaskEdits trash none"]}, "a O Return ctrl+l": {},
        "7": {"view": "Plain", "pm": True}, "Space": {"asked": ["InnerFold toggle none"]}, "ctrl+Up": {"view": "Running"},
        "ctrl+c": {"asked": ["TaskEdits copyNumber none"]}, "ctrl+d": {"asked": ["TaskEdits finish none"]},
        "ctrl+shift+d": {"asked": ["TaskEdits acknowledge none"]}}),
    "project": (LIST, {
        "l o Right Return": {"open": 2, "pm": False}, "e": {"asked": ["TaskPage editNote"], "open": 2, "pm": False},
        "1": {"view": "Needs you", "at": -1, "pm": False}, "2": {"view": "Quick tasks", "at": -1, "pm": False}, "7": {"at": -1},
        "P": {"asked": ["TaskRuns start plan"], "open": 2, "pm": False}, "M ctrl+j meta+j": {"pm": False},
        "ctrl+Up meta+Up": {"view": "Other", "at": -1}, "ctrl+Down": {"view": "Done", "at": -1, "pm": False}}),
    "project's last": (LIST, {
        "j Down": {"asked": ["shell focusPm"]}, "s J": {"marks": 1}, "d meta+BackSpace": {"asked": ["TaskEdits trash #5"]},
        "a": {"asked": ["AskMenu open #5"]}, "O": {"asked": ["shell openWindow #5"]}, "7": {"at": -1}, "Up": {"at": 3},
        "Return": {"open": 5, "pm": False}, "Space": {"asked": ["InnerFold toggle #5"]}, "Next": {}, "ctrl+Up": {"view": "Other", "at": -1},
        "ctrl+j": {"pm": False}, "ctrl+c": {"asked": ["TaskEdits copyNumber #5"]}, "ctrl+d": {"asked": ["TaskEdits finish #5"]},
        "ctrl+shift+d": {"asked": ["TaskEdits acknowledge #5"]}, "ctrl+l": {"toast": "#5 has nothing waiting to land"}}),
    "project, no manager": (LIST, {
        "j Down Next": {}, "s J": {"marks": 1}, "d meta+BackSpace": {"asked": ["TaskEdits trash #5"]}, "a": {"asked": ["AskMenu open #5"]},
        "O": {"asked": ["shell openWindow #5"]}, "7": {"at": -1}, "Up": {"at": 3}, "Return": {"open": 5},
        "Space": {"asked": ["InnerFold toggle #5"]}, "ctrl+Up": {"view": "Other", "at": -1}, "ctrl+j": {"asked": ["shell focusPm"]},
        "ctrl+c": {"asked": ["TaskEdits copyNumber #5"]}, "ctrl+d": {"asked": ["TaskEdits finish #5"]},
        "ctrl+shift+d": {"asked": ["TaskEdits acknowledge #5"]}, "ctrl+l": {"toast": "#5 has nothing waiting to land"}}),
    "empty project": (LIST, {
        "j Down": {"asked": ["shell focusPm"]}, "s a J O Up Return Next ctrl+a ctrl+l": {}, "d meta+BackSpace": {"asked": ["TaskEdits trash none"]},
        "7": {"view": "Plain"}, "Space": {"asked": ["InnerFold toggle none"]}, "ctrl+Up": {"view": "Upcoming", "pm": False}, "ctrl+j": {"pm": False},
        "ctrl+c": {"asked": ["TaskEdits copyNumber none"]}, "ctrl+d": {"asked": ["TaskEdits finish none"]},
        "ctrl+shift+d": {"asked": ["TaskEdits acknowledge none"]}}),
    "marked": (LIST, {
        "s J": {"at": 2, "marks": 3}, "d meta+BackSpace": {"asked": ["TaskEdits trashAll #3,#4"]}, "a": {"asked": ["AskMenu open #3,#4"]},
        "7": {"at": -1}, "Return": {"open": 2, "pm": False}, "ctrl+Up": {"view": "Other", "at": -1, "marks": 0}, "ctrl+j": {"pm": False},
        "ctrl+d": {"asked": ["TaskEdits toggleDoneAll #3,#4"]}, "ctrl+shift+d": {"asked": ["TaskEdits acknowledge #3,#4"]}, "Escape": {"marks": 0}}),
    "cut": (LIST, {
        "7": {"at": -1}, "Return": {"open": 2, "pm": False}, "ctrl+Up": {"view": "Other", "at": -1}, "ctrl+j": {"pm": False},
        "Escape": {"cut": 0, "toast": "Let go of the cut"}}),
    "searched": (LIST, {
        "d meta+BackSpace": {"asked": ["TaskEdits trash #3"]}, "a": {"asked": ["AskMenu open #3"]}, "O": {"asked": ["shell openWindow #3"]},
        "Return": {"open": 3}, "Space": {"asked": ["InnerFold toggle #3"]}, "Next": {"at": 3}, "ctrl+a": {"marks": 4},
        "ctrl+c": {"asked": ["TaskEdits copyNumber #3"]}, "ctrl+d": {"asked": ["TaskEdits finish #3"]},
        "ctrl+shift+d": {"asked": ["TaskEdits acknowledge #3"]}, "ctrl+l": {"toast": "#3 has nothing waiting to land"},
        "Escape": {"view": "Today", "at": -1}}),
    "quick": (SIDE, {
        "j G Down End shift+Down": {"quick": 2}, "k Up Home shift+Up gg": {"quick": 0}, "h Left Tab shift+Tab": {"side": True},
        "l o Right Return": {"asked": ["QuickData open Two"]},
        "r d a m i A Delete F2 Space shift+Return alt+Up alt+Down ctrl+BackSpace meta+BackSpace ctrl+Delete ctrl+c meta+c ctrl+Insert Escape": {},
        "1 ctrl+Up meta+Up": {"view": "Needs you", "at": -1, "quick": -1}, "2": {"at": -1},
        "7": {"view": "Plain", "at": -1, "quick": -1, "pm": True}, "ctrl+Down": {"view": "Running", "at": -1, "quick": -1},
        "ctrl+b meta+b": {"folders": False}, "ctrl+d": {"asked": ["QuickData clear Two"]}}),
    "quick, a command": ({}, {
        "r": {"asked": ["QuickData run One"]}}),
    "sidebar": (SIDE, {}),
    "sidebar's project": (SIDE, {
        "j Down": {"view": "Done", "pm": False}, "d meta+BackSpace": {"asked": ["ListEdits remove Plain"]}, "7": {}, "Up ctrl+Up": {"view": "Other"},
        "Return Tab shift+Tab Escape": {"at": 0, "side": False}, "ctrl+b": {"at": 0, "side": False, "folders": False}, "ctrl+j M": {"pm": False},
        "ctrl+c": {"asked": ["TaskEdits copyNumber none"]}, "gg": {"view": "Needs you", "pm": False}}),
    "sidebar by a page": (SIDE, {
        "j Down": {"view": "Done", "at": -1, "open": 0}, "d meta+BackSpace": {"asked": ["ListEdits remove Plain"]},
        "m": {"asked": ["TaskPage focusMessage"], "side": False}, "7": {"at": -1, "open": 0, "pm": True},
        "Up ctrl+Up": {"view": "Other", "at": -1, "open": 0, "pm": True}, "ctrl+j": {"asked": ["TaskPage turnClaude"], "side": False},
        "ctrl+c": {"asked": ["TaskEdits copyNumber #1"]}, "ctrl+End": {"asked": ["TaskPage threadToEnd"]},
        "gg": {"view": "Needs you", "at": -1, "open": 0}}),
    "page": (PAGE, {}),
    "page, tasks inside": (PAGE, {
        "j Down": {"inside": 0}, "d meta+BackSpace": {"asked": ["TaskEdits trash #1"]}, "a": {"asked": ["AskMenu open #1"]},
        "O": {"asked": ["shell openWindow #1"], "open": 0}, "ctrl+c": {"asked": ["TaskEdits copyNumber #1"]},
        "ctrl+d": {"asked": ["TaskEdits finish #1"]}, "ctrl+shift+d": {"asked": ["TaskEdits acknowledge #1"]},
        "ctrl+l": {"toast": "#1 has nothing waiting to land"}}),
    "page, one inside picked": (PAGE, {
        "d meta+BackSpace": {"asked": ["TaskEdits trash #1"]}, "a": {"asked": ["AskMenu open #1"]},
        "O": {"asked": ["shell openWindow #1"], "open": 0, "inside": -1}, "7": {"view": "Plain", "at": -1, "open": 0, "inside": -1, "pm": True},
        "Up k": {"inside": 0}, "Return l o": {"open": 8, "inside": -1}, "ctrl+Up": {"view": "Running", "at": -1, "open": 0, "inside": -1},
        "ctrl+c": {"asked": ["TaskEdits copyNumber #1"]}, "ctrl+d": {"asked": ["TaskEdits finish #1"]},
        "ctrl+shift+d": {"asked": ["TaskEdits acknowledge #1"]}, "ctrl+l": {"toast": "#1 has nothing waiting to land"}, "Escape": {"inside": -1},
        "h Left": {"open": 0, "inside": -1}, "shift+Return": {"asked": ["TaskRuns start do #8"]}}),
    "page's field": (FIELD, {}),
    "page's note": ({}, {
        "shift+Tab": {"asked": ["TaskPage focusMessage"]}, "ctrl+j meta+j": {"asked": ["TaskPage turnClaude"], "on": "keys"},
        "ctrl+k meta+k": {"toast": "Copy the address first, then ⌘K"}, "shift+Escape Escape": {"on": "keys"}}),
    "manager's field": (FIELD, {
        "Up": {"on": "keys"}, "shift+Tab": {}, "ctrl+Up meta+Up": {"view": "Other", "at": -1}, "ctrl+Down": {"view": "Done", "at": -1, "pm": False},
        "ctrl+j meta+j": {"pm": False, "on": "keys"}}),
    "manager's field, sidebar": (FIELD, {
        "Up": {"on": "keys"}, "shift+Tab ctrl+d ctrl+shift+d ctrl+l": {}, "ctrl+Up meta+Up": {"view": "Other"},
        "ctrl+Down": {"view": "Done", "pm": False}, "ctrl+b meta+b": {"at": 0, "side": False, "folders": False},
        "ctrl+j meta+j": {"pm": False, "on": "keys"}}),
    "page's card": (PAGE, {"ctrl+j": {"asked": ["TaskPage turnClaude"], "on": "keys"}}),
    "manager's question": ({}, {}),
    "search's field": ({}, {
        "Down Return shift+Return shift+Down alt+Down": {"at": 0, "on": "keys", "typed": ""},
        "Escape shift+Escape": {"view": "Today", "on": "keys", "typed": ""}}),
    "settings": ({}, {
        "Return Space": {"menu": False},                # its one row: Edit, over it
        "ctrl+, Escape": {"menu": False, "on": "keys"}}),
    "a menu": ({}, {
        "Return shift+Return shift+Escape Escape": {"menu": False, "on": "keys"}}),
    "narrow list": (LIST, {
        "7": {"at": -1}, "Tab shift+Tab ctrl+b": {"side": True, "folders": True}, "ctrl+Up": {"view": "Other", "at": -1},
        "ctrl+j": {"asked": ["shell focusPm"]}}),
    "narrow sidebar": (SIDE, {
        "j Down": {"view": "Done", "at": -1}, "d meta+BackSpace": {"asked": ["ListEdits remove Plain"]}, "7": {"at": -1},
        "Up ctrl+Up": {"view": "Other", "at": -1}, "Return Tab shift+Tab Escape": {"side": False, "folders": False},
        "ctrl+j": {"asked": ["shell focusPm"]}}),
    "narrow page": (PAGE, {
        "7": {"view": "Plain", "at": -1, "open": 0}, "Tab ctrl+b": {"side": True, "folders": True}}),
    "sheet": (LIST, {}),
    "sheet, sidebar": (SIDE, {
        "ctrl+a shift+Insert": {}}),
    "sheet, page": (PAGE, {}),
    "sheet, field": (FIELD, {
        # Written, or nothing: the sheet stays, but for the menu of ⌘K
        "j 1 ? Return Tab Home End Delete BackSpace Space shift+Return alt+Left alt+Right ctrl+BackSpace meta+BackSpace ctrl+Delete ctrl+z "
        "meta+z ctrl+a meta+a ctrl+c meta+c ctrl+Insert ctrl+x ctrl+v meta+v shift+Insert ctrl+End shift+Home shift+Delete gg": {},
        "Left shift+Escape Escape": {"on": "keys"}, "ctrl+k meta+k": {"asked": ["AppGoTo show"], "sheet": False}}),
    "window": (APART, {}),
    "window, one inside picked": (APART, {
        "j Down": {"inside": 1}, "Up Escape": {"inside": -1}, "Return l": {"open": 7, "inside": -1},
        "shift+Return": {"asked": ["TaskRuns start do #7"]}}),
    "window after another": (APART, {
        "h BackSpace": {"asked": ["TaskWindow back"]}}),
    "window's field": (FIELD, {
        "ctrl+Up ctrl+Down meta+Up ctrl+n meta+n ctrl+shift+n ctrl+f meta+f ctrl+b meta+b ctrl+k meta+k ctrl+, ctrl+l": {},
        "ctrl+r": {"asked": ["TaskWindow load"]}, "ctrl+d": {"asked": ["TaskEdits finish #1"]},
        "ctrl+shift+d": {"asked": ["TaskEdits acknowledge #1"]}}),
    "window's sheet": (APART, {}),
}

def fill(home, env):
    appkeys_test.Tasks.fill(home, env)
    folder = home / ".local/share/nightdrive/tasks/plain"
    for i, title in ((6, "Grove"), (7, "Holt")):
        text = appkeys_test.TASK % (i, i, i, title, i + 1, "20300101")
        (folder / ("made-up-%d.ics" % i)).write_text(text.replace("STATUS", "RELATED-TO;RELTYPE=PARENT:made-up-0\r\nSTATUS"), newline="")


def pressed(name):
    """The keys pressed in a place."""
    return [*(APARTS[name][1:] if name in APARTS else PLACES[name][2:]), KEYS][0]


def table(name):
    """What each key changed, and asked for, in the place; and the log."""
    apart = name in APARTS
    width, place = (1500, APARTS[name][0]) if apart else PLACES[name][:2]
    with appkeys.App(APP.rstrip("/"), fill, stubs=appkeys_test.Tasks.STUBS, root=HERE, stand_ins=stand_ins(apart),
                     stays=appkeys_test.Tasks.STAYS) as app:
        app.until(lambda s: any(n["label"] == "Plain" for n in s["nav"]))
        app.resize(width, soon=True)
        if apart:
            app.call("probe", "apart")
            app.press(quiet=600, soon=True)
        target = "apart" if apart else "probe"
        app.call(target, "put", json.dumps(place))      # its page has read what it shows
        app.press(quiet=400, soon=True)
        got, keys = {}, pressed(name)
        for i in range(0, len(keys), 20):               # a busy machine is slow: a call has 20 s
            out = app.call(target, "did", json.dumps(place), " ".join(keys[i:i + 20]))
            assert out.startswith("{"), out + app.output()
            got.update(json.loads(out))
        return got, app.output()


def tables():
    names = [*PLACES, *APARTS]      # a window to a core: each keeps one busy, and more of them starve the tests beside (#6018)
    with ThreadPoolExecutor(min(12, len(os.sched_getaffinity(0)))) as pool:
        yield from zip(names, pool.map(table, names))


def wanted(name):
    base, changes = DOES[name]
    does = {k: v for keys, v in base.items() for k in keys.split()}
    if "sheet" in name:             # any key closes it, and does its own thing too
        does = {k: {**does.get(k, {}), "sheet": False} for k in KEYS}
    does.update({k: v for keys, v in changes.items() for k in keys.split()})
    return {k: does[k] for k in pressed(name) if does.get(k)}


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class OwnKeys(unittest.TestCase):
    maxDiff = None

    def test_places(self):
        for name, (got, log) in tables():
            with self.subTest(place=name):
                if name.endswith("field"):
                    self.assertEqual(list(got["j"]), ["typed"])
                # A letter or a line written in a field: what the field does isn't the window's
                self.assertEqual({k: v for k, v in got.items() if list(v) != ["typed"]}, wanted(name))
                self.assertNotIn("AppKeys: ", log)
                self.assertNotIn("Error: ", log)

    def test_search_again(self):
        """A second search has the cursor as the first did, after ⏎ took the keys to the tasks found."""
        with appkeys.App(APP.rstrip("/"), fill, stubs=appkeys_test.Tasks.STUBS, root=HERE,
                         stays=appkeys_test.Tasks.STAYS) as app:
            app.until(lambda s: any(n["label"] == "Plain" for n in s["nav"]))
            for _ in range(2):
                self.assertEqual(app.press("/", "r", quiet=250)["typed"][-1:], "r")
                self.assertFalse(app.press("Return", quiet=250)["field"])


if __name__ == "__main__":
    if "--table" in sys.argv:
        for name, (got, log) in tables():
            for k, v in got.items():
                print("%s | %s | %s" % (name, k, json.dumps(v, ensure_ascii=False)))
            print("%s | LOG | %s" % (name, [ln for ln in log.splitlines() if "AppKeys: " in ln or "Error" in ln or "WARN" in ln][:6]))
    else:
        unittest.main()
