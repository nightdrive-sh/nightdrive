#!/usr/bin/env python3
"""testwin keys' key names (#4260): `.github/ci/check.py --test config/hypr/scripts/testwin_keys_test.py`.

A name xkb doesn't know ("?", a typo) is refused before it reaches Hyprland, which would send an empty keycode for it;
the names, keycodes and modifiers testwin's users send pass. test_keys_sandbox_test.py tries the Lua side."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testwin_keys as tk  # noqa: E402

HAVE_XKB = tk.xkb() is not None


@unittest.skipUnless(HAVE_XKB, "needs libxkbcommon (libxkbcommon)")
class Names(unittest.TestCase):
    def test_known(self):
        for key in ("a", "A", "s", "1", "Return", "return", "Escape", "Tab", "Left", "F2", "Home", "Delete",
                    "BackSpace", "space", "plus", "minus", "question", "slash"):
            self.assertEqual(tk.check_key(key), key)

    def test_unknown_refused(self):
        for key in ("nosuchkey", "Enter", "Esc", "ctrl"):
            with self.assertRaisesRegex(tk.KeyRefused, "not a key name"):
                tk.check_key(key)

    def test_typed_character_named(self):
        # A key sheet's "?" as typed: to Hyprland it would be NoSymbol, an empty keycode
        with self.assertRaisesRegex(tk.KeyRefused, r"\? \(its xkb name is question"):
            tk.check_key("?")
        with self.assertRaisesRegex(tk.KeyRefused, "its xkb name is slash"):
            tk.check_key("/")

    def test_chord(self):
        self.assertEqual(tk.chord("ctrl+shift+s"), {"mods": "CTRL SHIFT", "key": "s"})
        self.assertEqual(tk.chord("shift+Tab"), {"mods": "SHIFT", "key": "Tab"})
        self.assertEqual(tk.chord("+"), {"mods": "", "key": "plus"})
        self.assertEqual(tk.chord("cmd+question"), {"mods": "SUPER", "key": "question"})

    def test_chord_refused(self):
        for text in ("ctrl+", "hyper+a", "shift+?", "ctrl+nosuchkey"):
            with self.assertRaises(tk.KeyRefused):
                tk.chord(text)


class Codes(unittest.TestCase):
    """Keycodes go as they are, without xkb: Hyprland takes a number over 9 and code:N as one."""

    def test_codes(self):
        for key in ("36", "code:36", "code:9"):
            self.assertTrue(tk.is_code(key))
            self.assertEqual(tk.check_key(key), key)

    def test_digits_are_keys(self):
        for key in ("1", "9", "code:", "code:x"):
            self.assertFalse(tk.is_code(key))


class Refused(unittest.TestCase):
    def test_says_what_to_send(self):
        self.assertIn("shift+plus", tk.refused("question"))
        self.assertIn("question", tk.refused("question"))



class Lua(unittest.TestCase):
    def test_literals(self):
        self.assertEqual(tk.lua(True), "true")
        self.assertEqual(tk.lua(False), "false")
        self.assertEqual(tk.lua("ä\"b"), '"ä\\"b"')
        self.assertEqual(tk.lua([{"mods": "", "key": "a"}]), '{ { mods = "", key = "a" } }')


class Quiet(unittest.TestCase):
    """NAME.quiet: AppTestKeys' pid, so keys go with no focus moved only to the program that wrote it (#4266)"""
    def test_pid(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "TESTWIN-1.quiet")
            self.assertFalse(tk.quiet_keys(path, 42))          # none: the focus path
            with open(path, "w") as f:
                f.write("42\n")
            self.assertTrue(tk.quiet_keys(path, 42))
            self.assertFalse(tk.quiet_keys(path, 43))         # another program's window
            with open(path, "w") as f:
                f.write("")
            self.assertFalse(tk.quiet_keys(path, 0))


if __name__ == "__main__":
    unittest.main()
