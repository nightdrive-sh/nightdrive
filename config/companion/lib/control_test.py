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
                  mock.patch.object(control, "_key", lambda key, mods="", addr=None: self.keys.append((key, mods, addr))),
                  mock.patch.object(control, "free_keyboard", lambda: None),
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
        self.assertEqual(self.keys, [("Insert", "SHIFT", "0xabc"), ("Return", "", "0xabc")])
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


    def test_back_when_hyprland_refuses_the_keys(self):
        self.clipboard(["text/plain"], b"old words")
        with mock.patch.object(control, "_key", mock.Mock(side_effect=ValueError("Hyprland didn't do it"))):
            with self.assertRaisesRegex(ValueError, "nothing was sent") as e:
                control._paste("0xabc", "hello", True)
        self.assertNotIsInstance(e.exception, control.Unsure)       # it never went: again may type it
        with mock.patch.object(control, "_key", mock.Mock(side_effect=[None, ValueError("no")])):
            with self.assertRaises(control.Unsure):
                control._paste("0xabc", "hello", True)
        self.assertEqual(self.copies()[-1]["input"], "old words")

    def test_a_clipboard_not_put_back_isnt_a_message_not_sent(self):
        # the page would send it again
        with mock.patch.object(control, "_copy_back", mock.Mock(side_effect=OSError("no"))):
            control._paste("0xabc", "hello", True)
        self.assertEqual(len(self.keys), 2)

    def test_nothing_pasted_when_the_clipboard_didnt_take_it(self):
        with open(os.path.join(self.dir, "bin", "wl-copy"), "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        with self.assertRaisesRegex(ValueError, "nothing was sent"):
            control._paste("0xabc", "hello", True)
        self.assertEqual(self.keys, [])


class KeyboardTest(unittest.TestCase):
    """What the keyboard's way needs first (#6090): no lock, no screensaver, and Hyprland's word that it did it"""

    def setUp(self):
        self.locked, self.savers, self.ran = False, 0, []

        def run(argv, **kw):
            self.ran.append(argv)
            out = ""
            if "locked" in argv:
                out = json.dumps({"locked": self.locked})
            elif "layers" in argv:
                names = ["wallpaper"] + ["nightdrive-rain"] * (self.savers > 0)
                self.savers -= 1
                out = json.dumps({"eDP-1": {"levels": {"3": [{"namespace": n} for n in names]}}})
            elif "dispatch" in argv:
                out = self.said
            return mock.Mock(stdout=out, returncode=0)
        p = mock.patch.object(control.subprocess, "run", run)
        p.start()
        self.addCleanup(p.stop)

    def stopped(self):
        return [a for a in self.ran if a[0].endswith("/screensaver/stop")]

    def test_locked(self):
        self.locked = True
        with self.assertRaisesRegex(ValueError, "locked.*nothing was sent"):
            control.free_keyboard()

    def test_the_screensaver_is_ended_and_waited_for(self):
        self.savers = 2
        control.free_keyboard()
        self.assertEqual((len(self.stopped()), self.savers), (1, -1))

    def test_one_that_stays(self):
        self.savers = 10 ** 6
        with mock.patch.object(control, "SAVER_WAIT", 0), self.assertRaisesRegex(ValueError, "screensaver"):
            control.free_keyboard()

    def test_nothing_in_the_way(self):
        control.free_keyboard()
        self.assertEqual(self.stopped(), [])

    def test_hyprlands_no_is_an_error(self):
        self.said = "ok"
        control._key("Return", addr="0xab")
        self.assertIn('window = "address:0xab"', self.ran[-1][-1])
        for self.said, words in (("warning: =[C]:-1: hl.focus: window not found", "closed"), ("error: x", "Hyprland")):
            with self.assertRaisesRegex(ValueError, words):
                control.focus("0xab")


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
