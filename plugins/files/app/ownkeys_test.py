#!/usr/bin/env python3
"""What each of Files' keys does (#5688), beside appkeys_test.py, which holds the shared ones to their meaning: in the list, the
grid, the columns, the sidebar, the trash, the filter's field, over the settings and with nothing picked, and in the big preview.
Each key is pressed from the same state, on made-up folders. What a key asks of a program (a copy, the trash, an app) is
written down and not done. APPKEYS_ROOT: another checkout's app, `--table PLACE…`: what they did."""
import json
import os
import re
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
sys.path.insert(0, str(ROOT / "plugins/files/app"))
import appkeys  # noqa: E402
import appkeys_test  # noqa: E402

HERE = Path(os.environ.get("APPKEYS_ROOT") or ROOT)
APP = "plugins/files/app/"
# The calls written down in place of done, by file
ASKED = {
    "FileActions": "copy paste trashPicked askRename askNew askGo openTerminal toggleBookmark restorePicked askDelete askEmpty",
    "Ops": "extract undo", "Launch": "open", "MailFiles": "send", "PrintPanel": "ask", "CompressPanel": "ask", "InfoPanel": "ask",
    "VersionsPanel": "ask", "OpenWith": "start", "FileMenu": "atCurrent", "shell": "open quit", "FilesWindow": "reload"}
PROBE = r"""
    IpcHandler {
        target: "probe"
        function put(text: string): string {
            const s = JSON.parse(text), at = win.home + "/" + (s.path || "Work"), m = win.manager
            // The filter's rows come after it is typed: the place is there once they have
            if (m.typed) { if (win.rows.length !== 2 || win.current !== 0) return "wait"; m.typed = false; m.asked = []; m.noting = true; return "ok" }
            m.noting = false
            win.showSettings = false; sheet.shown = false; win.claudeShown = false
            win.sidebarChoice = null; win.previewChoice = null
            if (quick.open) quick.close()
            if (s.trash ? !win.trashShown : win.trashShown || win.path !== at) { if (s.trash) win.showTrash(); else win.enter(at, ""); return "wait" }
            if (win.filtering || win.filter) win.endFilter()
            win.showHidden = false; win.sortBy = "name"; win.reversed = false; win.setting("tile", 128)
            win.showView(s.view || "list")
            win.history = [win.home + "/Play"]; win.future = [win.home + "/Rest"]; win.sideIndex = 1
            if (!win.fresh || win.loading || win.rows.length !== s.rows || places.entries.length < 4) return "wait"
            win.toList(); win.marks = ({}); win.current = s.at === undefined ? 1 : s.at
            if (s.side) { win.toSide(); win.sideIndex = 1 }
            if (s.field) { win.startFilter(); win.filter = "e"; header.field.text = "e"; win.current = 0; if (s.clicked) win.pane = "side"; m.typed = true; return "wait" }
            if (s.settings) win.showSettings = true
            if (s.sheet) sheet.shown = true
            if (s.look) { quick.toggle(); quick.probed.plays = s.look === "plays"; quick.probed.turns = s.look === "turns"; quick.probed.did = [] }
            m.asked = []; m.noting = true
            return "ok"
        }
        function state(): string {
            const short = p => p.replace(win.home, "~")
            return JSON.stringify({ path: win.trashShown ? "trash" : short(win.path), at: win.current, marks: win.marked.map(r => r.name),
                side: win.pane === "side" ? win.sideIndex : -1, view: win.columnsShown ? "columns" : win.gridShown ? "grid" : "list",
                field: win.fieldFocused, words: header.field.text, scope: win.inContents ? "text" : win.below ? "names" : "here", hidden: win.showHidden, sort: win.sortBy,
                reversed: win.reversed, tile: win.tile, preview: win.previewShown, sidebar: win.sidebarShown,
                settings: win.showSettings, sheet: sheet.shown, look: quick.open, back: win.history.length, on: win.future.length,
                asked: win.manager.asked.concat(quick.probed.did).map(short) })
        }
    }
"""
NOTE = """
    property var asked: []
    property bool noting: false
    property bool typed: false
    function note(what, given) { if (noting) asked = asked.concat([what + JSON.stringify(Array.from(given)).slice(1, -1).replace(/^(.+)$/, " $1")]); return noting }
"""
# The big preview's file: what plays, and what turns its pages, is said by the test
BODY = """import QtQuick
Item { property var c; property var file; property var info; property string failed; property bool active; property string helper
    property bool plays: false; property bool turns: false; property var did: []
    function page(d) { did = did.concat(["page " + d]) } function toggle() { did = did.concat(["play"]) }
    function skip(d) { did = did.concat(["skip " + d]) } function turn(d) { did = did.concat(["turn " + d]) } }
"""


def stand_ins():
    """The app's files with the calls of ASKED written down, and the probe in the window."""
    out = {}
    for name, calls in ASKED.items():
        path = APP + name + ".qml"
        text = (HERE / path).read_text()
        for f in calls.split():
            to = {"shell": "shell", "FilesWindow": "manager"}.get(name, "root.app.manager")
            text, n = re.subn(r"(    function %s\([^)]*\) \{)" % f, r'\1 if (%s.note("%s.%s", arguments)) return; ' % (to, name, f), text, count=1)
            assert n, (name, f)
        out[path] = text
    out[APP + "shell.qml"] = out[APP + "shell.qml"].replace("    id: shell\n", "    id: shell\n" + NOTE, 1)
    window = out[APP + "FilesWindow.qml"]
    assert "    AppTestKeys {}" in window
    out[APP + "FilesWindow.qml"] = window.replace("    AppTestKeys {}", PROBE + "    AppTestKeys {}", 1)
    look = appkeys_test.look((HERE / APP / "QuickLook.qml").read_text())
    out[APP + "QuickLook.qml"] = look.replace("    id: root\n", "    id: root\n    readonly property alias probed: body\n", 1)
    out[APP + "QuickLookBody.qml"] = BODY
    chat = "config/quickshell/kit/ClaudeChat.qml"       # whether there is a Claude to show is the machine's
    out[chat] = (HERE / chat).read_text().replace("    function turn(shown, show) {", "    function turn(shown, show) { win.manager.note('claude', []); return", 1)
    return out


def fill(home, env):
    appkeys_test.Files.fill(home, env)
    for i in range(20):         # more than a page of the list and a line of the grid
        (home / "Work" / ("f%02d.txt" % i)).write_text("Made up\n")
    places = json.loads((home / "places.json").read_text())
    (home / "places.json").write_text(json.dumps({**places, "downloads": str(home / "Rest")}))
    (home / "Work" / "zip.zip").write_text("")
    for i, f in enumerate(sorted((home / "Work").iterdir())):       # by time as by name, turned round
        os.utime(f, (10 ** 9 - i, 10 ** 9 - i))
    trash = [{"name": n, "path": "/made/up/" + n, "dir": False, "size": 1, "deleted": 1, "origin": "/made", "id": n} for n in ("one", "three", "two")]
    (home / "trash.json").write_text(json.dumps({"items": trash}))


STUBS = {**appkeys_test.Files.STUBS, "python3": appkeys_test.PYTHON.replace("echo '{\"items\": []}'", 'cat "$HOME/trash.json"')}
PAIRS = ("gg", "gh", "gd", "gj")
KEYS = [*"abcdefghijklmnopqrstuvwxyz", *"ABCDEFGHIJKLMNOPQRSTUVWXYZ", *"129/?.,~+=-", *PAIRS,
        *"Up Down Left Right Return Escape Tab Home End Delete BackSpace F2 Space Prior Next Menu".split(),
        *("shift+" + k for k in "Up Down Left Right Tab F10 Insert".split()), *("alt+" + k for k in "Up Down Left Right j 1 g b f".split()), "alt+f alt+f", "alt+z alt+i",
        *("ctrl+" + k for k in "Up Down Insert Delete BackSpace a b c f i j l n o p q r v x z , .".split()),
        *("meta+" + k for k in "Up Down BackSpace n l o p r j b , .".split()), *("ctrl+shift+" + k for k in "n . c v BackSpace".split())]
# Where the rest are as in the list
MOVES = [*"hjklostG/?", *PAIRS, *"Up Down Left Right Return Escape Tab Home End BackSpace Space Prior Next shift+Up shift+Down shift+Left shift+Right alt+g".split()]
CHORDS = [k for k in KEYS if "+" in k[1:] and " " not in k or k in ("Up", "Right", "Escape", "Return", "Tab", "Prior", "Next", "F2", "Menu", "Down")]
LOOK = [*"hjkloprsdpgG12/?", *"Up Down Left Right Return Escape Tab Home End Space Prior Next shift+Down ctrl+Down ctrl+BackSpace".split()]


def each(keys, does):
    return dict.fromkeys(keys.split(), does)


def at(i):
    return {"at": i}


def asks(*what):
    return {"asked": list(what)}


def go(path, back=2, **more):
    return {"path": path, "back": back, **more}


NAMES = ["Alpha", "Beta", "Delta", "Gamma", *("f%02d.txt" % i for i in range(20)), "zip.zip"]
FIND = {"field": True}
# The whole window's, in the sidebar too
WHOLE = {"?": {"sheet": True}, **each("/ ctrl+f", FIND), "2": go("~/Play"), "9": {}, "gh": go("~"), "gd": go("~/Rest"),
         **each("ctrl+n meta+n", asks('shell.open "~/Work",""')), **each("ctrl+l meta+l", asks("FileActions.askGo")),
         "ctrl+shift+n": asks("FileActions.askNew true"), **each("ctrl+r meta+r", asks("FilesWindow.reload")),
         **each("ctrl+b meta+b", {"sidebar": False}), **each("ctrl+j meta+j", asks("claude")), "ctrl+z": asks("Ops.undo"),
         "ctrl+q": asks("shell.quit true"), **each("ctrl+, meta+,", {"settings": True})}
FILES = {**each("ctrl+BackSpace meta+BackSpace ctrl+Delete ctrl+shift+BackSpace", asks("FileActions.trashPicked true")),
         **each("d Delete", asks("FileActions.trashPicked")), **each("c ctrl+c ctrl+shift+c ctrl+Insert", asks("FileActions.copy false")),
         **each("x ctrl+x", asks("FileActions.copy true")), **each("v p ctrl+v ctrl+shift+v shift+Insert", asks("FileActions.paste")),
         **each("r F2", asks("FileActions.askRename")), **each("n a", asks("FileActions.askNew false")), "b": asks("FileActions.toggleBookmark"),
         "T": asks("FileActions.openTerminal"), **each("I ctrl+i meta+i", asks("InfoPanel.ask")), "V": asks("VersionsPanel.ask"),
         "O": asks("OpenWith.start"), "z": asks("CompressPanel.ask"), "m": asks("MailFiles.send"), **each("ctrl+p meta+p", asks("PrintPanel.ask")),
         **each("Menu shift+F10", asks("FileMenu.atCurrent")), "Space": {"look": True},
         **each(". ctrl+. meta+. ctrl+shift+.", {"hidden": True}), ",": {"at": 2, "reversed": True}, "S": {"sort": "modified"},
         "i": {"preview": False}, "f": {**FIND, "scope": "names"}, "F": {**FIND, "scope": "text"}, "t": {"view": "grid"},
         "s": {**at(2), "marks": ["Beta"]}, "ctrl+a": {"marks": NAMES}}
PLACED = {"~": go("~"), **each("ctrl+Down meta+Down", go("~/Play")), "alt+Left": go("~/Play", 0), "alt+Right": go("~/Rest"),
          **each("BackSpace alt+Up", go("~"))}
STEPS = {**each("j gj Down", at(2)), **each("k Up gg Home Prior", at(0)), **each("G End", at(24)), "Next": at(15),
         "shift+Down": {**at(2), "marks": ["Beta", "Delta"]}, "shift+Up": {**at(0), "marks": ["Alpha", "Beta"]}}
OPENS = each("l o Right Return alt+Down ctrl+o meta+o", go("~/Work/Beta"))
SIDE = each("h Left Tab shift+Tab", {"side": 0})
# ⌥ + a letter: the first name with it, again the next; Beta is the only b, and picked already
JUMPS = {"alt+g": at(3), "alt+f": at(4), "alt+f alt+f": at(5), "alt+z alt+i": at(24)}
LIST = {**WHOLE, **FILES, **PLACED, **STEPS, **OPENS, **SIDE, **JUMPS}
# A line of the grid has three tiles, and h ← go up or to the sidebar only at its start
GRID = {**LIST, "t": {"view": "columns"}, **each("j gj Down", at(4)), **each("k Up", {}), **each("h Left", at(0)), **each("l Right", at(2)), "Next": at(7),
        "shift+Down": {**at(4), "marks": ["Beta", "f00.txt"]}, "shift+Up": {}, "shift+Left": {**at(0), "marks": ["Alpha", "Beta"]},
        "shift+Right": {**at(2), "marks": ["Beta", "Delta"]}, "+": {"tile": 192}, "=": {"tile": 192}, "-": {"tile": 96}}
BACK = {"side": -1}
SIDEBAR = {**{k: {**v, **BACK} if "path" in v or v == FIND or "sidebar" in v else v for k, v in WHOLE.items()}, "1": BACK,
           **each("j gj Down ctrl+Down meta+Down shift+Down", {"side": 2}), **each("k Up ctrl+Up meta+Up shift+Up gg Home", {"side": 0}),
           **each("G End", {"side": 3}), **each("l o Right Return ctrl+o meta+o", go("~/Play", **BACK)), **each("h Left Escape Tab shift+Tab", BACK)}
CLOSED = {"look": False}
OVER = {**each("j Down shift+Down", at(2)), **each("k Up", at(0)), **each("Space Escape", CLOSED), "Next": asks("page 1"), "Prior": asks("page -1"),
        **each("l o Return", go("~/Work/Beta", **CLOSED))}
def but(does, **more):
    """does with a set of keys changed: which=(keys, what)."""
    return {**does, **{k: v for keys, what in more.values() for k, v in each(keys, what).items()}}


TRASH = but({**WHOLE, **PLACED, **STEPS}, steps=("k Up gg Home Prior", at(0)), last=("j gj Down G End Next", at(2)),
            side=("h Left Tab shift+Tab", {"side": 3}), field=("/ ctrl+f", {}), other=("gd ctrl+Up", go("~/Rest")), space=("Space", {"look": True}),
            mark=("s", {**at(2), "marks": ["three"]}), up=("shift+Up", {**at(0), "marks": ["one", "three"]}),
            down=("shift+Down", {**at(2), "marks": ["three", "two"]}), gone=("d Delete", asks("FileActions.askDelete")), jump=("alt+t", at(2)),
            back=("u", asks("FileActions.restorePicked")), empty=("ctrl+shift+BackSpace", asks("FileActions.askEmpty")),
            **{k: (k, FILES[k]) for k in ("c", "x", "v", "r", "n", "ctrl+BackSpace")})
EDGE = but({**LIST, "t": {"view": "columns"}}, down=("j gj Down", at(3)), up=("k Up gg Home Prior shift+Up shift+Left", {}), right=("l Right", at(1)),
           into=("o Return", go("~/Work/Alpha")), mark=("s", {**at(1), "marks": ["Alpha"]}), page=("Next", at(6)),
           marks=("shift+Down", {**at(3), "marks": ["Alpha", "Gamma"]}), marked=("shift+Right", {**at(1), "marks": ["Alpha", "Beta"]}))
NOTE_TXT = asks('Launch.open "~/Work/Alpha/note.txt"')
INNER = but(LIST, out=("h Left BackSpace", go("~/Work")), opens=("l o Right Return", NOTE_TXT), last=("j gj Down G End Next alt+g", {}),
            mark=("s shift+Down", {"marks": ["note.txt"]}), up=("shift+Up", {**at(0), "marks": ["Inner", "note.txt"]}))
NONE = but(LIST, first=("j k s gg gj Up Down Home Prior Next", at(0)), mark=("shift+Up shift+Down", {**at(0), "marks": ["Alpha"]}),
           nothing=("l o Right Return Space", {}))
OUT = {"field": False}
LEFT = {**OUT, "words": ""}
FIELD = {**{k: v for k, v in LIST.items() if k.startswith("ctrl+")}, **each("Right ctrl+o", go("~/Work/Beta", **LEFT)), "Escape": {**LEFT, "at": 1}, "Home Left": {**OUT, "side": 0},
         "F2": LIST["F2"], **each("Menu shift+F10", LIST["Menu"]), "Next": at(1), "shift+Up": {"marks": ["Beta"]},
         **each("Tab shift+Tab ctrl+f", {"scope": "names"}), **each("Down Return shift+Down alt+Down", OUT), "ctrl+Down": go("~/Play", **LEFT),
         "alt+Up": go("~", **LEFT), "ctrl+,": {**OUT, "settings": True}, **each("ctrl+BackSpace ctrl+shift+BackSpace", {"words": "", "at": 1}),
         **each("ctrl+a ctrl+c ctrl+x ctrl+v ctrl+shift+c ctrl+shift+v ctrl+z ctrl+Insert ctrl+Delete", {})}
SHUT = {"settings": False}
SETTINGS = {**each("Escape ctrl+, meta+,", SHUT), **{k: WHOLE[k] for k in ("ctrl+q", "ctrl+z", "ctrl+b", "meta+b")}}
SHEET = {k: {**LIST.get(k, {}), "sheet": False} for k in ("j", "d", "?", "w", "Escape", "ctrl+BackSpace", "ctrl+f", "Tab")}
# A place, its keys, and what each changes there: a key not named does nothing
PLACES = {
    "list": ({"rows": 25}, KEYS, LIST),
    "grid": ({"rows": 25, "view": "grid"}, KEYS, GRID),
    "sidebar": ({"rows": 25, "side": True}, KEYS, SIDEBAR),
    "trash": ({"rows": 3, "trash": True}, [*MOVES, "alt+t", *"ducxvrn", *"Delete ctrl+BackSpace ctrl+shift+BackSpace ctrl+f ctrl+Up".split()], TRASH),
    "grid's edge": ({"rows": 25, "view": "grid", "at": 0}, MOVES, EDGE),
    "columns": ({"rows": 25, "view": "columns"}, MOVES, {**LIST, "t": {"view": "list"}}),
    "inner": ({"rows": 2, "path": "Work/Alpha"}, MOVES, INNER),
    "zip": ({"rows": 25, "at": 24}, [*"lo", "Right", "Return", "ctrl+o", "e"],
            {**each("l Right", go("~/Work/zip.zip")), **each("o Return e", asks('Ops.extract "~/Work/zip.zip"')), "ctrl+o": asks('Launch.open "~/Work/zip.zip"')}),
    "none": ({"rows": 25, "at": -1}, MOVES, NONE),
    "field": ({"rows": 25, "field": True}, [k for k in CHORDS if k[:4] not in ("meta", "alt+") or k in ("alt+Up", "alt+Down")] + ["Home Left"], FIELD),
    # Clicked while the keys were in the sidebar
    "clicked field": ({"rows": 25, "field": True, "clicked": True}, ["Tab", "shift+Tab"], each("Tab shift+Tab", {"scope": "names"})),
    "settings": ({"rows": 25, "settings": True}, CHORDS, SETTINGS),
    "sheet": ({"rows": 25, "sheet": True}, [*"jd?w", "Escape", "ctrl+BackSpace", "ctrl+f", "Tab"], SHEET),
    "look": ({"rows": 25, "look": "plain"}, LOOK, OVER),
    "look plays": ({"rows": 25, "look": "plays"}, LOOK, {**OVER, "p": asks("play"), "Left": asks("skip -5"), "Right": asks("skip 5")}),
    "look turns": ({"rows": 25, "look": "turns"}, LOOK, {**OVER, "Left": asks("turn -1"), "Right": asks("turn 1")}),
}


PART = 45                       # keys to a window: it takes a while to start, and the parts run side by side


class Window:
    """Files' window, put in a place before each key."""

    def __init__(self, place):
        self.app = appkeys.App(APP.rstrip("/"), fill, stubs=STUBS, root=HERE, stand_ins=stand_ins(), stays=("listing.py",))
        self.place, self.was = json.dumps(place), None
        self.app.until(lambda s: len(s["nav"]) == 4)

    def state(self):
        out = self.app.call("probe", "state")
        assert out.startswith("{"), out + self.app.output()
        return json.loads(out)

    def put(self):
        end = time.monotonic() + appkeys.DATA
        while (out := self.app.call("probe", "put", self.place)) != "ok":
            assert out == "wait" and time.monotonic() < end, out + self.app.output()
            time.sleep(0.03)
        self.app.state(20)

    def did(self, key):
        """What the key changed."""
        self.put()
        # The place is the same before each key: read once, as each reading starts a program
        self.was = self.was or self.state()
        self.app.press(*(key if key in PAIRS else key.split()))
        now = self.state()
        if re.fullmatch(r"alt\+[a-z].*", key):
            time.sleep(0.8)         # the next letter is a start of its own, not one with this (kit/NameJump.qml)
        out = {k: v for k, v in now.items() if v != self.was[k]}
        # Another folder: which row it starts on and how it shows are not the key's
        # Another scope's rows come when the search has them
        return {k: v for k, v in out.items() if not ("path" in out and k in ("at", "on", "view") or "scope" in out and k == "at")}


def table(place, keys):
    w = Window(PLACES[place][0])
    try:
        return {k: w.did(k) for k in keys}, w.app.output()
    finally:
        w.app.close()


def tables(places):
    """{place: ({key: what it changed}, the logs)}"""
    parts = [(p, PLACES[p][1][i::n]) for p in places for n in [len(PLACES[p][1]) // PART + 1] for i in range(n)]
    out = {p: ({}, []) for p in places}
    with ThreadPoolExecutor(min(len(parts), 2 * len(os.sched_getaffinity(0)))) as pool:
        for (p, _), (did, log) in zip(parts, pool.map(lambda x: table(*x), parts)):
            out[p][0].update({k: v for k, v in did.items() if v})
            out[p][1].append(log)
    return out


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class OwnKeys(unittest.TestCase):
    maxDiff = None

    def test_places(self):
        for name, (got, logs) in tables(PLACES).items():
            with self.subTest(place=name):
                self.assertEqual(got, {k: v for k, v in PLACES[name][2].items() if v and k in PLACES[name][1]})
                self.assertNotIn("AppKeys: ", "".join(logs))


if __name__ == "__main__":
    if "--table" in sys.argv:
        for name, (did, _) in tables(sys.argv[2:] or PLACES).items():
            print(name, json.dumps(did, ensure_ascii=False, indent=1))
    else:
        unittest.main()
