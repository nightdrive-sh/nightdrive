#!/usr/bin/env python3
"""A story read elsewhere while one is open in the window (Companion's Reader view, #5420): `reader opened` reloads the
window, and the story read there leaves New's list, so the stories after it move up one. ] then opens the story after
the one open, not the one after that: the window keeps the open story's place in the list by its id (shell.qml
filter()). Run as mousenav_test.py runs Reader: a copy in Quickshell offscreen on a throwaway home, steps put in."""

import os
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mousenav_test  # noqa: E402  (its window, home and steps)


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class ReadElsewhere(unittest.TestCase):
    # mousenav_test's throwaway home and window, without its own cases
    setUp = mousenav_test.MouseNav.setUp
    play = mousenav_test.MouseNav.play

    def test_next_after_a_read_elsewhere(self):
        out = self.play('''
            then(() => true, () => {
                win.pickSource(0)                       // New: the six stories, the most important first
                const ids = win.stories.map(s => s.id)
                win.open(2); out.open = at()
                // The view as it comes after `reader opened` from Companion: the first story read, scored no more
                store.items = store.items.map(x => x.id === ids[0] ? Object.assign({}, x, { read: true, score: 0 }) : x)
                store.reloaded()
                out.listed = win.stories.length
                // the one after the open story in the list now (stories of the same score may swap places in the
                // sort, which QML's JavaScript doesn't keep stable)
                const now = win.stories.map(s => s.title)
                out.want = now[now.indexOf(out.open) + 1]
                win.openNext(1); out.next = at() })''')
        self.assertEqual(5, out["listed"])
        self.assertEqual(out["want"], out["next"], out)


if __name__ == "__main__":
    unittest.main()
