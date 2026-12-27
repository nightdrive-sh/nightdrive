#!/usr/bin/env python3
"""What each of Reader's keys does (#5708), beside appkeys_test.py, which holds the shared ones to their meaning: on the
front page and in the list, in the story beside it, an article, a book, a magazine, the shelf, the Feeds page and the
sidebar, with the key sheet up and over a question. Each key is pressed from the same state, on made-up stories and books.
APPKEYS_ROOT: another checkout's app, `--table`: what they did."""
import json
import os
import shutil
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402

HERE = Path(os.environ.get("APPKEYS_ROOT") or ROOT)
SHELL = "plugins/reader/app/shell.qml"
PROBE = r"""
        QtObject {
            id: beside
            function find(o, name) {
                if (String(o).startsWith(name)) return o
                for (const k of o.children) { const f = find(k, name); if (f) return f }
                return null
            }
            function pdfY() { const l = find(pdfView, "QQuickListView"); return l && l.currentItem ? Math.round(l.currentItem.contentY) : 0 }
            function scroller() { return find(front.preview, "ArticleScroll") }
        }
        // The three steps of a place, each once the one before has been laid out: before the last its pages are there and as
        // they were a step ago (on a busy machine a page was turned before there was a second one, and the story beside the list scrolled
        // before it was read, which took it back to its top), and a text is at its first page, not where the last key left it
        Timer {
            id: steps
            property var place: ({})
            property int at: 0
            property string laid: ""
            readonly property var text: place.story !== undefined ? article : place.book && !pdfView.book.id ? bookView : null
            readonly property var pages: text ? text.pages : place.book ? pdfView.shown : [0]
            function read(p) {
                const l = beside.scroller()
                return !p.loading && p.story.id === front.stories[front.current].id && l.contentHeight > l.height + 300
            }
            interval: 100; repeat: true
            onTriggered: {
                if (at > 0 && (bookView.loading || article.loading)) { at = 1; return }
                const was = laid
                laid = [pages.length, front.pages.length, place.scrolled ? beside.scroller().contentHeight : 0].join()
                if (at === 3 && (laid !== was || !pages.length || place.scrolled && !read(front.preview) || text && (text.page !== 0 || place.turned && pages.length < 2))) return
                at++
                if (at === 1) probe.on(place)
                else if (at === 4) { probe.then(place); stop() }
            }
        }
        IpcHandler {
            id: probe
            target: "probe"
            function put(text: string): void {
                const s = JSON.parse(text)
                steps.stop(); steps.place = s; steps.at = 0;
                for (const p of [addPanel, toc]) if (p.visible) p.close()
                if (confirm.visible) confirm.answered(false)
                if (namePrompt.visible) namePrompt.answer(false)
                sheet.shown = false; win.backToSide = false
                win.sidebarChoice = true; type.scale = 1
                win.settings = { scale: 1, layout: s.list ? "list" : "front" }
                win.closeAll()
                bookView.book = {}; pdfView.book = {}       // its place would be kept a moment later, which puts it first on the shelf
                for (const x of store.items) if (x.saved || x.later) { win.setMark(x, "saved", false); win.setMark(x, "later", false) }
                win.savedCount = win.laterCount = 0; win.note = ""
                library.books = library.books.map(b => Object.assign({}, b, { pos: {}, progress: 0, opened: 0 }))    // none read: their order
                win.pickSource(win.sourceOf(s.source || "FEED"))
                if (s.feeds) { win.openFeeds(); feedsView.clearMarks(); feedsView.pick(1) }
                if (s.fromFeeds) win.fromFeeds = true
                steps.start()
            }
            function on(s) {
                front.current = s.at === undefined ? 1 : s.at
                shelfView.current = 1
                if (s.story !== undefined) { win.open(s.story); article.show(article.story) }
                if (s.book) win.openBook(Object.assign({}, library.book(s.book), { pos: s.pos || {} }))
                if (s.preview) front.enter()
            }
            function then(s) {
                if (s.turned) win.turn(s.turned)
                if (s.scrolled) beside.scroller().contentY = 300
                if (s.zoomed) pdfView.zoomed = true
                if (s.side) sidebar.forceActiveFocus()
                sheet.shown = !!s.sheet
            }
            function state(): string {
                const y = beside.scroller().contentY, most = beside.scroller().contentHeight - beside.scroller().height
                const pages = pdfView.shown
                return JSON.stringify({ putting: steps.running, source: win.sourceKey, side: win.sideKeyed, feeds: win.feedsPage, fromFeeds: win.fromFeeds,
                    list: front.listMode, at: win.shelving ? 0 : front.current, page: front.listMode ? 0 : front.page, pane: front.preview.focus,
                    y: y <= 0 ? "top" : y >= most - 1 ? "end" : Math.round(y),
                    story: win.reading ? win.readingIndex : null, turned: article.page === article.pages.length - 1 && article.page > 0 ? "last" : article.page,
                    book: win.book ? win.book.id : null, part: bookView.part.n, bookPage: bookView.page === bookView.pages.length - 1 && bookView.page > 0 ? "last" : bookView.page, pdf: pages.join("-"), zoomed: pdfView.zoomed, pdfY: beside.pdfY(),
                    shelf: shelfView.current, feed: feedsView.current, marks: feedsView.markedIds.length,
                    saved: win.savedCount, later: win.laterCount, note: win.note, adding: addPanel.visible, address: addPanel.visible ? beside.find(addPanel, "QQuickTextInput").text : "", toc: toc.visible,
                    asks: confirm.visible ? confirm.question : "", renames: namePrompt.visible, sheet: sheet.shown,
                    sidebar: win.sidebarShown, scale: Math.round(type.scale * 100) })
            }
        }
"""

# reader.py answers from here: nothing is fetched, read from a book or written
TEXT = "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt ut labore. " * 6
BLOCKS = [{"t": "p", "h": TEXT}] * 24


def feed(i):
    return {"id": "f%d" % i, "title": "Feed %d" % i, "url": "https://feed%d.example/rss" % i, "unread": 1, "error": ""}


def story(f, i):
    return {"id": "f%d-%d" % (f, i), "feed": "f%d" % f, "title": "Story %d" % i, "link": "https://feed%d.example/%d" % (f, i), "author": "",
            "published": 1700000000 - i * 60 - f, "added": 1700000000, "summary": "", "image": None, "words": 100, "read": False, "saved": False,
            "later": 0, "score": 1}


def book(i, kind):
    pdf = kind == "magazine"
    return {"id": "%s%d" % (kind, i), "kind": kind, "format": "pdf" if pdf else "epub", "title": "%s %d" % (kind, i), "author": "", "cover": "",
            "pages": 12 if pdf else 0, "pw": 600, "ph": 1400, "pos": {}, "progress": 0, "opened": 0, "added": 100 - i}


ANSWERS = {
    "view": {"offline": False, "feeds": [feed(i) for i in range(4)],
             "items": [story(1, i) for i in range(40)] + [story(f, i) for f in (0, 2, 3) for i in range(3)]},
    "library": {"dir": "/nowhere", "books": [book(i, k) for k in ("book", "magazine") for i in range(20)]},
    "article": {"blocks": BLOCKS},
    "pages": {"pages": {}, "error": ""},
}
PARTS = 4
STUB = """#!/bin/sh
shift
case "$1" in
view|library|article|pages) cat "$HOME/answers/$1";;
add) sleep 1;;
chapter) sed "s/BOOK/$2/;s/PART/$3/" "$HOME/answers/chapter";;
esac
"""


def fill(home, env):
    (home / "answers").mkdir()
    for name, said in ANSWERS.items():
        (home / "answers" / name).write_text(json.dumps(said))
    chapter = {"id": "BOOK", "count": PARTS, "titles": ["Part %d" % i for i in range(PARTS)], "opens": [True] * PARTS, "title": "Part", "blocks": BLOCKS}
    (home / "answers/chapter").write_text('{"n": PART, ' + json.dumps(chapter)[1:])


def each(keys, does):
    return dict.fromkeys(keys.split(), does)


KEYS = ("j k h l o d r s a t z x v 1 ? [ ] Up Down Left Right Return Escape Tab Home End BackSpace Prior Next Space shift+Space "
        "shift+Down shift+f shift+l ctrl+Up ctrl+Down ctrl+BackSpace ctrl+n ctrl+v shift+Insert ctrl+b ctrl+,").split()
ASKS, ADDS = {"asks": "Remove Feed 1?"}, {"adding": True}
MARKS = {"s": {"saved": 1, "note": "Saved"}, "a": {"later": 1, "note": "In Read later"}}
# The window's keys, the same from every page
BOTH = {"1": {"source": "new"}, "?": {"sheet": True}, "Tab": {"side": True}, **each("ctrl+n ctrl+v shift+Insert", ADDS), "ctrl+b": {"sidebar": False},
        "ctrl+,": {"feeds": True}}
FEED = {**BOTH, **MARKS, "ctrl+Up": {"source": "f0"}, "ctrl+Down": {"source": "f2"}, "o": {"browser": 1}}
BOOKS = {**BOTH, "ctrl+Up": {"feeds": True}, "ctrl+Down": {"source": "magazines"}}
MAGAZINES = {**BOTH, "ctrl+Up": {"source": "books"}}
REMOVES = {**each("d ctrl+BackSpace", ASKS), "r": {"renames": True}}
NEXT, BACK = "j Down shift+Down Right Next Space", "k Up Prior shift+Space"
SHUT, UNREAD = {"book": None}, {"story": None}
# A place, and what each key changes there: a key not named does nothing
WANT = {
    "front page": ({}, {
        **FEED, **REMOVES, **each("h Left Home gg", {"at": 0}), **each("l Right Next Space", {"at": 4, "page": 1}),
        **each("j Down shift+Down", {"at": 2}), **each("End G", {"at": 37, "page": 9}), "Return": {"story": 1}, "shift+l": {"list": True}}),
    "front page, its left edge": ({"at": 0, "fromFeeds": True}, {
        **FEED, **REMOVES, **each("h Left", {"side": True}), **each("l Right", {"at": 1}),
        **each("j Down shift+Down Next Space", {"at": 4, "page": 1}),      # the lead is as high as the page
        **each("End G", {"at": 37, "page": 9}), "Return": {"story": 0}, "Escape": {"feeds": True}, "shift+l": {"list": True}}),
    "list": ({"list": True}, {
        **FEED, **REMOVES, **each("h Left", {"side": True}), **each("l Right", {"pane": True}), **each("k Up Home gg", {"at": 0}),
        **each("j Down shift+Down", {"at": 2}), **each("End G", {"at": 39}), **each("Next Space", {"at": 10}),
        **each("Prior shift+Space", {"at": 0}), "Return": {"story": 1}, "shift+f": {"list": False}}),
    "beside the list": ({"list": True, "preview": True, "scrolled": True}, {
        **FEED, "ctrl+BackSpace": ASKS, **each("j Down shift+Down", {"y": "down"}), **each("k Up", {"y": "up"}),
        **each("Next Space", {"y": "screen down"}), **each("Home gg Prior shift+Space", {"y": "top"}), **each("End G", {"y": "end"}),
        **each("h Left Escape BackSpace", {"pane": False}), "Return": {"story": 1, "pane": False},
        "[": {"at": 0, "y": "top"}, "]": {"at": 2, "y": "top"}, "shift+f": {"list": False, "pane": False}}),
    "article": ({"story": 1}, {
        **FEED, **each(NEXT, {"turned": 1}), **each("h Left Escape BackSpace", UNREAD), **each("End G", {"turned": "last"}),
        "[": {"at": 0, "story": 0}, "]": {"at": 2, "story": 2}}),
    "article, turned": ({"story": 1, "turned": 1}, {
        **FEED, **each(NEXT, {"turned": 2}), **each(BACK + " Left Home gg", {"turned": 0}), **each("h Escape BackSpace", UNREAD),
        **each("End G", {"turned": "last"}), "[": {"at": 0, "story": 0, "turned": 0}, "]": {"at": 2, "story": 2, "turned": 0}}),
    "book": ({"source": "books", "book": "book2"}, {
        **BOOKS, **each(NEXT, {"bookPage": 1}), **each("h Left Escape BackSpace", SHUT), **each("End G", {"bookPage": "last"}),
        "]": {"part": 1}, "t": {"toc": True}}),
    "book, turned": ({"source": "books", "book": "book2", "pos": {"part": 1}, "turned": 1}, {
        **BOOKS, **each(NEXT, {"bookPage": 2}), **each(BACK + " Left Home gg", {"bookPage": 0}), **each("h Escape BackSpace", SHUT),
        **each("End G", {"bookPage": "last"}), "[": {"part": 0, "bookPage": 0}, "]": {"part": 2, "bookPage": 0}, "t": {"toc": True}}),
    "magazine": ({"source": "magazines", "book": "magazine2"}, {
        **MAGAZINES, **each(NEXT, {"pdf": "2-3"}), **each("h Left Escape BackSpace", SHUT), **each("End G", {"pdf": "12"}), "z": {"zoomed": True}}),
    "magazine, zoomed": ({"source": "magazines", "book": "magazine2", "turned": 1, "zoomed": True}, {
        **MAGAZINES, **each("Right Next", {"pdf": "4-5"}), **each("Left Prior Home gg", {"pdf": "1"}), **each("End G", {"pdf": "12"}),
        **each("j Down shift+Down", {"pdfY": "down"}), "Space": {"pdfY": "screen down"}, **each("h BackSpace", SHUT),
        **each("z Escape", {"zoomed": False})}),
    "shelf": ({"source": "books"}, {
        **BOOKS, **each("Right Space shift+Space", {"shelf": 2}), **each("Left k Up Home gg", {"shelf": 0}), **each("j Down shift+Down", {"shelf": 5}),
        **each("End G", {"shelf": 19}), "h": {"side": True}, **each("l o Return", {"book": "book1"})}),
}
# Before AppKeys only Home and End did in a text and on the shelf, and ⇧ with an arrow or a letter was at times something else
NEW_KEYS = {"gg", "G"}
ODD_KEYS = {"magazine, zoomed": "shift+Down", "shelf": "shift+l"}


class Window:
    """Reader's window, put in a place before each key."""

    def __init__(self, place):
        text = (HERE / SHELL).read_text()
        mark = "        AppTestKeys {}"
        note = "id: noteTimer; interval: 3500;"
        assert mark in text and note in text
        # The note is read by a program of its own, on a busy machine after its 3.5 s: here it stays until put
        text = text.replace(note, "id: noteTimer; interval: 3600000;")
        self.app = appkeys.App("plugins/reader/app", fill, stubs={"python3": STUB}, root=HERE,
                               stand_ins={SHELL: text.replace(mark, PROBE.replace("FEED", "f1") + mark, 1)})
        self.place, self.fresh = place, False
        self.app.until(lambda s: len(s["nav"]) > 8)
        self.put()
        self.app.state(500)

    def state(self):
        # Offscreen nothing opens a link: Qt's word of it is what tells
        log = Path(self.app.root, "log").read_text(errors="replace")
        return dict(json.loads(self.app.call("probe", "state")), browser=log.count("QPlatformServices::openUrl()"))

    def put(self, **more):
        """The window in the place, and what it says there."""
        self.app.call("probe", "put", json.dumps({**self.place, **more}))
        self.app.state(400)
        end = time.monotonic() + appkeys.DATA
        while (s := self.state())["putting"]:
            assert time.monotonic() < end, "%s never came: %s\n%s" % ({**self.place, **more}, s, self.app.output())
        self.app.state(60)
        return s

    def did(self, *keys, **more):
        """What the keys changed."""
        was = self.last if self.fresh and not more else self.put(**more)
        self.app.press(*keys, quiet=160)
        now = self.state()
        self.last, self.fresh = now, now == was and not more        # a key that did nothing leaves the window ready for the next
        out = {k: v for k, v in now.items() if v != was[k]}
        for k in ("y", "pdfY"):         # how far depends on the font
            if k in out and k in now and not isinstance(now[k], str):
                way = now[k] - (0 if was[k] == "top" else was[k])
                out[k] = ("screen " if abs(way) > 150 else "") + ("down" if way > 0 else "up")
        # Another page, or the text laid out anew in another width: what else changed says nothing
        return next(({k: out[k]} for k in ("source", "feeds", "sidebar") if k in out), out)


def table(name):
    w = Window(WANT[name][0])
    try:
        got = {k: w.did(k) for k in KEYS}
        got.update(gg=w.did("g", "g"), G=w.did("G"))
        return {k: v for k, v in got.items() if v}, w.app.output()
    finally:
        w.app.close()


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class OwnKeys(unittest.TestCase):
    maxDiff = None

    def test_places(self):
        with ThreadPoolExecutor(len(WANT)) as pool:
            for name, (got, log) in zip(WANT, pool.map(table, WANT)):
                want = dict(WANT[name][1])
                if HERE != ROOT and not {"front page", "list"} & set(name.split(",")):
                    want = {k: v for k, v in want.items() if k not in NEW_KEYS}
                if HERE != ROOT:
                    for d in (got, want):
                        d.pop(ODD_KEYS.get(name), None)
                with self.subTest(place=name):
                    self.assertEqual(got, want)
                    self.assertNotIn("AppKeys: ", log)

    def test_elsewhere(self):
        """(where, the keys pressed there one after another, what they changed)"""
        feeds, more = {"feeds": True}, {"feeds": True, "side": True}
        want = [
            # The Feeds page's own, and ⇧J ⇧K mark as ⇧↓ ⇧↑ do; with feeds marked Esc lets them go first, then leaves the page
            (feeds, "+", ADDS), (feeds, "shift+j", {"feed": 2, "marks": 2}), (feeds, "shift+k", {"feed": 0, "marks": 2}),
            (feeds, "s Escape", {"feed": 2}), (feeds, "s Escape Escape", {"feeds": False}),
            # Nothing at the sidebar's left, and a feed's keys do nothing on More
            *(({"side": True}, k, {}) for k in ("h", "Left", "s", "Space")),
            *((more, k, {}) for k in ("d", "r", "ctrl+BackSpace")),
            # Over a question: the window's ⌘ keys, not a row's
            *(({}, "d " + k, {**ASKS, **ADDS}) for k in ("ctrl+n", "ctrl+v", "shift+Insert")), ({}, "d ctrl+b", {"sidebar": False}), ({}, "d ctrl+,", {"feeds": True}),
            *(({}, "d " + k, ASKS) for k in ("j", "ctrl+BackSpace", "ctrl+Down")),
            # While the feed is looked for its field is read only, and ⌘V would open the panel anew, the address gone
            ({}, "ctrl+n x Return ctrl+v", {**ADDS, "address": "x"}),
        ]
        if HERE == ROOT:                # the old handlers left the sheet up over what the key did
            # The sheet closes with a key that does its own thing too; Esc only closes it
            want += [({"sheet": True, **at}, "Escape", {"sheet": False}) for at in ({}, {"side": True}, {"story": 1}, {"fromFeeds": True})]
            want += [({"sheet": True}, "j", {"sheet": False, "at": 2}), ({"sheet": True}, "ctrl+BackSpace", {"sheet": False, **ASKS})]

        def part(cases):
            w = Window({})
            try:
                return [w.did(*keys.split(), **at) for at, keys, _ in cases]
            finally:
                w.app.close()
        parts = [want[n::3] for n in range(3)]
        with ThreadPoolExecutor(3) as pool:
            for cases, got in zip(parts, pool.map(part, parts)):
                for (at, keys, does), did in zip(cases, got):
                    with self.subTest(at=at, keys=keys):
                        self.assertEqual(did, does)


if __name__ == "__main__":
    if "--table" in sys.argv:
        for name in WANT:
            print("##", name, *("%-16s %s" % x for x in table(name)[0].items()), sep="\n")
    else:
        unittest.main()
