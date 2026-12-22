#!/usr/bin/env python3
"""What each of Contacts' keys does (#5695), beside appkeys_test.py, which holds the shared ones to their meaning: in the list,
the sidebar and the card, wide and narrow, on a line of the card and off it, in the search's field, the editor and over a panel.
Each key is pressed from the same state, on made-up people. APPKEYS_ROOT: another checkout's app, `--table`: what they did."""
import json
import os
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
sys.path.insert(0, str(ROOT / "plugins/contacts/app"))
import appkeys  # noqa: E402
import appkeys_test  # noqa: E402

HERE = Path(os.environ.get("APPKEYS_ROOT") or ROOT)
SHELL = "plugins/contacts/app/shell.qml"
PROBE = r"""
        QtObject {
            id: probe
            function menu(): var { return [...card.contentItem.children, ...card.children].find(x => x.keyFilter !== undefined && x.shown !== undefined) }
        }
        IpcHandler {
            target: "probe"
            function put(text: string): void {
                const s = JSON.parse(text)
                if (probe.menu().shown) probe.menu().close()
                confirm.visible = false; win.showSettings = false; toast.hide()
                win.editing = false; win.cardOpen = false; win.sidebarChoice = s.sidebar === undefined ? null : s.sidebar
                win.source = 1; searchField.text = s.words || ""; win.filter(""); win.current = 3
                PANE.pane = "list"; list.forceActiveFocus()
                if (s.pane === "sources") PANE.pane = "sources"
                if (s.card) { PANE.toCard(); card.line = s.line }
                if (s.field) searchField.forceActiveFocus()
                if (s.edit) win.edit()
                if (s.ask) win.askDelete()
                if (s.settings) win.showSettings = true
                card.contentY = s.card && s.line < 0 ? 40 : 0
                sheet.shown = !!s.sheet
            }
            function state(): string {
                const on = card.activeFocus ? "card" : searchField.activeFocus ? "field" : list.activeFocus ? "list" : editor.activeFocus ? "editor" : ""
                return JSON.stringify({ source: win.source, at: win.current, side: PANE.at === "sources" && on === "list", on: on, line: card.line,
                    scroll: Math.round(card.contentY), words: searchField.text, open: win.cardOpen, edit: win.editing ? (editor.isNew ? "new" : "old") : "",
                    asks: confirm.visible, settings: win.showSettings, sheet: sheet.shown, sidebar: win.sidebarShown, toast: toast.shown, menu: probe.menu().shown })
            }
        }
"""
CARD = ("BEGIN:VCARD\r\nVERSION:3.0\r\nUID:%s\r\nFN:%s\r\nN:Example;%s;;;\r\n" + "".join("TEL;TYPE=CELL:+155501%02d\r\n" % i for i in range(30))
        + "EMAIL;TYPE=HOME:one@example.com\r\nEMAIL;TYPE=WORK:two@example.com\r\nEND:VCARD\r\n")


def fill(home, env):
    appkeys_test.Contacts.fill(home, env)
    for old in (home / ".local/share/contacts").glob("*/card/*.vcf"):
        old.unlink()
    for i in range(30):         # fifteen in each account: PgDn's ten is neither the next nor the last
        name = "P%02d" % i
        (home / ".local/share/contacts" / ("one" if i % 2 else "two") / "card" / (name + ".vcf")).write_text(CARD % (name, name + " Example", name), newline="")


KEYS = ("j k h l o g G t n r d s x c v p e w a 1 2 3 9 / ? Up Down Left Right Return Escape Tab Home End Delete BackSpace F2 Space shift+Space "
        "Prior Next shift+Up shift+Down shift+Tab ctrl+Up ctrl+Down meta+Up meta+Down ctrl+BackSpace meta+BackSpace ctrl+n ctrl+e ctrl+f "
        "ctrl+b ctrl+j ctrl+z ctrl+a ctrl+c ctrl+Insert ctrl+,").split()


def each(keys, does):
    return dict.fromkeys(keys.split(), does)


ASKS = {"on": "", "asks": True}
NEW, OLD = {"on": "editor", "edit": "new"}, {"on": "editor", "edit": "old"}
FIELD, SETTINGS, MENU = {"on": "field"}, {"on": "", "settings": True}, {"on": "", "menu": True}
FIRST, LAST = {"source": 0}, {"source": 2}
CMD = {"ctrl+n": NEW, "ctrl+e": OLD, "ctrl+f": FIELD, "ctrl+b": {"sidebar": False}, "ctrl+,": SETTINGS}
STEPS = {**each("ctrl+Up meta+Up", FIRST), **each("ctrl+Down meta+Down", LAST)}
CONTACT = {"e": OLD, "w": MENU, **each("d Delete ctrl+BackSpace meta+BackSpace", ASKS)}
ANY = {**CMD, "n": NEW, "/": FIELD, "?": {"sheet": True}}
MOVES = {**each("k Up shift+Up", {"at": 2}), **each("j Down shift+Down", {"at": 4}), **each("gg Home", {"at": 0}), **each("G End", {"at": 14})}
PAGES = {"Prior": {"at": 0}, "Next": {"at": 13}, "Space": {"scroll": 740}}
LIST = {**ANY, **CONTACT, **STEPS, **MOVES, **PAGES, "BackSpace": ASKS, "1": FIRST, "2": {"at": 0}, "3": LAST}
SIDE = {"side": True}


def also(does, more):
    """does, each key with more."""
    return {k: {**v, **more} for k, v in does.items()}


def card(back, tab, narrow=False):
    """The card's keys off its lines and on one: a key that takes the focus lets the line go."""
    leave = {**ANY, **CONTACT, **also(STEPS, back), **each("h Left BackSpace Escape", back), **tab}
    if narrow:
        leave["ctrl+b"] = {"sidebar": True}
    off = {**leave, **each("k", {"at": 2, "scroll": 0}), **each("j", {"at": 4, "scroll": 0}), **each("Up shift+Up Prior shift+Space", {"scroll": 0}),
           **each("Down shift+Down", {"scroll": 120}), **each("Next Space", {"scroll": 780})}
    line = {**{k: {**v, "line": -1} if "on" in v else v for k, v in leave.items()}, **each("k Up shift+Up", {"line": 2}),
            **each("j Down shift+Down", {"line": 4}), **each("Next Space", {"scroll": 740}), **each("l o Return c ctrl+c ctrl+Insert", {"toast": True})}
    return off, line


WIDE, WIDE_LINE = card({"on": "list"}, each("Tab shift+Tab", {**SIDE, "on": "list"}))
NARROW, NARROW_LINE = card({"on": "list", "open": False}, {"Tab": {"line": 0}}, narrow=True)
NARROW_LINE.update(each("Tab shift+Tab Escape", {"line": -1}))
OUT = {"side": False}
OPENS = each("l o Right Return", {"on": "card", "line": 0})
TYPED = each("j k h l o g G t n r d s x c v p e w a 1 2 3 9 / ? Space shift+Space gg", None)
# A window's width, a place, and what each key changes there: a key not named does nothing
PLACES = {
    "list": (1200, {}, {**LIST, **OPENS, **each("h Left Tab shift+Tab", SIDE)}),
    "searched": (1200, {"words": "P"}, {**LIST, **OPENS, **each("h Left Tab shift+Tab", SIDE), "Escape": {"words": ""},
                                        **also({**STEPS, "1": FIRST, "2": {"at": 0}, "3": LAST}, {"words": ""})}),
    "sidebar": (1200, {"pane": "sources"}, {
        **{k: {**v, **OUT} if "on" in v or k == "ctrl+b" else v for k, v in ANY.items()}, **STEPS, **PAGES, "1": FIRST, "3": LAST,
        **each("k Up shift+Up gg Home", FIRST), **each("j Down shift+Down G End", LAST), **each("h l o Left Right Return Escape Tab shift+Tab", OUT)}),
    "card's line": (1200, {"card": True, "line": 3}, WIDE_LINE),
    "card": (1200, {"card": True, "line": -1}, WIDE),
    "narrow list": (600, {}, {**LIST, **each("l o Right Return", {"on": "card", "open": True}), "w": {**MENU, "open": True}, "ctrl+b": {"sidebar": True}}),
    "narrow card's line": (600, {"card": True, "line": 3}, NARROW_LINE),
    "narrow card": (600, {"card": True, "line": -1}, NARROW),
    "field": (1200, {"field": True}, {**TYPED, **each("Down Return Escape shift+Down", {"on": "list"}), **{k: v for k, v in CMD.items() if k != "ctrl+f"}}),
    "editor": (1200, {"edit": True}, {"Escape": {"on": "list", "edit": ""}, **{k: CMD[k] for k in ("ctrl+f", "ctrl+b", "ctrl+,")}}),
    "question": (1200, {"ask": True}, {"Return": {"on": "list", "asks": False, "toast": True}, "Escape": {"on": "list", "asks": False},
                                       "ctrl+n": {"edit": "new"}, "ctrl+e": {"edit": "old"}, "ctrl+b": {"sidebar": False}, "ctrl+,": {"settings": True}}),
    "settings": (1200, {"settings": True}, {"s": {"toast": True}, **each("a ctrl+a Escape ctrl+,", {"on": "list", "settings": False}),
                                            "ctrl+n": {**NEW, "settings": False}, "ctrl+e": {"edit": "old"}, "ctrl+b": {"sidebar": False}}),
}


class Window:
    """Contacts' window, put in a place before each key."""

    def __init__(self, width, place):
        text = (HERE / SHELL).read_text()
        probe = PROBE.replace("PANE", "win.panes" if "Panes {" in text else "keys")
        mark = '        AppTestKeys {}'
        assert mark in text
        self.app = appkeys.App("plugins/contacts/app", fill, stubs=appkeys_test.Contacts.STUBS, root=HERE,
                               stand_ins={SHELL: text.replace(mark, probe + mark, 1)})
        self.place, self.was = place, None
        self.app.until(lambda s: len(s["nav"]) == 3)
        self.app.resize(width)

    def state(self):
        out = self.app.call("probe", "state")
        assert out.startswith("{"), out + self.app.output()
        return json.loads(out)

    def did(self, *keys):
        """What the keys changed."""
        self.app.call("probe", "put", json.dumps(self.place))
        self.app.state(20)
        # The place is the same before each key: read once, as each reading starts a program
        self.was = was = self.was or self.state()
        self.app.press(*keys)
        now = self.state()
        out = {k: v for k, v in now.items() if v != was[k]}
        # Another source's list starts from its first
        if "source" in out:
            out.pop("at", None)
        return out


def table(name):
    w = Window(*PLACES[name][:2])
    try:
        got = {k: w.did(k) for k in KEYS}
        got["gg"] = w.did("g", "g")
        return {k: v for k, v in got.items() if v}, w.app.output()
    finally:
        w.app.close()


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class OwnKeys(unittest.TestCase):
    maxDiff = None

    def test_places(self):
        with ThreadPoolExecutor(6) as pool:
            for name, (got, log) in zip(PLACES, pool.map(table, PLACES)):
                want = PLACES[name][2]
                if name == "field":         # a letter is written: which contacts it finds is the search's
                    for k in TYPED:
                        self.assertIn("words", got.pop(k), k)
                    want = {k: v for k, v in want.items() if v}
                with self.subTest(place=name):
                    self.assertEqual(got, want)
                    self.assertNotIn("AppKeys: ", log)

    def test_sheet(self):
        """With the sheet up a key closes it and does its own thing; never is it over the question a delete asks."""
        places = (({}, {"j": {"at": 4}, "Escape": {}, "?": {}, "r": {}, "ctrl+j": {}, "ctrl+BackSpace": ASKS, "d": ASKS}),
                  ({"card": True, "line": 3}, {"j": {"line": 4}, "1": {}, **each("ctrl+c ctrl+Insert", {"toast": True}), "meta+BackSpace": {**ASKS, "line": -1}}),
                  # Over a text, what it leaves alone
                  ({"field": True}, {"Up": {}, "Next": {}, "ctrl+Up": {}}))

        def did(case):
            w = Window(1200, {**case[0], "sheet": True})
            try:
                return {key: w.did(key) for key in case[1]}
            finally:
                w.app.close()
        with ThreadPoolExecutor(len(places)) as pool:
            for (place, keys), got in zip(places, pool.map(did, places)):
                with self.subTest(place=place):
                    self.assertEqual(got, {key: {**want, "sheet": False} for key, want in keys.items()})


if __name__ == "__main__":
    if "--table" in sys.argv:
        for name in PLACES:
            print(name, json.dumps(table(name)[0], indent=1, ensure_ascii=False))
    else:
        unittest.main()
