#!/usr/bin/env python3
"""What each of Mail's keys does (#5690), beside appkeys_test.py, which holds the shared ones to their meaning: in the list, the
folders, the open thread, a narrow window's list and thread, the search, under Claude, over a panel and in a message's own
window. Each key is pressed from the same state, on made-up mail; what it asks for is written down in place of being done, so
nothing moves. APPKEYS_ROOT: another checkout's app, `--table`: what they did."""
import json
import os
import re
import shutil
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
sys.path.insert(0, str(ROOT / "plugins/mail/app"))
import appkeys  # noqa: E402
import appkeys_test  # noqa: E402

HERE = Path(os.environ.get("APPKEYS_ROOT") or ROOT)
APP = "plugins/mail/app/"
# What the keys ask for, by file and the name its window has there: said, not done
ASKED = {
    "shell.qml": ("win", "open pickFolder pickAccount scrollMessage compose openBrowser openWindow viewSource showClaude claudeKeys writeNote reload searchAgain"),
    "Actions.qml": ("win", "archive trash spam emptyFolder toggleRead markAllRead undo"),
    "SortMenus.qml": ("win", "moveMenu askDelete askRename newFolder"),
    "RowMenu.qml": ("win", "atCurrent copy"),
    "Cut.qml": ("win", "paste"),
    "Writing.qml": ("win", "quit enter"),
    "Thread.qml": ("app", "copy toggleQuotes"),
    "ThreadPick.qml": ("app", "step write remove"),
}
PROBE = r"""
        property bool probing: false
        property var asked: []
        // The keys of the list alone are looked at: a list's row, a folder and a scroll are said by what they are
        function probed(what, args) {
            if (!probing) return false
            if (what === "reload" || what === "searchAgain") return true          // the list stays as it is put
            const a = [...args]
            // Whether the keys stay in the folders shows in side
            if (what === "pickFolder") { if (!a[1]) PANE.pane = "list"; list.forceActiveFocus(); a.length = 1 }
            if (what === "scrollMessage") {
                const d = Math.abs(a[0]), to = d === arrowStep ? "" : d === reader.height - 80 ? "page " : "end "
                a[0] = to + (a[0] < 0 ? "up" : "down")
            }
            if (what === "copy" && a.length) a[0] = a[0].length
            asked = asked.concat([[what, ...a.filter(x => typeof x !== "function" && x !== undefined)].join(" ")])
            if (what === "open") { current = a[0]; picked = []; marking = false }
            if (what === "enter") a[0]()
            return true
        }
        IpcHandler {
            target: "probe"
            function put(text: string): void {
                const s = JSON.parse(text)
                win.probing = true; nm.probed = win.probed
                win.showSettings = false; win.claudeShown = !!s.claude; win.confirm = null; toast.hide(); win.cuts.clear()
                win.foldersChoice = s.folders === undefined ? null : s.folders
                win.search.text = s.words || ""; finder.all = true
                win.folder = s.folder === undefined ? 2 : s.folder; win.current = 2; reading.shown = win.threads[2].thread
                win.picked = (s.picked || []).map(i => win.threads[i].thread); win.anchorId = win.threads[2].thread; win.marking = !!s.marking
                win.readerOpen = !!s.reading; win.htmlMode = 0
                reader.pick.message = s.note === undefined ? "" : "made-up-2@example.com"; reader.pick.note = s.note || ""
                if (s.cut) win.cuts.take()
                PANE.pane = s.pane || "list"
                if (s.on === "field") win.search.forceActiveFocus()
                else if (s.on === "claude") claude.offers.forceActiveFocus()
                else win.list.forceActiveFocus()
                if (s.settings) win.showSettings = true
                sheet.shown = !!s.sheet
                win.asked = []
            }
            function did(place: string, keys: string): string { return win.each(this, place, keys, testKeys.probe) }
            function state(): string {
                return JSON.stringify({ asked: win.asked, at: win.current, side: PANE.at === "folders", picked: win.picked.length, marking: win.marking,
                    on: win.list.activeFocus ? "list" : win.search.children.length && win.search.activeFocus ? "field" : settingsPanel.activeFocus ? "settings" : "",
                    reading: win.readerOpen, html: win.htmlMode, sheet: sheet.shown, settings: win.showSettings, folders: win.showFolders,
                    cut: win.cuts.threads.length, words: win.search.text, all: finder.all, note: [reader.pick.message !== "", reader.pick.note].join(" ") })
            }
            function thread(): void {
                win.probing = false
                nm.show(win.threads[2].thread, m => { win.apart = messageWindow.createObject(shell, { msgs: m, threadId: win.threads[2].thread, win: win, ops: ops }); win.probing = true })
            }
        }
        property var apart: null
        // What each of keys changes from place, by the key: all of it happens at once, as nothing asked for is done
        function each(ipc, place, keys, probe) {
            const out = {}
            for (const chord of keys.split(" ")) {
                ipc.put(place)
                const was = JSON.parse(ipc.state())
                const typed = chord === "gg" ? ["g", "g"] : [chord]
                if (probe.type) probe.type(typed); else typed.forEach(k => probe.press(k))     // an older APPKEYS_ROOT has no type()
                if (typeof ipc.state !== "function") { out[chord] = { open: false }; break }      // a message's window, closed
                const now = JSON.parse(ipc.state()), d = {}
                for (const k in now) if (JSON.stringify(now[k]) !== JSON.stringify(was[k])) d[k] = now[k]
                if (Object.keys(d).length) out[chord] = d
            }
            return JSON.stringify(out)
        }
"""
# In the message's own window: keys pressed there, and the window made the active one, as its Shortcuts are its own
APART_PROBE = r"""
    AppTestProbe { id: probe }
    IpcHandler {
        target: "apart"
        function put(text: string): void {
            const s = JSON.parse(text)
            probe.Window.window.requestActivate()
            if (source.shown) source.close(); mw.htmlMode = 0; keys.shown = !!s.sheet; thread.contentY = 1000; if (!s.menu) thread.forceActiveFocus()
            thread.pick.message = s.note === undefined ? "" : "made-up-2@example.com"; thread.pick.note = s.note || ""
            const m = [...thread.contentItem.children, ...thread.children].find(x => x.message && x.note), menu = [...m.children].find(x => x.shown !== undefined)
            // It stays open from key to key: closing gives the focus back a moment later
            if (s.menu && !menu.shown) m.note(thread, Qt.point(200, 200), { message: "made-up-2@example.com", id: "n2" })
            win.asked = []
        }
        function did(place: string, keys: string): string { return win.each(this, place, keys, probe) }
        function state(): string {
            const a = win.asked, y = thread.contentY
            return JSON.stringify({ asked: a.map(x => x.replace(/ \[object.*/, "").replace(/,?\[object.*/, "")), open: mw.visible, html: mw.htmlMode, scroll: Math.round(y), sheet: keys.shown,
                source: source.shown, note: [thread.pick.message !== "", thread.pick.note].join(" ") })
        }
    }
"""
TEXT = "\n".join("Made up line %d.\n" % i for i in range(120))


def stand_ins(apart):
    out = {}
    for name, (win, names) in ASKED.items():
        text = (HERE / APP / name).read_text()
        for f in names.split():
            text, n = re.subn(r"^(\s*function %s\(.*?\) \{)" % f, r'\1 if (%s.probed("%s", arguments)) return;' % (win, f), text, count=1, flags=re.M)
            assert n == 1, (name, f)
        out[APP + name] = text
    mark = "        AppTestKeys {}"
    pane = "panes" if "Panes {" in out[APP + "shell.qml"] else "keys"
    assert mark in out[APP + "shell.qml"]
    out[APP + "shell.qml"] = out[APP + "shell.qml"].replace(mark, PROBE.replace("PANE", pane) + "        AppTestKeys { id: testKeys }", 1)
    # The round of every 30 s reads the list anew: come between two keys, on a slow machine, it opened a thread there (#6018)
    timed = "Timer { interval: 30000; running: "
    assert timed in out[APP + "shell.qml"]
    out[APP + "shell.qml"] = out[APP + "shell.qml"].replace(timed, timed + "!win.probing && ", 1)
    text = (HERE / APP / "MessageWindow.qml").read_text()
    assert "    AppTestKeys {}" in text
    out[APP + "MessageWindow.qml"] = text.replace("import Quickshell\n", "import Quickshell\nimport Quickshell.Io\n", 1).replace(
        "    AppTestKeys {}", APART_PROBE + "    //", 1)
    out[APP + "ComposeWindow.qml"] = (HERE / APP / "ComposeWindow.qml").read_text().replace("AppTestKeys {}", "")
    kit = "config/quickshell/kit/AppTestKeys.qml"
    text = (HERE / kit).read_text().replace("Loader { active: keys.testwin", "readonly property alias probe: loader.item\n    Loader { id: loader; active: keys.testwin")
    # A message's window has only its own Shortcuts, as on the desktop: AppTestKeys gives the program's to each
    out[kit] = text.replace("if (testwin && Window.contentItem) widen(Window.contentItem, 0)", "") if apart else text
    text = (HERE / APP / "Notmuch.qml").read_text()
    out[APP + "Notmuch.qml"] = re.sub(r"^(\s*function nightmail\((\w+).*\{)", r"    property var probed: () => false\n\1 if (probed(\2.join(' '), [])) return;", text, count=1, flags=re.M)
    return out


def fill(home, env):
    appkeys_test.Mail.fill(home, env)
    conf = home / ".config/nightmail/account.conf"
    conf.write_text(conf.read_text() + "[account two]\nname = Two\naddress = two@example.org\nsmtp = localhost:9\n"
                    "password-cmd = false\nsent = two/Sent\ndrafts = two/Drafts\n")
    for f in (home / "Mail/one").glob("*/cur/*"):           # long enough to scroll
        f.write_text(f.read_text() + TEXT)


KEYS = ("j k h l o g G t n r d s x c v p e a f u m w b i 1 7 9 / ? . ! # J K H R U A D E F M N O S T Up Down Left Right Return Escape Tab Home End "
        "Delete BackSpace F2 Space shift+Space Prior Next shift+Up shift+Down shift+Tab shift+Return shift+BackSpace shift+Delete alt+Up alt+Down "
        "alt+f ctrl+Up ctrl+Down ctrl+Tab ctrl+shift+Tab ctrl+BackSpace meta+BackSpace ctrl+shift+BackSpace meta+shift+BackSpace ctrl+shift+Delete "
        "ctrl+Delete ctrl+n meta+n ctrl+shift+n ctrl+f ctrl+b meta+b ctrl+j meta+j ctrl+r ctrl+z ctrl+a meta+a ctrl+c meta+c ctrl+Insert ctrl+x meta+x "
        "ctrl+v shift+Insert ctrl+, ctrl+q ctrl+shift+c ctrl+alt+u ctrl+e ctrl+u ctrl+d ctrl+s ctrl+t ctrl+1 ctrl+?").split()


def each(keys, does):
    return dict.fromkeys(keys.split(), does)


def asks(*what):
    return {"asked": list(what)}


def also(does, more):
    """does, each key with more."""
    return {k: {**v, **more} for k, v in does.items()}


OUT, FIELD, SHEET = {"side": False}, {"on": "field"}, {"sheet": True}
# ⌘ keys do the same from anywhere
CMD = {**each("ctrl+n meta+n", asks("compose new")), "ctrl+shift+n": asks("newFolder"), "ctrl+f": FIELD, **each("ctrl+b meta+b", {"folders": False}),
       **each("ctrl+j meta+j", asks("showClaude true")), "ctrl+r": asks("sync"), "ctrl+z": asks("undo"), "ctrl+,": {"on": "settings", "settings": True},
       "ctrl+q": asks("quit false"), "ctrl+shift+c": asks("compose claude"), "ctrl+alt+u": asks("viewSource"), "ctrl+?": SHEET}
# In the list and beside the folders
BOTH = {**CMD, **each("t T", {"html": 1}), **each("n N", asks("compose new")), "/": FIELD, "?": SHEET, ".": asks("toggleQuotes"), "H": asks("openBrowser"),
        "U": asks("markAllRead 2 true"), **each("Space Next", asks("scrollMessage page down")), **each("shift+Space Prior", asks("scrollMessage page up")),
        **each("ctrl+Tab ctrl+shift+Tab", asks("pickAccount 1 true")), **each("c ctrl+c meta+c ctrl+Insert", asks("copy 1")),
        **each("v p ctrl+v shift+Insert", asks("paste")), "ctrl+Up": asks("pickFolder 1"), "ctrl+Down": asks("pickFolder 3"),
        **each("1 ctrl+1", asks("pickFolder 0")), "7": asks("pickFolder 6"),
        **each("ctrl+shift+BackSpace meta+shift+BackSpace ctrl+shift+Delete", asks("emptyFolder"))}
NEXT, BEFORE, FIRST, LAST, DELETES = "j Down alt+Down", "k Up alt+Up", "gg Home", "G End", \
    "d D Delete BackSpace shift+BackSpace shift+Delete ctrl+BackSpace meta+BackSpace ctrl+Delete"
SIDEWAYS, OPENS = "h Left Tab shift+Tab", "l o O Return shift+Return"
LIST = {**BOTH, **{k: {**asks("open %d" % i), "at": i} for i, ks in ((3, NEXT), (1, BEFORE), (0, FIRST), (4, LAST)) for k in ks.split()},
        **each(SIDEWAYS, {"side": True}), **each(OPENS, asks("enter", "openWindow 2")), **each(DELETES + " #", asks("trash")), "!": asks("spam"),
        **each("a A e E", asks("archive")), "r": asks("compose all"), "R": asks("compose reply"), **each("f F", asks("compose forward")),
        "u": asks("toggleRead"), **each("m M", asks("moveMenu")), "w": asks("step 1"), "b": asks("step -1"), "i": asks("write"),
        **each("s S", {"at": 3, "picked": 1, "marking": True}), **each("J shift+Down", {"at": 3, "picked": 2}), **each("K shift+Up", {"at": 1, "picked": 2}),
        **each("ctrl+a meta+a", {"picked": 5}), **each("x ctrl+x meta+x", {"cut": 1})}
FOLDERS = {**BOTH, **also({k: BOTH[k] for k in ("1", "ctrl+1", "7", "ctrl+b", "meta+b")}, OUT), **each("j J Down shift+Down alt+Down", asks("pickFolder 3")),
           **each("k K Up shift+Up alt+Up", asks("pickFolder 1")), **each(FIRST, asks("pickFolder 0")), **each(LAST, asks("pickFolder 6")),
           **each(SIDEWAYS + " l o Right Return shift+Return Escape", OUT)}
PAGES = {"Prior": {**asks("open 0"), "at": 0}, "Next": {**asks("open 4"), "at": 4}}
NO_FOLDERS = {**each(SIDEWAYS, None), **each("ctrl+b meta+b", {"folders": True})}
MARKS = {**each(NEXT, {"at": 3}), **each(BEFORE, {"at": 1}), **each("w b i", None), **each("J shift+Down", {"at": 3, "picked": 2, "marking": False}),
         **each("K shift+Up", {"at": 1, "picked": 2, "marking": False}), "Escape": {**asks("open 2"), "picked": 0, "marking": False}}
THREAD = {**NO_FOLDERS, **each("h Left", {"reading": False}), **each("s S", None), **each(LAST, asks("scrollMessage end down")),
          **each(FIRST, asks("scrollMessage end up"))}
CLAUDE_HIDES = each("ctrl+j meta+j", asks("showClaude false"))
APART = {**each("t T", {"html": 1}), "r": asks("compose all"), "R": asks("compose reply"), **each("f F", asks("compose forward")), "w": asks("step 1"),
         "b": asks("step -1"), "i": asks("write"), **each("? ctrl+?", SHEET), ".": asks("toggleQuotes"), "H": asks("openBrowser"),
         **each("Up shift+Up alt+Up ctrl+Up", {"scroll": 920}), **each("Down shift+Down alt+Down ctrl+Down", {"scroll": 1080}),
         "Space": {"scroll": 1820}, "shift+Space": {"scroll": 180}, "ctrl+z": asks("undo"), **each("ctrl+c meta+c ctrl+Insert", asks("copy")),
         "ctrl+shift+c": asks("compose claude"), "ctrl+alt+u": {"source": True}, "Escape": {"open": False}}


def under_sheet(does, leave):
    """With the sheet up a key closes it and does its own thing too; the ⌘ keys in leave are done under it."""
    quiet = [k for k in ALL if k not in leave.split()]
    return {**does, **{k: {**(does.get(k) or {}), "sheet": False} for k in quiet}}


ALL = [*KEYS, "gg"]
MENU_KEYS = "d r shift+Up ctrl+Up ctrl+BackSpace meta+BackSpace ctrl+c meta+c ctrl+Insert ctrl+z Return".split()       # ⏎ closes it: last
NOTE = {**each(DELETES, asks("remove n1")), **each("Return shift+Return", asks("write made-up-2@example.com n1")), "Escape": {"note": "false "}}
TYPED = [k for k in ALL if len(k) == 1 or k in ("gg", "Space", "shift+Space", "BackSpace", "shift+BackSpace", "ctrl+BackSpace", "meta+BackSpace",
                                                 "ctrl+shift+BackSpace", "meta+shift+BackSpace", "meta+a", "meta+c", "meta+x")]
# A place: the window's width, how it is put, and what each key does there. A key not named does nothing
PLACES = {
    "list": (1440, {}, LIST),
    "selected": (1440, {"picked": [2, 3]}, {**LIST, **also({k: LIST[k] for k in " ".join((NEXT, BEFORE, FIRST, LAST)).split()}, {"picked": 0}),
                 **each("x ctrl+x meta+x", {"cut": 2}), **each("c ctrl+c meta+c ctrl+Insert", asks("copy 2")), **each("w b i", None),
                 **each("J shift+Down", {"at": 3}), **each("K shift+Up", {"at": 1}), "Escape": {**asks("open 2"), "picked": 0}}),
    "marking": (1440, {"picked": [1], "marking": True}, {**LIST, **MARKS, **each(FIRST, {"at": 0}), **each(LAST, {"at": 4}), **each("s S", {"at": 3, "picked": 2})}),
    "cut": (1440, {"cut": True}, {**LIST, **each("x ctrl+x meta+x", None), "Escape": {"cut": 0}}),
    "message": (1440, {"note": ""}, {**LIST, "Escape": {"note": "false "}}),
    "note": (1440, {"note": "n1"}, {**LIST, **NOTE}),
    "folders": (1440, {"pane": "folders"}, FOLDERS),
    "own folder": (1440, {"pane": "folders", "folder": 6}, {
        **FOLDERS, **each("j J Down shift+Down alt+Down ctrl+Down", None), **each("k K Up shift+Up alt+Up ctrl+Up", asks("pickFolder 5")), "F2": asks("askRename 6"),
        "U": asks("markAllRead 6 true"), **each(DELETES.replace(" D ", " ") + " ctrl+shift+BackSpace meta+shift+BackSpace ctrl+shift+Delete", asks("askDelete 6"))}),
    "searched": (1440, {"words": "Made"}, {**LIST, "alt+f": {"all": False}}),
    "field": (1440, {"words": "Made", "on": "field"}, {
        **{k: v for k, v in CMD.items() if k not in ("ctrl+f", "ctrl+z")}, **each("Down Return shift+Down shift+Return alt+Down", {"on": "list"}),
        **each("Tab shift+Tab alt+f ctrl+Tab ctrl+shift+Tab", {"all": False}), "Escape": {"on": "list", "words": ""}}),
    "no folders": (1440, {"folders": False}, {**LIST, **NO_FOLDERS}),
    "narrow list": (600, {}, {**LIST, **NO_FOLDERS, **PAGES, **each(OPENS, {**asks("enter", "open 2"), "reading": True}), "Right": {**asks("open 2"), "reading": True},
                              **each("w b", None), "i": asks("writeNote")}),
    "narrow folders": (600, {"folders": True, "pane": "folders"}, {**FOLDERS, **PAGES}),
    "narrow thread": (600, {"reading": True}, {**LIST, **THREAD, "Up": asks("scrollMessage up"), "Down": asks("scrollMessage down"), "Escape": {"reading": False}}),
    "narrow thread marking": (600, {"reading": True, "picked": [1], "marking": True}, {**LIST, **THREAD, **MARKS}),
    "under Claude": (600, {"claude": True}, {
        **CMD, **CLAUDE_HIDES, **each("/ ctrl+f", {**asks("showClaude false"), **FIELD}), "?": SHEET, "Return": asks("claudeKeys"),
        **each("ctrl+b meta+b Escape", asks("showClaude false"))}),
    "Claude's cards": (1440, {"claude": True, "on": "claude"}, {**CMD, **CLAUDE_HIDES, "/": FIELD}),
    "settings": (1440, {"settings": True}, {
        **{k: v for k, v in CMD.items() if k not in ("ctrl+f", "ctrl+j", "meta+j", "ctrl+alt+u", "ctrl+?")},
        # What its rows change is in rules_settings_test.py: opened anew for each key, only the first one is reached here
        **each("Escape ctrl+,", {"on": "list", "settings": False})}),
    "sheet": (1440, {"sheet": True}, under_sheet(LIST, "ctrl+n meta+n ctrl+shift+n ctrl+f ctrl+b meta+b ctrl+j meta+j ctrl+r ctrl+z ctrl+, ctrl+q ctrl+shift+c ctrl+alt+u")),
}
APARTS = {"window": ({}, APART), "window's message": ({"note": ""}, {**APART, "Escape": NOTE["Escape"]}),
          "window's note": ({"note": "n1"}, {**APART, **{k: NOTE[k] for k in "d Delete BackSpace ctrl+BackSpace meta+BackSpace Return Escape".split()}}),
          # Another note's menu over it: ⌘⌫ doesn't delete the note picked under it
          "window's menu": ({"note": "n1", "menu": True}, {"ctrl+z": asks("undo"), "Return": asks("write made-up-2@example.com n2")}),
          "window's sheet": ({"sheet": True}, under_sheet(APART, "ctrl+z ctrl+shift+c ctrl+alt+u ctrl+q Escape"))}


def table(name):
    """What each key changed, and asked for, in the place; and the log."""
    apart = name in APARTS
    width, place = (1440, APARTS[name][0]) if apart else PLACES[name][:2]
    with appkeys.App("plugins/mail/app", fill, stubs=appkeys_test.Mail.STUBS, root=HERE, stand_ins=stand_ins(apart)) as app:
        app.until(lambda s: len(s["rows"]) == 5 and len(s["nav"]) == 8)
        app.resize(width)
        app.call("probe", "put", json.dumps({} if apart else place))
        if apart:
            app.call("probe", "thread")
            app.state(600)
        target = "apart" if apart else "probe"
        app.call(target, "put", json.dumps(place))
        app.state(200)
        # Esc closes a message's window: last
        keys = MENU_KEYS if "menu" in place else [k for k in KEYS if k != "Escape"] + ["gg", "Escape"]
        got = {}
        for i in range(0, len(keys), 12):           # a busy machine is slow: a call has 20 s
            out = app.call(target, "did", json.dumps(place), " ".join(keys[i:i + 12]))
            assert out.startswith("{"), out + app.output()
            got.update(json.loads(out))
        return got, app.output()


@unittest.skipUnless(appkeys.available() and shutil.which("notmuch"), "needs Quickshell (qs) and notmuch")
class OwnKeys(unittest.TestCase):
    maxDiff = None

    def test_places(self):
        want = {**{name: p[2] for name, p in PLACES.items()}, **{name: p[1] for name, p in APARTS.items()}}
        with ThreadPoolExecutor(6) as pool:
            for name, (got, log) in zip(want, pool.map(table, want)):
                if name == "field":         # a letter is written
                    for k in TYPED:
                        self.assertEqual(list(got.pop(k)), ["words"], k)
                with self.subTest(place=name):
                    self.assertEqual(got, {k: v for k, v in want[name].items() if v})
                    self.assertNotIn("AppKeys: ", log)


if __name__ == "__main__":
    if "--table" in sys.argv:
        with ThreadPoolExecutor(6) as pool:
            for name, (got, log) in zip([*PLACES, *APARTS], pool.map(table, [*PLACES, *APARTS])):
                for k, v in got.items():
                    print("%s\t%s\t%s" % (name, k, json.dumps(v, ensure_ascii=False)))
                print("%s\tLOG\t%s" % (name, [ln for ln in log.splitlines() if "AppKeys: " in ln or "Error" in ln or "WARN" in ln][:6]))
    else:
        unittest.main()
