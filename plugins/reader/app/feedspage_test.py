#!/usr/bin/env python3
"""The Feeds page (#5457), the window itself: a copy of Reader offscreen in a throwaway home with made-up feeds, driven
over its IPC (feedsKey hands the page's own key handler a key). The sidebar shows eight feeds and More counts the rest;
the page lists them all; l opens a feed and Esc comes back, h goes back; the pick stays on its feed when a reload
reorders the list (it was a row number, and Enter opened another feed); the page opened afresh has no marks left from
before (d took them); d asks about the marked feeds by name and they leave the page at once.

Reader's fetch does nothing here: python3 is a stub that skips `reader.py fetch`, as the feeds are made up."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB = HERE.parent / "lib"
FEEDS = 20

# The data: FEEDS feeds, feed i's newest story i hours old; the even ones have one unread. A second call gives the last
# feed a story unread and newer than any, so the next view puts it first
MAKE = r"""
import sys, time
sys.path.insert(0, sys.argv[1])
import store
n, bump = int(sys.argv[2]), sys.argv[3] == "bump"
store.save_feeds([{"url": "https://feed%02d.example/rss" % i, "title": "Feed %02d" % i} for i in range(n)])
now = int(time.time())
items, read = {}, {}
for i, f in enumerate(store.feeds()):
    iid = store.item_id(f["id"], "story")
    pub = now - 3600 * (i + 1)
    items[iid] = {"id": iid, "feed": f["id"], "title": "Story", "link": "https://feed%02d.example/1" % i, "author": "",
                  "published": pub, "added": pub, "summary": "", "image": None, "words": 100, "partial": True}
    if i % 2 or (bump and i == n - 1):
        read[iid] = pub
    if bump and i == n - 1:
        nid = store.item_id(f["id"], "newer")
        items[nid] = dict(items[iid], id=nid, published=now, added=now)
store.save(store.ITEMS, items)
store.save(store.STATE, {"read": read})
"""

STUB = """#!/bin/sh
for a in "$@"; do [ "$a" = fetch ] && exit 0; done
exec %s "$@"
"""


def bare_env(home, run, stub):
    """Quickshell offscreen in a throwaway home: none of the desktop's display, bus or theme (viewer_test.py's)"""
    env = {k: v for k, v in os.environ.items()
           if k not in ("WAYLAND_DISPLAY", "DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "GTK_MODULES", "QT_QPA_PLATFORMTHEME")}
    env.update(HOME=str(home), XDG_RUNTIME_DIR=str(run), XDG_STATE_HOME=str(home / ".local/state"),
               XDG_CONFIG_HOME=str(home / ".config"), XDG_DATA_HOME=str(home / ".local/share"),
               XDG_CACHE_HOME=str(home / ".cache"), QT_QPA_PLATFORM="offscreen", QT_QPA_PLATFORMTHEME="generic",
               NO_COLOR="1", PATH=str(stub) + os.pathsep + os.environ.get("PATH", ""))
    return env


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class FeedsPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = cls.dir = Path(cls.tmp.name)
        (tmp / "home").mkdir()
        (tmp / "run").mkdir(mode=0o700)
        (tmp / "stub").mkdir()
        stub = tmp / "stub" / "python3"
        stub.write_text(STUB % shutil.which("python3"))
        stub.chmod(0o755)
        # The plugin's app and lib side by side, as shell.qml finds lib/reader.py
        cls.app = tmp / "reader" / "app"
        shutil.copytree(HERE, cls.app, ignore=shutil.ignore_patterns("*_test.py", "__pycache__", "*.md"))
        shutil.copytree(LIB, tmp / "reader" / "lib", ignore=shutil.ignore_patterns("*_test.py", "__pycache__"))
        cls.env = bare_env(tmp / "home", tmp / "run", tmp / "stub")
        cls.make(False)
        cls.log = open(tmp / "log", "w")
        cls.proc = subprocess.Popen(["qs", "-p", str(cls.app)], env=cls.env, stdout=cls.log, stderr=subprocess.STDOUT,
                                    cwd=str(tmp))
        end = time.time() + 20
        while time.time() < end:
            try:
                if len(json.loads(cls.call(cls, "feeds") or "{}").get("all", [])) == FEEDS:
                    break
            except ValueError:
                pass
            time.sleep(0.2)
        else:
            cls.tearDownClass()
            raise AssertionError("Reader didn't start:\n" + (tmp / "log").read_text())

    @classmethod
    def make(cls, bump):
        subprocess.run(["python3", "-I", "-c", MAKE, str(LIB), str(FEEDS), "bump" if bump else ""], env=cls.env,
                       check=True, timeout=30)

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        try:
            cls.proc.wait(10)
        except subprocess.TimeoutExpired:
            cls.proc.kill()
        cls.log.close()
        cls.tmp.cleanup()

    def call(self, *args):
        return subprocess.run(["qs", "ipc", "-p", str(self.app), "call", "reader", *map(str, args)], env=self.env,
                              capture_output=True, text=True, cwd=str(self.dir), timeout=10).stdout.strip()

    def state(self):
        return json.loads(self.call("feeds"))

    def until(self, test, seconds=5):
        end = time.time() + seconds
        while True:
            s = self.state()
            if test(s) or time.time() > end:
                return s
            time.sleep(0.05)

    def keys(self, *names):
        for n in names:
            self.call("feedsKey", n)

    def test_1_sidebar_and_page(self):
        s = self.state()
        # New stories first, the newest first: the even feeds, then the odd ones
        self.assertEqual(s["sidebar"], ["Feed %02d" % i for i in (0, 2, 4, 6, 8, 10, 12, 14)])
        self.assertEqual(s["more"], FEEDS - 8)
        self.call("openSettings")
        s = self.until(lambda s: s["page"])
        self.assertTrue(s["page"])
        self.assertEqual(len(s["all"]), FEEDS)

    def test_2_open_and_back(self):
        self.call("openSettings")
        self.keys("j", "j", "l")
        s = self.until(lambda s: not s["page"])
        self.assertEqual(s["source"], "Feed 04")
        self.assertTrue(s["fromFeeds"])
        self.call("back")
        # ⌘, from the feed the page opened (Esc there does the same: FrontKeys.qml)
        self.call("openSettings")
        s = self.until(lambda s: s["page"])
        self.assertEqual(s["picked"], "Feed 04", "back from the feed it opened, the page is on it")
        self.keys("h")
        s = self.until(lambda s: not s["page"])
        self.assertEqual(s["source"], "Feed 04")

    def test_3_pick_follows_reorder(self):
        self.call("openSettings")
        self.keys("Escape")      # no marks: leaves the page; open afresh
        self.call("openSettings")
        self.keys("j", "j", "j")
        s = self.until(lambda s: s["page"])
        self.assertEqual(s["picked"], "Feed 06")
        self.assertEqual(s["current"], 3)
        self.make(True)          # the last feed gets the newest story: first in the list now
        self.call("reload")
        s = self.until(lambda s: s["all"][0] == "Feed %02d" % (FEEDS - 1))
        self.assertEqual(s["all"][0], "Feed %02d" % (FEEDS - 1))
        self.assertEqual(s["picked"], "Feed 06", "the pick stays on its feed")
        self.assertEqual(s["current"], 4)
        self.make(False)
        self.call("reload")
        self.until(lambda s: s["all"][0] == "Feed 00")

    def test_4_marks_and_remove(self):
        self.call("openSettings")
        self.keys("s", "s")
        s = self.until(lambda s: len(s["marked"]) == 2)
        self.assertEqual(len(s["marked"]), 2)
        marked = s["marked"]
        # Out and in again afresh: the marks are gone, so d asks about the picked feed only
        self.keys("h")
        self.call("openSettings")
        s = self.until(lambda s: s["page"])
        self.assertEqual(s["marked"], [])
        self.call("answer", "false")
        # Marked again, d asks about them by name, and once answered they leave the page at once
        self.keys("s", "s", "d")
        s = self.until(lambda s: s["asking"] != "")
        for name in marked:
            self.assertIn(name, s["asking"])
        self.call("answer", "true")
        s = self.until(lambda s: len(s["all"]) == FEEDS - 2, seconds=1)
        self.assertEqual(len(s["all"]), FEEDS - 2)
        self.assertEqual(s["marked"], [])
        for name in marked:
            self.assertNotIn(name, s["all"])
        # And for good: the view read again, once reader.py has removed them
        s = self.until(lambda s: False, seconds=2.5)
        self.assertEqual(len(s["all"]), FEEDS - 2)


if __name__ == "__main__":
    unittest.main()
