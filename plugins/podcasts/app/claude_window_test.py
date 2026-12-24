#!/usr/bin/env python3
"""Claude in the Podcasts window (#5742), offscreen on a made-up shelf with a stand-in for Claude: For you's cards, heard
before subscribing, and podcasts_play's command with its undo, on the open window.

    .github/ci/check.py --test plugins/podcasts/app/claude_window_test.py
"""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import podwindow  # noqa: E402
from podwindow import BREAD, FERRY, MOON  # noqa: E402


class ClaudeTest(podwindow.Case):
    def test_for_you(self):
        s = self.app.press("4")["pod"]
        self.assertEqual((s["view"], s["count"]), ("foryou", 0))
        self.app.press(*"calm", "Return", quiet=100)
        s = self.until(lambda p: p["count"] == 1)
        self.assertEqual((s["said"], s["podcasts"]), ("calm", 5))
        # Its newest episode plays before it is subscribed to, and goes to Up Next
        s = self.app.press("Return", "j", "p")["pod"]
        s = self.until(lambda p: p["playing"])
        self.assertEqual((s["view"], s["podcasts"], s["now"].split("/")[0]), ("foryou", 5, s["ids"][0]))
        self.app.press("Space")
        # Heard since it was suggested: e and its undo know how far, and e twice is as it was
        ep = s["now"]
        self.cli("now", self.eps[FERRY])
        self.cli("place", ep, "42")
        at = lambda: self.cli("place", ep)
        self.app.press(quiet=400)
        self.app.press("e", quiet=400)
        self.assertTrue(at()["played"])
        self.app.press("ctrl+z", quiet=400)
        self.assertEqual((at()["played"], at()["place"]), (False, 42))
        self.app.press("e", quiet=400)
        self.app.press("e", quiet=400)
        self.assertFalse(at()["played"])
        # ⏎ is its page, h the way back to the cards as they were
        self.app.press("Return")
        s = self.until(lambda p: p["view"] == "podcast" and p["count"] == 2)
        self.assertEqual(s["podcast"], "Moss and Lichen")
        self.app.call("podcasts", "subscribe")
        self.until(lambda p: p["podcasts"] == 6)
        s = self.app.press("h")["pod"]
        self.assertEqual((s["view"], s["count"], s["index"]), ("foryou", 1, 0))

    def test_for_you_without_an_answer(self):
        (self.app.home / "claude-bin/claude").write_text("#!/bin/sh\necho 'Please run /login' >&2\nexit 1\n")
        self.app.call("podcasts", "suggest", "games")
        s = self.until(lambda p: p["said"] == "games" and not p["asking"])
        self.assertIn("Please run /login", s["suggested"])

    def test_asked_again_while_the_first_ends(self):
        """A, then B, then A: the first A's end isn't the last one's answer."""
        for w in ("calm", "loud", "calm"):
            self.app.call("podcasts", "suggest", w)
        s = self.until(lambda p: p["said"] == "calm" and not p["asking"])
        self.assertEqual((s["suggested"], s["count"]), ("", 1))

    def command(self, *args, ok=True):
        # A copy beside the test's window: the checkout's own command finds no window of its folder and opens another
        cmd = self.app.folder.parent / "bin-here/podcasts"
        if not cmd.exists():
            cmd.parent.mkdir()
            shutil.copy(podwindow.ROOT / "plugins/podcasts/bin/podcasts", cmd)
        r = subprocess.run([str(cmd), *args], env=self.app.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode == 0, ok, r.stderr)
        if not ok:
            return r.stderr
        return json.loads(r.stdout.splitlines()[-1])

    @unittest.skipUnless(shutil.which("jq"), "needs jq")
    def test_played_by_claude_and_undone(self):
        before = self.command("playing-now")
        self.assertEqual(before, {"was": self.eps[FERRY], "sounding": "no"})
        queue = self.app.state()["pod"]["queue"]
        got = self.command("play-episode", self.eps[BREAD])
        self.assertEqual((got["title"], got["place"]), (BREAD, 2))
        self.until(lambda p: p["playing"] and p["now"] == self.eps[BREAD])
        # The same again only goes on
        self.command("play-episode", self.eps[BREAD])
        self.assertTrue(self.app.state()["pod"]["playing"])
        self.command("unplay-episode", before["was"], got["id"], str(got["place"]), got["heard"], before["sounding"])
        s = self.until(lambda p: p["now"] == self.eps[FERRY] and not p["playing"])
        self.assertEqual(s["queue"], queue)
        # What sounded before sounds again: from within its made-up sound, which is shorter than the feed says
        self.cli("place", self.eps[FERRY], "5")
        self.until(lambda p: p["place"] == 5)
        self.app.call("podcasts", "play")
        self.until(lambda p: p["playing"])
        before = self.command("playing-now")
        self.assertEqual(before["sounding"], "yes")
        got = self.command("play-episode", self.eps[MOON])
        self.command("unplay-episode", before["was"], got["id"], str(got["place"]), got["heard"], before["sounding"])
        s = self.until(lambda p: p["now"] == self.eps[FERRY] and p["playing"])
        self.assertEqual(s["queue"], queue)

        # Something the user started since plays on
        self.assertIn("Something else", self.command("unplay-episode", self.eps[MOON], self.eps[MOON], "0", "no", "yes", ok=False))
        self.assertEqual((self.app.state()["pod"]["playing"], self.app.state()["pod"]["now"]), (True, self.eps[FERRY]))


if __name__ == "__main__":
    unittest.main()
