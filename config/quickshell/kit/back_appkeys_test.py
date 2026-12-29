#!/usr/bin/env python3
"""The key tests' keys share a window (#6310): appkeys_case takes it back to where it was between two keys, and starts a new
one only when that fails. Here, in the kit's example: every key's window does come back, a broken key is still found, and
found alone, as nothing of it is left for the keys after it; and the ways to the window that make a key cheap."""
import json
import sys
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

FOLDER = "config/quickshell/kit-example"
KEYS = "config/quickshell/kit/AppKeys.qml"
SHELL = FOLDER + "/shell.qml"


class Example(appkeys_case.Case):
    APP, FOLDER = "example", FOLDER
    PLACES = {"list": ["j"], "sidebar": ["Tab", "j"]}

    def ready(self, s):
        return len(s["rows"]) == 4 and len(s["nav"]) == 3

    def test_shared_keys(self):
        """kit-example/appkeys_test.py's"""


def changed(path, *pairs):
    text = (appkeys.ROOT / path).read_text()
    for old, new in pairs:
        assert text.count(old) == 1, (path, old)
        text = text.replace(old, new)
    return {path: text}


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Back(unittest.TestCase):
    def test_a_broken_key_is_found_alone(self):
        """⇧G goes to the first row in place of the last."""
        class Broken(Example):
            STAND_INS = changed(KEYS, (', last = t === "⇧g" || t === "End"', ', last = t === "End"'))

        whole, broken = Example("test_shared_keys"), Broken("test_shared_keys")
        self.addCleanup(whole.doCleanups)
        self.addCleanup(broken.doCleanups)
        was, now = whole.results(), broken.results()
        self.assertEqual(whole.wrong(was), {})
        did = lambda r: {at: how for at, (how, _, _) in r.items()}  # noqa: E731
        self.assertEqual(was.keys(), now.keys())
        self.assertEqual({at for at in was if did(was)[at] != did(now)[at]}, {("list", "⇧G"), ("sidebar", "⇧G")})
        self.assertEqual({at for ats in broken.wrong(now).values() for at in ats}, {("list", "⇧G"), ("sidebar", "⇧G")})
        self.assertEqual(whole.lost, [], "every key's window comes back")

    def test_window(self):
        """A menu closed again is no open panel; a notice goes when asked; still() sees what came after the last answer."""
        with appkeys.App(FOLDER, stand_ins=changed(SHELL, ("        AppTestKeys {}", """        AppTestKeys {}
        IpcHandler {
            target: "made-up"
            function twice(text: string): string { return text + text }
            function later(): void { soon.start() }
            function breaks(): void { nowhere.near() }
        }
        Timer { id: soon; interval: 40; onTriggered: toast.show("Came") }"""))) as app:
            first = app.until(lambda s: len(s["rows"]) == 4)
            self.assertEqual(app.first, first)
            self.assertEqual(app.inside("made-up", "twice", "j\"ä"), "j\"äj\"ä")
            self.assertEqual(app.inside("made-up", "later"), "")
            self.assertEqual(app.still(200)["toast"], "Came")
            self.assertEqual(app.hush()["toast"], "")
            self.assertEqual(app.still(), first)
            with self.assertRaisesRegex(AssertionError, "no made-up none"):
                app.inside("made-up", "none")
            with self.assertRaisesRegex(AssertionError, "nowhere"):
                app.inside("made-up", "breaks")
            app.press("ctrl+q")
            self.assertEqual(app.inside("made-up", "twice", "a"), "")


class Lanes(unittest.TestCase):
    def test_order(self):
        """What run says comes in the jobs' order, and a job is always after the same ones."""
        seen, lock = [], threading.Lock()

        def run(part):
            with lock:
                seen.append(part)
            return [json.dumps(job) for job in part]
        self.assertEqual(appkeys.lanes(list(range(7)), run, 3), [str(i) for i in range(7)])
        self.assertEqual(sorted(seen), [[0, 3, 6], [1, 4], [2, 5]])
        self.assertEqual(appkeys.lanes([1, 2], run, 5), ["1", "2"])


if __name__ == "__main__":
    unittest.main()
