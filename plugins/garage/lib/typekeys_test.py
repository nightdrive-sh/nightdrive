#!/usr/bin/env python3
"""typekeys.py's layouts against the console keymaps a guest has (kbd's xkb/*.map.gz, made from XKB): every character
a layout types is the one that key and its modifiers give there. A layout typed wrong sends a password a VM refuses
(#3658: "-" on a fi-mac VM typed by the US layout)."""
import gzip
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
KBD = "/usr/lib/kbd/keymaps/xkb"

# qemu's qcodes as Linux keycodes, for the keys typekeys uses
CODES = {"grave_accent": 41, "minus": 12, "equal": 13, "bracket_left": 26, "bracket_right": 27, "semicolon": 39,
         "apostrophe": 40, "backslash": 43, "less": 86, "comma": 51, "dot": 52, "slash": 53, "e": 18,
         **{str(n): n + 1 for n in range(1, 10)}, "0": 11}
DEAD = {"dead_acute": "´", "dead_grave": "`", "dead_circumflex": "^", "dead_tilde": "~", "dead_diaeresis": "¨"}
COLUMN = {(): 0, ("shift",): 1, ("alt_r",): 2, ("shift", "alt_r"): 3}


def load():
    sys.argv = ["typekeys.py", "-", "-", "us"]
    src = open(os.path.join(HERE, "typekeys.py")).read().replace("\nmain()\n", "\n")
    mod = {"__name__": "typekeys"}
    exec(compile(src, "typekeys.py", "exec"), mod)
    return mod


def console(name):
    """{(keycode, column): character} from a kbd map, in either of its two forms"""
    out = {}
    cols = {"plain": 0, "shift": 1, "altgr": 2, "altgr shift": 3}
    with gzip.open(os.path.join(KBD, name + ".map.gz"), "rt") as f:
        for line in f:
            m = re.match(r"keycode\s+(\d+)\s*=\s*(.*)", line)
            if m:
                for col, sym in enumerate(m.group(2).split()[:4]):
                    out[(int(m.group(1)), col)] = sym
                continue
            m = re.match(r"(plain|shift|altgr|altgr shift)\s+keycode\s+(\d+)\s*=\s*(\S+)", line)
            if m:
                out[(int(m.group(2)), cols[m.group(1)])] = m.group(3)
    return {k: char(v) for k, v in out.items()}


def char(sym):
    sym = sym.lstrip("+")
    if sym.startswith("U+"):
        return chr(int(sym[2:], 16))
    return DEAD.get(sym, sym)


class Layouts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tk = load()

    def check(self, layout):
        keys = self.tk["keymap"](layout)
        table = console(layout)
        for ch, presses in keys.items():
            *mods, key = presses[0]
            if key not in CODES:
                continue
            with self.subTest(layout=layout, ch=ch):
                self.assertEqual(table.get((CODES[key], COLUMN[tuple(mods)])), ch)

    @unittest.skipUnless(os.path.exists(f"{KBD}/fi.map.gz"), "kbd's keymaps aren't installed")
    def test_fi(self):
        self.check("fi")

    @unittest.skipUnless(os.path.exists(f"{KBD}/fi-mac.map.gz"), "kbd's keymaps aren't installed")
    def test_fi_mac(self):
        self.check("fi-mac")

    def test_password_characters(self):
        # The keys of #3658's password: "-" and ä/ö are the same keys on both Finnish layouts, not the US ones
        for layout in ("fi", "fi-mac"):
            keys = self.tk["keymap"](layout)
            self.assertEqual(keys["-"], [["slash"]])
            self.assertEqual(keys["ä"], [["apostrophe"]])
            self.assertEqual(keys["ö"], [["semicolon"]])
        self.assertEqual(self.tk["keymap"]("us")["-"], [["minus"]])

    def test_mac_has_no_dead_keys(self):
        keys = self.tk["keymap"]("fi-mac")
        self.assertEqual(keys["^"], [["shift", "bracket_right"]])
        self.assertEqual(keys["{"], [["shift", "alt_r", "8"]])
        self.assertEqual(keys["@"], [["alt_r", "backslash"]])


if __name__ == "__main__":
    unittest.main()
