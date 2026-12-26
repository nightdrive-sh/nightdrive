#!/usr/bin/env python3
"""The mouse's back and forward buttons in Reader (#5461, MouseNav.qml): back does what Esc does where the window is
(an article back to its front page, a feed opened from the Feeds page back to that page, the page back to the source
under it, a book back to the shelf), forward goes again to where back came from, but not once something else was
opened meanwhile, and both are off while a panel is open over the window. Each press is a real one (QtTest's mouse)
on the window, run in Quickshell offscreen: a copy of Reader with a case's steps put in, on a throwaway home with
made-up feeds and a book. Reader's fetch does nothing here: python3 is a stub that skips `reader.py fetch`."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB = HERE.parent / "lib"
END = "        IpcHandler {\n"

# Three feeds of two stories each, none read
MAKE = r"""
import sys, time
sys.path.insert(0, sys.argv[1])
import store
store.save_feeds([{"url": "https://feed%d.example/rss" % i, "title": "Feed %d" % i} for i in range(3)])
now = int(time.time())
items = {}
for i, f in enumerate(store.feeds()):
    for n in range(2):
        iid = store.item_id(f["id"], "story%d" % n)
        pub = now - 3600 * (i + n + 1)
        items[iid] = {"id": iid, "feed": f["id"], "title": "Story %d.%d" % (i, n), "link": "https://feed%d.example/%d" % (i, n),
                      "author": "", "published": pub, "added": pub, "summary": "Words.", "image": None, "words": 100,
                      "partial": True}
store.save(store.ITEMS, items)
store.save(store.STATE, {"read": {}})
"""

STUB = """#!/bin/sh
for a in "$@"; do [ "$a" = fetch ] && exit 0; done
exec %s "$@"
"""

# In the window: each step waits for its condition (polled), then acts
STEPS = r'''
        Item {
            id: t
            property var out: ({})
            property var steps: []
            property double since: 0
            function then(cond, act) { steps.push([cond, act]) }
            function wait(ms) { then(() => true, () => { since = Date.now() }); then(() => Date.now() - since > ms, () => {}) }
            function press(b) { tc.mouseClick(content, content.width / 2, content.height / 2, b) }
            // Where the window is: the Feeds page, a story's title, a book's, or the source's name
            function at() {
                return win.feedsPage ? "feeds" : win.reading ? win.reading.title : win.book ? win.book.title
                     : win.sourceName + (win.fromFeeds ? " from feeds" : "")
            }
            function end() { console.warn("RESULT " + JSON.stringify(out)); Qt.quit() }
            Timer {
                interval: 10; running: true; repeat: true
                // A button pressed by a step (QtTest's) lets the window's events run, this timer's too when it is late: the
                // next step, or the end, came in the middle of this one (#6068)
                property bool busy: false
                onTriggered: {
                    if (busy) return
                    if (!t.steps.length) return t.end()
                    busy = true
                    try { if (t.steps[0][0]()) t.steps.shift()[1]() } finally { busy = false }
                }
            }
            Timer { running: true; interval: 30000; onTriggered: { t.out.stuck = [t.steps.length, t.at()]; t.end() } }
            Component.onCompleted: { %s }
        }
        // QtTest's mouse, for a real button press on the window (its own runs: none, when: false)
        TestCase { id: tc; when: false; name: "window" }
'''

READY = "then(() => store.loaded && store.feeds.length === 3 && library.loaded && win.books.length === 1, () => {})"


def make_epub(path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                   '<rootfiles><rootfile full-path="book.opf"/></rootfiles></container>')
        z.writestr("c1.xhtml", "<html xmlns='http://www.w3.org/1999/xhtml'><body><h1>One</h1><p>Words.</p></body></html>")
        z.writestr("book.opf", '<package xmlns="http://www.idpf.org/2007/opf"><metadata '
                   'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Winter</dc:title></metadata><manifest>'
                   '<item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/></manifest>'
                   '<spine><itemref idref="c1"/></spine></package>')


def bare_env(home, run, stub):
    """Quickshell offscreen in a throwaway home: none of the desktop's display, bus or theme (feedspage_test.py's)"""
    env = {k: v for k, v in os.environ.items()
           if k not in ("WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "GTK_MODULES", "QT_QPA_PLATFORMTHEME")
           and not k.startswith(("XDG_", "CLAUDE", "HYPRLAND"))}
    env.update(HOME=str(home), XDG_RUNTIME_DIR=str(run), XDG_STATE_HOME=str(home / ".local/state"),
               XDG_CONFIG_HOME=str(home / ".config"), XDG_DATA_HOME=str(home / ".local/share"),
               XDG_CACHE_HOME=str(home / ".cache"), QT_QPA_PLATFORM="offscreen", QT_QPA_PLATFORMTHEME="generic",
               NO_COLOR="1", PATH=str(stub) + os.pathsep + os.environ.get("PATH", ""))
    return env


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class MouseNav(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        home = self.tmp / "home"
        (home / "Documents/Books").mkdir(parents=True)
        make_epub(home / "Documents/Books/winter.epub")
        (self.tmp / "run").mkdir(mode=0o700)
        (self.tmp / "stub").mkdir()
        stub = self.tmp / "stub/python3"
        stub.write_text(STUB % shutil.which("python3"))
        stub.chmod(0o755)
        self.env = bare_env(home, self.tmp / "run", self.tmp / "stub")
        subprocess.run(["python3", "-I", "-c", MAKE, str(LIB)], env=self.env, check=True, timeout=30)

    def play(self, steps):
        # The plugin's app and lib side by side, as shell.qml finds lib/reader.py; shell.qml with the steps put in
        app = self.tmp / "reader/app"
        shutil.copytree(HERE, app, ignore=shutil.ignore_patterns("*_test.py", "__pycache__", "*.md", "shell.qml"))
        shutil.copytree(LIB, self.tmp / "reader/lib", ignore=shutil.ignore_patterns("*_test.py", "__pycache__"))
        # AppReload watches the files for a change: none comes here
        head, rest = (HERE / "shell.qml").read_text().replace("    AppReload {}\n", "").split(END, 1)
        (app / "shell.qml").write_text("import QtTest\n" + head + STEPS % (READY + steps) + END + rest)
        run = subprocess.run(["qs", "-p", str(app)], env=self.env, capture_output=True, text=True, timeout=60,
                             cwd=str(self.tmp))
        found = re.search(r"RESULT (\{.*\})", run.stdout + run.stderr)
        self.assertTrue(found, run.stdout + run.stderr)
        out = json.loads(found.group(1))
        self.assertNotIn("stuck", out, run.stdout + run.stderr)
        return out

    def test_feeds_and_articles(self):
        """From the Feeds page to a feed to a story, back each step and forward again"""
        out = self.play('''
            then(() => true, () => {
                win.openFeeds(); win.openFeed(store.feeds[1].id); win.open(0); out.open = at()
                press(Qt.BackButton); out.back1 = at()
                press(Qt.BackButton); out.back2 = at()
                press(Qt.ForwardButton); out.fwd1 = at()
                press(Qt.ForwardButton); out.fwd2 = at()       // the step back to the page was the last: none left
                win.open(1); press(Qt.BackButton); press(Qt.ForwardButton); out.again = at()
                press(Qt.BackButton); press(Qt.BackButton); press(Qt.BackButton); out.left = at()
                press(Qt.ForwardButton); out.page = at()
                press(Qt.LeftButton); out.click = at() })''')
        self.assertEqual(out, {"open": "Story 1.0", "back1": "Feed 1 from feeds", "back2": "feeds",
                               "fwd1": "Feed 1 from feeds", "fwd2": "Feed 1 from feeds", "again": "Story 1.1",
                               "left": "Feed 1", "page": "feeds", "click": "feeds"})

    def test_forward_only_where_back_left(self):
        """Something else opened after a step back: forward does nothing; nor does back on a plain front page"""
        out = self.play('''
            then(() => true, () => {
                win.pickSource(win.sourceOf(store.feeds[0].id)); win.open(0); out.open = at()
                press(Qt.BackButton); out.back = at()
                win.pickSource(win.sourceOf(store.feeds[2].id))
                press(Qt.ForwardButton); out.fwd = at()
                press(Qt.BackButton); out.front = at() })''')
        self.assertEqual(out["back"], "Feed 0")
        self.assertEqual((out["fwd"], out["front"]), ("Feed 2", "Feed 2"))

    def test_off_under_a_panel(self):
        out = self.play('''
            then(() => true, () => {
                win.pickSource(win.sourceOf(store.feeds[0].id)); win.open(0)
                addPanel.open(false); press(Qt.BackButton); out.panel = at(); addPanel.close()
                press(Qt.BackButton); out.after = at() })''')
        self.assertEqual(out, {"panel": "Story 0.0", "after": "Feed 0"})

    def test_book_back_to_the_shelf_and_forward(self):
        out = self.play('''
            then(() => true, () => { win.pickSource(win.sourceOf("books")); win.openBook(win.shelf[0]) })
            wait(500)
            then(() => true, () => {
                out.open = at()
                press(Qt.BackButton); out.back = at()
                press(Qt.ForwardButton); out.fwd = at() })''')
        self.assertEqual(out, {"open": "Winter", "back": "Books", "fwd": "Winter"})


if __name__ == "__main__":
    unittest.main()
