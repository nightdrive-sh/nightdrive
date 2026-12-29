#!/usr/bin/env python3
"""What each of Calendar's keys does (#5696), beside appkeys_test.py, which holds the shared ones to their meaning: in the
month, the agenda, the sidebar, a search's results and its field, and what ⌘ keys do over a panel and in Claude. Each key is
pressed from the same state, on made-up events of these days. APPKEYS_ROOT: another checkout's app, `--table`: what they did."""
import datetime
import json
import os
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
sys.path.insert(0, str(ROOT / "plugins/calendar/app"))
import appkeys  # noqa: E402
import appkeys_test  # noqa: E402

HERE = Path(os.environ.get("APPKEYS_ROOT") or ROOT)
SHELL = "plugins/calendar/app/shell.qml"
PROBE = r"""
        IpcHandler {
            target: "probe"
            function put(text: string): void {
                const s = JSON.parse(text)
                for (const p of [eventPanel, editor, deleter, colorPicker, settingsPanel]) if (p.visible) p.close()
                toast.hide()
                sheet.shown = !!s.sheet
                win.claudeShown = false; win.sidebarChoice = true; win.view = s.view || "month"; win.day = s.day
                win.source = 1; PANE.pane = s.pane || "view"
                if (s.search) { win.searching = true; searchView.text = "Event"; if (!searchView.found.length) searchView.search() }
                else win.searching = false
                if (s.search === "field") searchView.open(); else win.refocus()
            }
            // Apart from put: a new day's events set it to the first
            function pick(n: int): void { agenda.current = n; const l = [...searchView.children].find(x => x.currentEvent !== undefined); if (l) l.current = n }
            function offer(): void { win.say("Offered", true, false, "Undo", () => win.title = "undone") }
            function state(): string {
                const l = win.searching ? [...searchView.children].find(x => x.currentEvent !== undefined) : agenda
                return JSON.stringify({ day: win.day, view: win.view, source: win.source, side: PANE.inSidebar, searching: win.searching,
                    field: win.searching && searchView.inField, words: searchView.text, at: l.current, count: l.eventCount, sidebar: win.sidebarShown, claude: win.claudeShown,
                    sheet: sheet.shown, toast: toast.shown, title: win.title, event: eventPanel.visible, editor: editor.visible, asks: deleter.visible,
                    color: colorPicker.visible, settings: settingsPanel.visible })
            }
        }
"""
TODAY = datetime.date.today()
DAY = TODAY + datetime.timedelta(days=1)        # t goes to today


def month(n):
    """The first of the month before or after DAY's."""
    at = DAY.year * 12 + DAY.month - 1 + n
    return datetime.date(at // 12, at % 12 + 1, 1)


def on(days):
    return {"day": (DAY + datetime.timedelta(days=days)).isoformat()}


def each(keys, does):
    return dict.fromkeys(keys.split(), does)


KEYS = ("j k h l o g G t n r d s x c v p e 1 2 3 9 / ? [ ] Up Down Left Right Return Escape Tab Home End Delete BackSpace F2 "
        "Prior Next shift+Up shift+Down shift+Tab shift+m shift+w shift+d shift+a shift+c ctrl+Up ctrl+Down meta+Up meta+Down "
        "meta+Left meta+Right ctrl+BackSpace meta+BackSpace ctrl+n ctrl+f ctrl+b ctrl+j ctrl+r ctrl+z ctrl+a ctrl+c ctrl+,").split()
# ⌘ keys do the same from anywhere
CMD = {"ctrl+n": {"editor": True}, "ctrl+f": {"searching": True, "field": True}, "ctrl+b": {"sidebar": False}, "ctrl+j": {"claude": True},
       "ctrl+r": {"toast": True}, "ctrl+,": {"settings": True}}
BOTH = {**CMD, "/": CMD["ctrl+f"], "n": CMD["ctrl+n"], "?": {"sheet": True}, "t": on(-1), "shift+c": {"color": True},
        "shift+w": {"view": "week"}, "shift+d": {"view": "day"}, "ctrl+Up": {"source": 0}, "ctrl+Down": {"source": 2},
        "1": {"source": 0}, "3": {"source": 2}}
DAYS = {**each("h Left", on(-1)), **each("l Right", on(1))}
MONTHS = {**each("Prior [", {"day": month(-1).isoformat()}), **each("Next ]", {"day": month(1).isoformat()}), "shift+a": {"view": "agenda"}}
OUT = {"side": False}
ROWS = {**each("k Up shift+Up", {"at": 0}), **each("j Down shift+Down", {"at": 2}), **each("Home gg", {"at": 0}), **each("End G", {"at": "last"}),
        **each("o Return", {"event": True}), **each("d Delete BackSpace ctrl+BackSpace meta+BackSpace", {"asks": True})}
# A place, and what each key changes there: a key not named does nothing
WANT = {
    "month": ({}, {**BOTH, **MONTHS, **DAYS, **each("k Up shift+Up", on(-7)), **each("j Down shift+Down", on(7)), **each("o Return", {"event": True}),
                   **each("Tab shift+Tab", {"side": True})}),
    "agenda": ({"view": "agenda"}, {**BOTH, **DAYS, **ROWS, **each("Prior [", on(-30)), **each("Next ]", on(30)), "shift+m": {"view": "month"},
                                    **each("Tab shift+Tab", {"side": True})}),
    "sidebar": ({"pane": "sidebar"}, {**BOTH, **MONTHS, "t": {**on(-1), **OUT}, **each("k Up shift+Up Home gg", {"source": 0}),
                                      **each("j Down shift+Down End G", {"source": 2}), **each("h l o Left Right Return Escape Tab shift+Tab", OUT),
                                      **each("ctrl+f /", {**CMD["ctrl+f"], **OUT}), "ctrl+b": {"sidebar": False, **OUT}}),
    "results": ({"search": "list"}, {**CMD, **ROWS, **each("/ ctrl+f", {"field": True}), "Prior": {"at": 0}, "Next": {"at": "last"},
                                     **each("ctrl+Up meta+Up", {"at": 0}), **each("ctrl+Down meta+Down", {"at": 2}), "Escape": {"searching": False}, "?": {"sheet": True}}),
}


def fill(home, env):
    appkeys_test.Calendar.fill(home, env)
    for i in range(5, 12):          # enough in one calendar for a row that is neither first nor last
        day = TODAY + datetime.timedelta(days=i)
        (home / ".local/share/calendar/one" / ("home" if i % 2 else "work") / ("made-up-%d.ics" % i)).write_text(
            appkeys_test.EVENT % (i, day.strftime("%Y%m%d"), i), newline="")


class Window:
    """Calendar's window, put in a place before each key."""

    def __init__(self, place={}):
        text = (HERE / SHELL).read_text()
        probe = PROBE.replace("PANE", "panes" if "Panes {" in text else "win")
        mark = '        AppTestKeys {}'
        assert mark in text
        # A toast is read by a program of its own, on a busy machine after its 4 s: here it stays until put
        toast = "AppToast { id: toast;"
        assert toast in text
        text = text.replace(toast, toast + " duration: 3600000; dangerDuration: duration; actionDuration: duration;", 1)
        self.app = appkeys.App("plugins/calendar/app", fill, stubs=appkeys_test.Calendar.STUBS, root=HERE,
                               stand_ins={SHELL: text.replace(mark, probe + mark, 1)})
        self.app.until(lambda s: len(s["nav"]) == 3)
        self.go(place)

    def go(self, place):
        self.place = {"day": DAY.isoformat(), **place}
        self.put()
        self.app.state(400)

    def state(self):
        return json.loads(self.app.inside("probe", "state"))

    def put(self, **more):
        self.app.inside("probe", "put", json.dumps({**self.place, **more}))
        self.app.state(20)
        self.app.inside("probe", "pick", 1)

    def did(self, *keys, **more):
        """What the keys changed."""
        self.put(**more)
        was = self.state()
        self.app.press(*keys)
        now = self.state()
        out = {k: v for k, v in now.items() if v != was[k] and k != "count"}
        if out.get("at") == now["count"] - 1 > 2:
            out["at"] = "last"
        # Which row a list is at says nothing once its days or what shows has changed
        if set(out) & {"day", "view", "searching", "source"}:
            out.pop("at", None)
        return out


def tables(names):
    """What each key changed in each of these places, and the log, in one window."""
    w, out = Window(), []
    try:
        for name in names:
            w.go(WANT[name][0])
            got = {k: w.did(k) for k in KEYS}
            got["gg"] = w.did("g", "g")
            out.append(({k: v for k, v in got.items() if v}, w.app.output()))
        return out
    finally:
        w.app.close()


@unittest.skipUnless(appkeys.available() and shutil.which("khal"), "needs Quickshell (qs) and khal")
class OwnKeys(unittest.TestCase):
    maxDiff = None

    def test_places(self):
        for name, (got, log) in zip(WANT, appkeys.lanes([*WANT], tables)):
            want = dict(WANT[name][1])
            if name == "results" and HERE != ROOT:
                want.pop("?")               # AppKeys' sheet, new there
            with self.subTest(place=name):
                self.assertEqual(got, want)
                self.assertNotIn("AppKeys: ", log)

    def test_elsewhere(self):
        w = Window({})
        self.addCleanup(w.app.close)
        # In the search's words, once its results are read
        w.put(search="field")
        w.app.state(500)
        for keys, want in (("ctrl+Down", {}), ("ctrl+Up", {}), ("Up", {}), ("Tab", {}), ("Next", {}), ("Down", {"field": False}),
                           ("Escape", {"searching": False, "field": False}), ("j", {"words": "Eventj"})):       # j last: it searches anew
            with self.subTest(field=keys):
                self.assertEqual(w.did(keys, search="field"), want)
        # Over a panel: Settings goes, a sync runs, the rest is the panel's
        for keys, want in (("ctrl+,", {}), ("ctrl+r", {"settings": True, "toast": True}), ("ctrl+n", {"settings": True}), ("ctrl+j", {"settings": True}),
                           ("ctrl+f", {"settings": True}), ("ctrl+b", {"settings": True, "sidebar": False})):
            with self.subTest(panel=keys):
                self.assertEqual(w.did("ctrl+,", keys), want)
        # The sheet closes with a key that does its own thing too
        self.assertEqual(w.did("l", sheet=True), {"sheet": False, **on(1)})
        self.assertEqual(w.did("Escape", sheet=True), {"sheet": False})
        # Never over the question a delete asks
        for keys in ("d", "ctrl+BackSpace", "meta+BackSpace"):
            with self.subTest(sheet=keys):
                self.assertEqual(w.did(keys, sheet=True, view="agenda"), {"sheet": False, "asks": True})
        # The toast's Undo, from the search's field too
        for more in ({}, {"search": "list"}):
            w.put(**more)
            w.app.call("probe", "offer")
            w.app.press("ctrl+z")
            self.assertEqual(w.state()["title"], "undone")
            w.app.call("probe", "put", json.dumps(w.place))
        # Claude over the whole window: nothing of the calendar's behind it, and ⌘J goes back
        w.put(view="agenda")
        w.app.resize(560)
        w.app.press("ctrl+j")
        was = w.state()
        self.assertTrue(was["claude"])
        w.app.press("ctrl+n", "ctrl+f", "ctrl+Down", "ctrl+BackSpace")
        self.assertEqual(w.state(), was)


if __name__ == "__main__":
    if "--table" in sys.argv:
        for place in WANT:
            print(place, json.dumps(tables([place])[0][0], indent=1, ensure_ascii=False))
    else:
        unittest.main()
