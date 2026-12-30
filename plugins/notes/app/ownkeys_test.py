#!/usr/bin/env python3
"""What each of Notes' keys does (#5689), beside appkeys_test.py, which holds the shared ones to their meaning: in the list, the
sidebar, the note's text, the fields, Claude's and the panels, wide and narrow. Each key is pressed from the same state, on made-up
notes; what would change a file is written down instead of done. APPKEYS_ROOT: another checkout's app, `--table`: what they did."""
import json
import os
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402

HERE = Path(os.environ.get("APPKEYS_ROOT") or ROOT)
APP = "plugins/notes/app"
PROBE = r"""
        QtObject {
            id: probe
            property var asked: []
            readonly property var ed: view.noteEditor.markdown
            // The note's file has been read first
            readonly property Timer writes: Timer {
                interval: 10; repeat: true
                onTriggered: if (probe.ed.fileId === store.picked) { stop(); if (probe.place.text) view.edit(); else win.renameNote() }
            }
            property var place: ({})
            function within(item, top) { for (let i = item; i; i = i.parent) if (i === top) return true; return false }
        }
        IpcHandler {
            target: "probe"
            function put(text: string): void {
                const s = JSON.parse(text)
                if (namePanel.visible) namePanel.answer(null)
                if (movePanel.visible) movePanel.answer(null)
                if (view.renaming) view.editHeader.finish(false)
                toast.hide(); marks.clear(); batch.cut = []
                claude.can = true; win.claudeShown = false; win.navForKeys = false
                win.sidebarChoice = null; win.navChoice = null; win.listOpen = false; win.navOpen = false
                list.field.text = ""; search.query = ""; search.found = null; store.found = null
                if (s.tag) store.pickTag(s.tag); else store.pickFolder(s.folder === undefined ? "Work" : s.folder)
                store.picked = s.folder === undefined && !s.tag ? "Work/W04.md" : store.picked
                view.forceActiveFocus()
                probe.ed.stopSaving()
                if (probe.ed.open && probe.ed.text !== store.text) { probe.ed.clear(true); view.sync() }
                view.noteEditor.placed = false
                Qt.callLater(() => { if (!view.editing) view.home() })
                if (s.words) { list.field.text = s.words; search.query = s.words; search.found = store.notes.slice(); store.picked = "Work/W04.md" }
                if (s.marks) for (const i of [1, 2]) marks.toggleAt(i)
                if (s.cut) batch.cut = ["Home/Garden.md"]
                if (s.toast) toast.show("Done", { action: "Undo", run: () => probe.asked.push("toast"), duration: 60000 })
                if (s.listOpen) win.listOpen = true
                if (s.nav) win.toFolders()
                if (s.claude) { win.claudeShown = true; if (s.claude === "field") claude.focusForward() }
                if (s.find) win.find()
                if (s.name) win.newFolder()
                if (s.move) batch.askMove(movePanel)
                sheet.shown = !!s.sheet
                probe.place = s
                if (s.text || s.title) probe.writes.start()
                for (const l of [probe.asked, actions.asked, store.asked, view.asked]) l.length = 0
            }
            function state(): string {
                const f = view.Window.activeFocusItem
                const on = nav.activeFocus ? "nav" : view.renaming ? "title" : view.editing ? "text" : view.activeFocus ? "list" : list.field.activeFocus ? "field"
                    : claude.activeFocus ? "claude" : probe.within(f, namePanel) ? "name" : probe.within(f, movePanel) ? "move" : ""
                return JSON.stringify({ on: on, nav: nav.current, at: store.index, note: store.picked, marks: marks.count, cut: batch.cut.length,
                    asked: probe.asked.concat(actions.asked, store.asked, view.asked).join(", "),
                    scroll: on === "list" ? Math.round(probe.ed.scrollY) : 0, words: list.field.text, claude: win.claudeShown, sheet: sheet.shown,
                    lists: (nav.visible ? "n" : "") + (list.visible ? "l" : "") + (view.width > 0 ? "v" : ""),
                    panel: namePanel.visible ? "name" : movePanel.visible ? "move" : "", toast: toast.shown,
                    typed: probe.ed.text !== store.text })
            }
        }
"""
EDITOR = "config/quickshell/kit/MarkdownEditor.qml"
# What would change a file or start a program: written down, and what is written is never saved, as it was where a slow machine
# took longer over a key than the editor waits (800 ms): the note was then the list's first in every place after it
ASKED = {
    EDITOR: (("    readonly property int saveDelay: 800 ", "    readonly property int saveDelay: 3600000 "),),
    "NoteActions.qml": (("    function run(args, then, failed, plain) {\n", "    property var asked: []\n    function run(args, then, failed, plain) {\n"
                         '        asked.push(args.filter(a => !a.startsWith("--")).join(" ")); return\n'),),
    "Store.qml": (("    function edit() {", '    property var asked: []\n    function edit() { asked.push("apostrophe"); return\n       '),
                  ("        creator.running = true", '        asked.push("create")')),
    "NoteView.qml": (("    function undoOutside(redo) {", '    property var asked: []\n    function undoOutside(redo) { asked.push(redo ? "redo" : "undo"); return true\n       '),),
    "shell.qml": (("        AppTestKeys {}", PROBE + "        AppTestKeys {}"),
                  ("        function quit(own) {", '        function quit(own) { probe.asked.push("quit"); return')),
}
KEYS = ("j k h l o g G t n r d s x c v p e w a f m J K 1 3 5 9 / ? Up Down Left Right Return shift+Return Escape Tab Home End Delete BackSpace F2 "
        "Space shift+Space Prior Next shift+Up shift+Down shift+Tab ctrl+Up ctrl+Down meta+Up meta+Down ctrl+BackSpace meta+BackSpace ctrl+n "
        "ctrl+shift+n ctrl+f ctrl+b ctrl+j ctrl+z ctrl+shift+z ctrl+a ctrl+x ctrl+c ctrl+v shift+Insert meta+a meta+v ctrl+r ctrl+, ctrl+? ctrl+q").split()
PART = 24        # keys a window takes: a place with more gets several, side by side
# Where little differs from the list's or the sidebar's: the keys that may, and one or two that mustn't
FEW = "j s d v J Return Escape 3 ctrl+Up ctrl+z ctrl+shift+z ctrl+a ctrl+b meta+BackSpace F2 Tab Space ctrl+n ctrl+j ctrl+q ctrl+? ?".split()
# In a text a letter is written: one stands for them all
TEXT = [k for k in KEYS if len(k) > 1 or k in "j?1"]
# A window's width, a place, its keys if not all
PLACES = {
    "list": (1300, {}),
    "list marked": (1300, {"marks": True}, FEW),
    "list cut": (1300, {"cut": True}, FEW),
    "searched": (1300, {"words": "W"}, FEW),
    "undo offered": (1300, {"toast": True}, FEW),
    "empty folder's list": (1300, {"folder": "Empty"}, FEW),
    "sidebar": (1300, {"nav": True}),
    "empty folder": (1300, {"folder": "Empty", "nav": True}, FEW),
    "tag": (1300, {"tag": "red", "nav": True}, FEW),
    "text": (1300, {"text": True}, TEXT),
    "title": (1300, {"title": True}, FEW),
    "field": (1300, {"find": True}, FEW),
    "name": (1300, {"name": True}, FEW),
    "move": (1300, {"move": True}, FEW),
    "folders hidden": (800, {}, FEW),
    "folders by f": (800, {"nav": True}, FEW),
    "beside Claude": (1500, {"claude": True}, FEW),
    "Claude's field": (1500, {"claude": "field"}, FEW),
    "Claude crowds": (900, {"claude": True}, FEW),
    "narrow note": (560, {}),
    "narrow list": (560, {"listOpen": True}),
    "narrow folders": (560, {"nav": True}),
    "narrow text": (560, {"text": True}, FEW),
    "narrow field": (560, {"find": True}, FEW),
    "narrow Claude": (560, {"claude": True}),
    "narrow Claude's field": (560, {"claude": "field"}, FEW),
    "sheet": (1300, {"sheet": True}, FEW),
    "sheet, sidebar": (1300, {"sheet": True, "nav": True}, FEW),
    "sheet, text": (1300, {"sheet": True, "text": True}, FEW),
}

# What each key changes in a place, as the list or the sidebar has it but for the keys named; one that is in neither does nothing
LIST = {
    "j Down": {"at": 5}, "h Tab shift+Tab f Left": {"on": "nav"}, "o e l Return": {"on": "text"}, "G End": {"at": 8},
    "n ctrl+n": {"asked": "create"}, "d meta+BackSpace Delete ctrl+BackSpace": {"asked": "trash Work/W04.md"},
    "x ctrl+x": {"cut": 1, "toast": True}, "v p ctrl+v meta+v shift+Insert": {"toast": True}, "m": {"on": "move", "panel": "move"},
    "K shift+Up": {"at": 3, "marks": 2}, "3 ctrl+Up meta+Up": {"nav": 2, "at": 0}, "? ctrl+?": {"sheet": True},
    "shift+Return": {"asked": "apostrophe"}, "Space Next": {"scroll": 500}, "ctrl+Down meta+Down 5": {"nav": 4, "at": 0},
    "ctrl+shift+n": {"on": "name", "panel": "name"}, "ctrl+b": {"lists": "v"}, "ctrl+z": {"asked": "undo"},
    "ctrl+a meta+a": {"marks": 9}, "gg Home": {"at": 0}, "k Up": {"at": 3}, "r F2": {"on": "title"},
    "s": {"at": 5, "marks": 1}, "J shift+Down": {"at": 5, "marks": 2}, "1": {"nav": 0}, "/ ctrl+f": {"on": "field"},
    "ctrl+j": {"on": "claude", "claude": True, "lists": "lv"}, "ctrl+shift+z": {"asked": "redo"}, "ctrl+q": {"asked": "quit"}
}
SIDE = {
    "j G Down End ctrl+Down meta+Down J 5 shift+Down": {"nav": 4, "at": 0},
    "h o Right shift+Return Tab shift+Tab l f Left Return Escape": {"on": "list"}, "n ctrl+n": {"asked": "create"},
    "d meta+BackSpace Delete ctrl+BackSpace": {"asked": "rmdir Work"},
    "K 3 shift+Up k Up ctrl+Up meta+Up": {"nav": 2, "at": 0}, "? ctrl+?": {"sheet": True},
    "ctrl+shift+n": {"on": "name", "panel": "name"}, "ctrl+b": {"lists": "v"}, "ctrl+z": {"asked": "undo"},
    "gg 1 Home": {"nav": 0}, "/ ctrl+f": {"on": "field"}, "ctrl+j": {"on": "claude", "claude": True, "lists": "lv"},
    "ctrl+shift+z": {"asked": "redo"}, "ctrl+q": {"asked": "quit"}
}
DOES = {
    "list": (LIST, {}),
    "list marked": (LIST, {
        "s": {"at": 5, "marks": 3}, "d meta+BackSpace": {"asked": "trash Work/W01.md, trash Work/W02.md"},
        "J": {"at": 5, "marks": 4}, "Escape": {"marks": 0}, "3 ctrl+Up": {"nav": 2, "at": 0, "marks": 0}}),
    "list cut": (LIST, {"v": {"cut": 0, "asked": "move Home/Garden.md Work"}, "Escape": {"cut": 0}}),
    "searched": (LIST, {"Escape": {"words": ""}, "3 ctrl+Up": {"nav": 2, "at": -1}}),
    "undo offered": (LIST, {"v": {}, "ctrl+z": {"asked": "toast", "toast": False}}),
    "empty folder's list": (LIST, {
        "j s d J Return ctrl+a meta+BackSpace F2": {}, "ctrl+Up": {"nav": 0, "at": 0}, "Space": {"scroll": 4}}),
    "sidebar": (SIDE, {}),
    "empty folder": (SIDE, {
        "j J": {"nav": 2, "at": 0}, "d meta+BackSpace": {"asked": "rmdir Empty"}, "ctrl+Up": {"nav": 0, "at": 0}}),
    "tag": (SIDE, {"j d J meta+BackSpace": {}, "3": {"nav": 2}, "ctrl+Up": {"nav": 3}}),
    "text": (SIDE, {
        "j 1 ? Return shift+Return Tab Delete BackSpace Space shift+Space ctrl+BackSpace meta+BackSpace ctrl+b": {"typed": True},
        "Up Down Left Right Home End shift+Up shift+Down shift+Tab ctrl+Up ctrl+Down meta+Up meta+Down ctrl+z ctrl+shift+z": {},
        "F2": {"on": "title"}, "ctrl+n": {"on": "list", "asked": "create"}}),
    "title": (SIDE, {"j d J 3 ctrl+Up ctrl+z ctrl+shift+z meta+BackSpace Tab ctrl+? ?": {}}),
    "field": (SIDE, {
        "j": {"words": "j"}, "s": {"words": "s"}, "d": {"words": "d"}, "v": {"words": "v"}, "J": {"words": "J"},
        "3": {"words": "3"}, "ctrl+Up ctrl+z ctrl+shift+z meta+BackSpace Tab": {}, "F2": {"on": "title"}, "Space": {"words": " "},
        "?": {"words": "?"}}),
    "name": ({}, {
        "Return Escape": {"on": "list", "panel": ""}, "ctrl+b": {"lists": "v"}, "ctrl+q": {"asked": "quit"}}),
    "move": ({}, {
        "Return": {"on": "list", "asked": "move Work/W04.md ", "panel": ""}, "Escape": {"on": "list", "panel": ""},
        "ctrl+b": {"lists": "v"}, "ctrl+q": {"asked": "quit"}}),
    "folders hidden": (LIST, {
        "Tab": {"on": "nav", "lists": "nlv"}, "ctrl+j": {"on": "claude", "claude": True, "lists": "v"}}),
    "folders by f": (SIDE, {
        "Return Escape Tab": {"on": "list", "lists": "lv"}, "ctrl+j": {"on": "claude", "claude": True, "lists": "v"}}),
    "beside Claude": (LIST, {"ctrl+j": {"claude": False}}),
    "Claude's field": (SIDE, {
        "j d J Return 3 ctrl+Up ctrl+z ctrl+shift+z meta+BackSpace Tab ?": {}, "F2": {"on": "title"},
        "ctrl+j": {"on": "list", "claude": False}}),
    "Claude crowds": (LIST, {
        "ctrl+b ctrl+j": {"claude": False, "lists": "lv"}, "Tab": {"on": "nav", "claude": False, "lists": "nlv"}}),
    "narrow note": (LIST, {
        "h f Left Tab shift+Tab": {"on": "nav", "lists": "n"}, "s": {"at": 5, "marks": 1, "lists": "l"},
        "J shift+Down": {"at": 5, "marks": 2, "lists": "l"}, "K shift+Up": {"at": 3, "marks": 2, "lists": "l"},
        "/ ctrl+f": {"on": "field", "lists": "l"}, "Escape ctrl+b": {"lists": "l"},
        "ctrl+j": {"on": "claude", "claude": True, "lists": ""}, "ctrl+a meta+a": {"marks": 9, "lists": "l"}}),
    "narrow list": (LIST, {
        "h f Left Tab shift+Tab": {"on": "nav", "lists": "n"}, "l o Right Return shift+Return": {"lists": "v"},
        "r F2": {"on": "name", "panel": "name"}, "ctrl+j": {"on": "claude", "claude": True, "lists": ""}}),
    "narrow folders": (SIDE, {
        "h l o f Left Right Return shift+Return Escape Tab shift+Tab": {"on": "list", "lists": "l"},
        "ctrl+j": {"on": "claude", "claude": True, "lists": ""}}),
    "narrow text": (SIDE, {
        "j s d v J Return 3 ctrl+b meta+BackSpace Tab Space ?": {"typed": True}, "ctrl+Up ctrl+z ctrl+shift+z": {},
        "F2": {"on": "title"}, "ctrl+n": {"on": "list", "asked": "create"},
        "ctrl+j": {"on": "claude", "claude": True, "lists": ""}}),
    "narrow field": (SIDE, {
        "j": {"words": "j"}, "s": {"words": "s"}, "d": {"words": "d"}, "v": {"words": "v"}, "J": {"words": "J"},
        "Return": {"on": "list", "lists": "v"}, "3": {"words": "3"}, "ctrl+Up ctrl+z ctrl+shift+z meta+BackSpace Tab": {},
        "F2": {"on": "name", "panel": "name"}, "Space": {"words": " "}, "ctrl+j": {"on": "claude", "claude": True, "lists": ""},
        "?": {"words": "?"}}),
    "narrow Claude": ({}, {
        "? ctrl+?": {"sheet": True}, "Return shift+Return": {"on": "claude"},
        "Escape ctrl+b ctrl+j": {"claude": False, "lists": "v"}, "F2 ctrl+shift+n": {"on": "name", "panel": "name"},
        "ctrl+n": {"asked": "create", "claude": False, "lists": "v"}, "ctrl+f": {"on": "field", "claude": False, "lists": "l"},
        "ctrl+q": {"asked": "quit"}}),
    "narrow Claude's field": (SIDE, {
        "j d J Return 3 ctrl+Up ctrl+z ctrl+shift+z meta+BackSpace Tab ?": {},
        "ctrl+b ctrl+j": {"on": "list", "claude": False, "lists": "v"}, "F2": {"on": "name", "panel": "name"},
        "ctrl+n": {"on": "list", "asked": "create", "claude": False, "lists": "v"}}),
    "sheet": (LIST, {
        "j": {"at": 5, "sheet": False}, "s": {"at": 5, "marks": 1, "sheet": False},
        "d meta+BackSpace": {"asked": "trash Work/W04.md", "sheet": False}, "v": {"sheet": False, "toast": True},
        "J": {"at": 5, "marks": 2, "sheet": False}, "Return": {"on": "text", "sheet": False}, "Escape ctrl+? ?": {"sheet": False},
        "3 ctrl+Up": {"nav": 2, "at": 0, "sheet": False}, "ctrl+z": {"asked": "undo", "sheet": False},
        "ctrl+shift+z": {"asked": "redo", "sheet": False}, "ctrl+a": {"marks": 9, "sheet": False},
        "F2": {"on": "title", "sheet": False}, "Tab": {"on": "nav", "sheet": False}, "Space": {"scroll": 500, "sheet": False}}),
    "sheet, sidebar": (LIST, {
        "j J": {"nav": 4, "at": 0, "sheet": False}, "s v ctrl+a F2 Space ctrl+? ?": {"sheet": False},
        "d meta+BackSpace": {"asked": "rmdir Work", "sheet": False}, "Return Escape Tab": {"on": "list", "sheet": False},
        "3 ctrl+Up": {"nav": 2, "at": 0, "sheet": False}, "ctrl+z": {"asked": "undo", "sheet": False},
        "ctrl+shift+z": {"asked": "redo", "sheet": False}}),
    "sheet, text": (SIDE, {
        "j s d v J Return 3 ctrl+b meta+BackSpace Tab Space ?": {"typed": True}, "ctrl+Up ctrl+?": {"sheet": False},
        "ctrl+z ctrl+shift+z": {}, "F2": {"on": "title", "sheet": False}, "ctrl+n": {"on": "list", "asked": "create"}}),
}


def fill(home, env):
    (home / "Notes/Empty").mkdir(parents=True)
    names = ["Work/W%02d" % i for i in range(9)] + ["Home/Garden", "Home/Paint", "Loose"]
    for i, name in enumerate(names):
        path = home / "Notes" / (name + ".md")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# %s\n\n%s%s\n" % (path.stem, "#red " if i < 2 else "", "Made up.\n\n" * 80))
        os.utime(path, (1767260000 - i * 60,) * 2)      # the list's order


class Window:
    """Notes' window, put in a place before each key."""

    def __init__(self):
        files = {}
        for name, changes in ASKED.items():
            path = name if "/" in name else "%s/%s" % (APP, name)
            text = (HERE / path).read_text()
            for old, new in changes:
                assert text.count(old) == 1, (name, old)
                text = text.replace(old, new)
            files[path] = text
        self.app = appkeys.App(APP, fill, root=HERE, stand_ins=files)
        self.app.until(lambda s: len(s["rows"]) > 5)

    def go(self, width, place, *_):
        self.place, self.was = place, None
        self.app.resize(width, soon=True)

    def state(self):
        out = self.app.inside("probe", "state")
        assert out.startswith("{"), out + self.app.output()
        return json.loads(out)

    def did(self, *keys):
        """What the keys changed."""
        self.app.inside("probe", "put", json.dumps(self.place))
        self.app.state(60)
        if "text" in self.place or "title" in self.place:
            self.app.until(lambda s: s["field"], quiet=60)
        # The place is the same before each key: read once
        self.was = was = self.was or self.state()
        self.app.press(*keys)
        now = self.state()
        out = {k: v for k, v in now.items() if v != was[k]}
        if "words" in out:                      # which notes a letter finds is the search's
            for k in ("at", "note", "lists"):
                out.pop(k, None)
        if not {"Space", "shift+Space", "Next", "Prior"} & {*keys}:     # the note's place is the editor's else
            out.pop("scroll", None)
        if "at" in out or "nav" in out:         # the row says which note
            out.pop("note", None)
        return out


def part(jobs):
    """What some of a place's keys did there and the log, for each of jobs, in one window."""
    w, out = Window(), []
    try:
        for name, keys in jobs:
            w.go(*PLACES[name])
            out.append(({k: w.did(*("g", "g") if k == "gg" else (k,)) for k in keys}, w.app.output()))
        return out
    finally:
        w.app.close()


def pressed(name):
    """The keys pressed in a place."""
    return (*PLACES[name][2:], [*KEYS, "gg"])[0]


def wanted(name):
    base, changes = DOES[name]
    whole = {k: v for keys, v in (*base.items(), *changes.items()) for k in keys.split()}
    return {k: whole[k] for k in pressed(name) if whole.get(k)}


def tables():
    """{place: ({key: what it did, but for nothing}, the windows' logs)}"""
    jobs = [(name, pressed(name)[i::n]) for name in PLACES for n in [-(-len(pressed(name)) // PART)] for i in range(n)]
    out = {name: ({}, []) for name in PLACES}
    for (name, _), (got, log) in zip(jobs, appkeys.lanes(jobs, part)):
        out[name][0].update({k: v for k, v in got.items() if v})
        out[name][1].append(log)
    return out


@unittest.skipUnless(appkeys.available() and shutil.which("jq"), "needs Quickshell (qs) and jq")
class OwnKeys(unittest.TestCase):
    maxDiff = None

    def test_places(self):
        for name, (got, logs) in tables().items():
            want = wanted(name)
            wrong = [k for k in pressed(name) if got.get(k) != want.get(k)]
            if wrong:           # once more, alone: a busy machine is slow to show what a key did
                [(again, log)] = part([(name, wrong)])
                got = {k: v for k, v in {**got, **again}.items() if v}
                logs.append(log)
            with self.subTest(place=name):
                self.assertEqual(got, want)
                self.assertNotIn("AppKeys: ", "".join(logs))


if __name__ == "__main__":
    if "--table" in sys.argv:
        for name, (got, logs) in tables().items():
            for k, v in got.items():
                print("%s | %s | %s" % (name, k, json.dumps(v, ensure_ascii=False)))
            for line in "".join(logs).splitlines():
                if "AppKeys: " in line or "Error" in line:
                    print(name, "LOG", line)
    else:
        unittest.main()
