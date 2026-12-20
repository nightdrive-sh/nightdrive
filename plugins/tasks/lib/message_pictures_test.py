#!/usr/bin/env python3
"""A picture named in a message goes to Claude with it as an image part, in an app's conversation that can't read it by
its path (message_pictures.py, #5528): run with
`.github/ci/check.py --test plugins/tasks/lib/message_pictures_test.py`. Claude Code is
work_test.py's fake, which writes down the message's content as it came on its stdin."""

import base64
import shutil
import sys
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import chat_test  # noqa: E402
import message_pictures  # noqa: E402

# A 1×1 red PNG
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==")


MAGICK = shutil.which("magick")


class Content(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def make(self, name, *how):
        f = self.tmp / name
        message_pictures.subprocess.run(["magick", *how, str(f)], check=True)
        return f

    def size(self, part):
        """A part's picture's width and height"""
        out = message_pictures.subprocess.run(["magick", "identify", "-format", "%w %h", "-"], check=True, capture_output=True,
                                              input=base64.b64decode(part["source"]["data"])).stdout
        return tuple(int(n) for n in out.split())

    def test_a_picture_goes_with_the_words(self):
        f = self.tmp / "pasted-2026-12-20-150000.png"
        f.write_bytes(PNG)
        said = f"Where does this go?\n\n[Image: {f}]"
        out = message_pictures.content(said)
        self.assertEqual(out[0], {"type": "text", "text": said})          # the thread shows the line as before
        self.assertEqual(out[1]["type"], "image")
        self.assertEqual(out[1]["source"]["media_type"], "image/jpeg" if MAGICK else "image/png")
        self.assertEqual(len(out), 2)

    def test_none_given_stays_words(self):
        (self.tmp / "notes.pdf").write_bytes(b"%PDF")
        (self.tmp / "local.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"><image href="/etc/x.png"/></svg>')
        for said in ("Just words", f"[Image: {self.tmp}/gone.png]", f"[File: {self.tmp}/notes.pdf]",
                     f"[Image: {self.tmp}/notes.pdf]", f"[Image: {self.tmp}/local.svg]",
                     f"not a line of its own [Image: {self.tmp}/x.png]"):
            self.assertEqual(message_pictures.content(said), said)

    @unittest.skipUnless(MAGICK, "needs ImageMagick")
    def test_its_bytes_say_what_it_is(self):
        """A JPEG saved as .png: the API refused it as a PNG, and every later turn of the conversation with it"""
        f = self.make("photo.jpg", "-size", "40x30", "xc:red")
        f = f.rename(self.tmp / "wall.png")
        part = message_pictures.content(f"[Image: {f}]")[1]
        self.assertEqual((part["source"]["media_type"], self.size(part)), ("image/jpeg", (40, 30)))
        with unittest.mock.patch.object(message_pictures.shutil, "which", return_value=None):    # without ImageMagick
            self.assertEqual(message_pictures.content(f"[Image: {f}]")[1]["source"]["media_type"], "image/jpeg")

    @unittest.skipUnless(MAGICK, "needs ImageMagick")
    def test_a_big_one_is_made_smaller(self):
        for f in (self.make("big.bmp", "-size", "1600x1200", "plasma:"), self.make("long.png", "-size", "600x9000", "xc:white")):
            part = message_pictures.content(f"[Image: {f}]")[1]
            self.assertEqual(part["source"]["media_type"], "image/jpeg")
            self.assertLessEqual(max(self.size(part)), 2000)

    def test_a_message_stops_at_its_total(self):
        files = []
        for n in range(3):
            files.append(self.tmp / f"{n}.png")
            files[-1].write_bytes(PNG)
        said = "\n".join(f"[Image: {f}]" for f in files)
        one = len(message_pictures.part(files[0])["source"]["data"])
        with unittest.mock.patch.object(message_pictures, "TOTAL", one * 2):
            self.assertEqual(len(message_pictures.content(said)), 3)       # the words and two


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
            self.assertEqual(content[1]["type"], "image")
            self.assertTrue(base64.b64decode(content[1]["source"]["data"]))
        # The thread shows the words and the picture's line, which the field shows as its thumbnail (ClaudePasted.js)
        sid = self.tasks("chat", "--json", "show", "forge:a")["session"]
        self.ended(sid, 1)
        self.assertEqual(next(e for e in self.events(sid) if e["type"] == "nightdrive_turn")["prompt"], said)


if __name__ == "__main__":
    unittest.main()
