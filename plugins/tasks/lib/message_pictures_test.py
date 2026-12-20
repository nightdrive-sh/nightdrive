#!/usr/bin/env python3
"""A picture named in a message goes to Claude with it as an image part, in an app's conversation that can't read it by
its path (message_pictures.py, #5528): run with
`.github/ci/check.py --test plugins/tasks/lib/message_pictures_test.py`. Claude Code is
work_test.py's fake, which writes down the message's content as it came on its stdin."""

import base64
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import chat_test  # noqa: E402
import message_pictures  # noqa: E402

# A 1×1 red PNG
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==")


class Content(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_a_picture_goes_with_the_words(self):
        f = self.tmp / "pasted-2026-12-20-150000.png"
        f.write_bytes(PNG)
        said = f"Where does this go?\n\n[Image: {f}]"
        out = message_pictures.content(said)
        self.assertEqual(out[0], {"type": "text", "text": said})          # the thread shows the line as before
        self.assertEqual(out[1]["source"], {"type": "base64", "media_type": "image/png",
                                            "data": base64.b64encode(PNG).decode()})
        self.assertEqual(len(out), 2)

    def test_none_given_stays_words(self):
        (self.tmp / "notes.pdf").write_bytes(b"%PDF")
        for said in ("Just words", f"[Image: {self.tmp}/gone.png]", f"[File: {self.tmp}/notes.pdf]",
                     f"[Image: {self.tmp}/notes.pdf]", f"not a line of its own [Image: {self.tmp}/x.png]"):
            self.assertEqual(message_pictures.content(said), said)

    @unittest.skipUnless(shutil.which("magick"), "needs ImageMagick")
    def test_one_too_big_is_made_smaller(self):
        f = self.tmp / "big.bmp"
        f.write_bytes(PNG)
        message_pictures.subprocess.run(["magick", "-size", "1600x1200", "plasma:", str(f)], check=True)
        self.assertGreater(f.stat().st_size, message_pictures.MAX_BYTES)
        part = message_pictures.content(f"[Image: {f}]")[1]
        self.assertEqual(part["source"]["media_type"], "image/jpeg")
        self.assertLessEqual(len(base64.b64decode(part["source"]["data"])), message_pictures.MAX_BYTES)

    def test_only_where_it_cant_read(self):
        self.assertTrue(message_pictures.wanted({"only": ["forge_model_look"]}))
        self.assertTrue(message_pictures.wanted({"sandbox": True}))
        self.assertFalse(message_pictures.wanted({"only": [], "sandbox": False}))


class Turn(unittest.TestCase):
    # chat_test's home with work_test's fake Claude, not its tests
    setUp, tearDown, tasks, fake_claude, calls, until, fakes, ended, events = (getattr(chat_test.Chat, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "fakes", "ended", "events"))

    def test_claude_is_given_the_picture(self):
        """Forge's beside the models has only its tools (--only-tools), the design's is held to its folder (--sandbox):
        each gets the picture with the message; a conversation that can read it gets its line alone"""
        f = self.home / "pasted.png"
        f.write_bytes(PNG)
        said = f"What is this?\n\n[Image: {f}]"
        log = self.fakes()
        for n, (key, flags) in enumerate((("forge:a", ["--only-tools", "forge_model_look"]),
                                          ("forge:b", ["--sandbox"]), ("story:c", [])), 1):
            self.tasks("chat", "--json", "--dir", str(self.home), *flags, "say", key, said)
            content = self.calls(log, n)[n - 1]["argv"][-1]
            if not flags:
                self.assertEqual(content, said)
                continue
            self.assertEqual(content[0], {"type": "text", "text": said})
            self.assertEqual((content[1]["type"], content[1]["source"]["data"]), ("image", base64.b64encode(PNG).decode()))
        # The thread shows the words and the picture's line, which the field shows as its thumbnail (ClaudePasted.js)
        sid = self.tasks("chat", "--json", "show", "forge:a")["session"]
        self.ended(sid, 1)
        self.assertEqual(next(e for e in self.events(sid) if e["type"] == "nightdrive_turn")["prompt"], said)


if __name__ == "__main__":
    unittest.main()
