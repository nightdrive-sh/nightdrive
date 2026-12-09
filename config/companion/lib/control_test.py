"""A send's paste gives the clipboard back as it was (control.py, #4779): a password as a password, so cliphist doesn't
keep it, a picture as a picture rather than cleared, nothing for an empty one. Fake wl-paste and wl-copy on the PATH.

    .github/ci/check.py --test config/companion/lib/control_test.py
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import control  # noqa: E402

# wl-paste: --list-types prints CLIP/types (fails when there is none), --type MIME prints CLIP/data
FAKE_PASTE = """#!/bin/sh
[ -s "$CLIP/types" ] || { echo "Nothing is copied" >&2; exit 1; }
if [ "$1" = --list-types ]; then cat "$CLIP/types"; else cat "$CLIP/data"; fi
"""
# wl-copy: each call a line of CLIP/copies, {args, input}; --clear reads nothing
FAKE_COPY = """#!/usr/bin/python3
import json, os, sys
args = sys.argv[1:]
data = "" if "--clear" in args else sys.stdin.buffer.read().decode("latin-1")
with open(os.path.join(os.environ["CLIP"], "copies"), "a") as f:
    f.write(json.dumps({"args": args, "input": data}) + "\\n")
"""


class PasteTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        bin_dir = os.path.join(self.dir, "bin")
        os.mkdir(bin_dir)
        for name, text in (("wl-paste", FAKE_PASTE), ("wl-copy", FAKE_COPY)):
            path = os.path.join(bin_dir, name)
            with open(path, "w") as f:
                f.write(text)
            os.chmod(path, 0o755)
        env = {"CLIP": self.dir, "PATH": bin_dir + os.pathsep + os.environ.get("PATH", "")}
        self.keys = []
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(control, "RESTORE_DELAY", 0),
                  mock.patch.object(control, "_key", lambda *k: self.keys.append(k)),
                  mock.patch.object(control, "bring_up", lambda addr: None)):
            p.start()
            self.addCleanup(p.stop)

    def clipboard(self, types, data):
        with open(os.path.join(self.dir, "types"), "w") as f:
            f.write("".join(t + "\n" for t in types))
        with open(os.path.join(self.dir, "data"), "wb") as f:
            f.write(data)

    def copies(self):
        with open(os.path.join(self.dir, "copies")) as f:
            return [json.loads(line) for line in f]

    def send(self):
        control._paste("0xabc", "hello", True)
        sent, back = self.copies()
        self.assertEqual((sent["args"], sent["input"]), (["--sensitive"], "hello"))
        self.assertEqual(self.keys, [("Insert", "SHIFT"), ("Return",)])
        return back

    def test_text_back_as_text(self):
        self.clipboard(["text/plain;charset=utf-8", "text/plain", "UTF8_STRING"], b"old words")
        back = self.send()
        self.assertEqual((back["args"], back["input"]), ([], "old words"))

    def test_a_password_back_as_a_password(self):
        # wl-copy --sensitive offers the hint beside the text; restored without it, cliphist stored it on disk
        self.clipboard(["text/plain;charset=utf-8", "text/plain", "x-kde-passwordManagerHint"], b"hunter2")
        back = self.send()
        self.assertEqual((back["args"], back["input"]), (["--sensitive"], "hunter2"))

    def test_a_picture_back_as_a_picture(self):
        # read as text it failed, and the clipboard was cleared
        png = b"\x89PNG\r\n\x1a\nbytes"
        self.clipboard(["image/png"], png)
        back = self.send()
        self.assertEqual(back["args"], ["--type", "image/png"])
        self.assertEqual(back["input"].encode("latin-1"), png)

    def test_a_browsers_picture_back_as_a_picture(self):
        # Copy Image offers text/html beside it: that alone came back, and the picture was gone
        self.clipboard(["text/html", "text/_moz_htmlinfo", "image/png"], b"\x89PNG")
        self.assertEqual(self.send()["args"], ["--type", "image/png"])

    def test_empty_stays_empty(self):
        self.clipboard([], b"")
        back = self.send()
        self.assertEqual(back["args"], ["--clear"])


class StopTest(unittest.TestCase):
    """The server's SIGTERM (server.stopper): a shared screen stops, Extend's virtual one with it (#4779)."""

    def test_the_share_stops(self):
        import server
        state = mock.Mock()
        state.snapshot = None
        with self.assertRaises(SystemExit):
            server.stopper(state)()
        state.vnc.stop.assert_called_once_with("the server stopped")

    def test_and_the_last_look_goes_to_the_hub(self):
        import server
        state = mock.Mock()
        with self.assertRaises(SystemExit):
            server.stopper(state)()
        state.vnc.stop.assert_called_once()
        state.snapshot.flush.assert_called_once()
        state.calendarcopy.flush.assert_called_once_with(fresh=False)


if __name__ == "__main__":
    unittest.main()
