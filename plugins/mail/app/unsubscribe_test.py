#!/usr/bin/env python3
"""The reading bar's Unsubscribe (unsubscribe.js, #4111): which message's link the thread's button takes, and what its
tip says. Run with `.github/ci/check.py --test plugins/mail/app/unsubscribe_test.py`.

unsubscribe.js is QML's JavaScript, so it runs in Quickshell (offscreen) and its answers are read back here."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import Quickshell
import "%s" as Unsub
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const c = %s, out = {}
            for (const k in c) {
                const link = Unsub.pick(c[k][0], c[k][1])
                out[k] = { link: link, action: Unsub.action(link) }
            }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""

WEB = {"url": "https://news.example.com/u?id=1", "kind": "web", "from": "header"}
OLD_WEB = {"url": "https://old.example.com/u", "kind": "web", "from": "body"}
MAIL = {"url": "mailto:leave@lists.example.org?subject=unsubscribe", "kind": "mail", "from": "header"}

A, B, C = {"id": "a@x"}, {"id": "b@x"}, {"id": "c@x"}
DRAFT = {"id": "d@x", "draft": True}

CASES = {
    "one": [[A], {"a@x": WEB}],
    # The newest issue's link, not an older one's
    "newest": [[A, B], {"a@x": OLD_WEB, "b@x": WEB}],
    # The user's reply last has none: the newsletter's before it still counts
    "reply_after": [[A, B], {"a@x": WEB}],
    "draft_last": [[A, DRAFT], {"a@x": WEB, "d@x": OLD_WEB}],
    "mailto": [[A, B, C], {"b@x": MAIL}],
    "none": [[A, B], {}],
    "empty": [[], {}],
    "no_links": [[A], None],
}


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Unsubscribe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % ((HERE / "unsubscribe.js").as_uri(), json.dumps(CASES)))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("unsubscribe.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_a_newsletter_has_the_button(self):
        self.assertEqual(self.out["one"]["link"], WEB)
        [button] = self.out["one"]["action"]
        self.assertEqual(button["id"], "unsubscribe")
        self.assertEqual(button["text"], "Unsubscribe")

    def test_the_newest_issue_link_wins(self):
        self.assertEqual(self.out["newest"]["link"], WEB)

    def test_a_reply_or_draft_after_it_doesnt_hide_it(self):
        self.assertEqual(self.out["reply_after"]["link"], WEB)
        self.assertEqual(self.out["draft_last"]["link"], WEB)

    def test_the_tip_says_where_it_goes(self):
        self.assertEqual(self.out["one"]["action"][0]["tip"], "Unsubscribe: opens news.example.com in the browser")
        self.assertEqual(self.out["mailto"]["action"][0]["tip"], "Unsubscribe: writes to leave@lists.example.org")

    def test_no_link_no_button(self):
        for case in ("none", "empty", "no_links"):
            self.assertIsNone(self.out[case]["link"], case)
            self.assertEqual(self.out[case]["action"], [], case)


if __name__ == "__main__":
    unittest.main()
