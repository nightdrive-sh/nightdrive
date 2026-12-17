#!/usr/bin/env python3
"""`nightdrive topbar adjust` (#4746): every size it saves goes to the git-ignored local.adjust.conf, never to the
repo's adjust.conf (a change there stops `nightdrive update`). Its load and save, in a throwaway folder.
Run with `.github/ci/check.py --test config/topbar/scripts/adjust_test.py`."""

import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PUBLIC = "# sizes\ntext              12.5\nicon              16\nclaude            18\nwifi              17\n"


def load_adjust():
    loader = importlib.machinery.SourceFileLoader("adjust", str(HERE / "adjust"))
    spec = importlib.util.spec_from_loader("adjust", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class Adjust(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = Path(self.tmp.name, "topbar")
        self.top.mkdir()
        (self.top / "adjust.conf").write_text(PUBLIC)
        (self.top / "modules.jsonc").write_text('// modules\n[{"name": "claude"}, {"name": "wifi"}, {"name": "volume"}]\n')
        self.a = load_adjust()
        self.a.TOP = str(self.top)
        self.a.CONF, self.a.LOCAL_CONF = str(self.top / "adjust.conf"), str(self.top / "local.adjust.conf")
        self.a.MODULES, self.a.LOCAL_MODULES = str(self.top / "modules.jsonc"), str(self.top / "local.modules.jsonc")
        self.a.PLUGINS = str(self.top / "none.json")

    def tearDown(self):
        self.tmp.cleanup()

    def local(self):
        """local.adjust.conf's rows as {element: size}."""
        p = self.top / "local.adjust.conf"
        if not p.exists():
            return None
        rows = [l.split("#", 1)[0].split() for l in p.read_text().split("\n")]
        return {f[0]: f[1] for f in rows if len(f) >= 2}

    def change(self, el, size):
        rows, lines = self.a.load()
        row = next(r for r in rows if r.el == el)
        row.size = size
        self.a.save(rows, lines)
        return rows, lines

    def test_a_built_in_row_goes_to_local(self):
        self.change("claude", 19.5)
        self.assertEqual((self.top / "adjust.conf").read_text(), PUBLIC)
        self.assertEqual(self.local(), {"claude": "19.5"})

    def test_a_default_row_goes_to_local(self):
        # volume has no row: it had the icon size
        self.change("volume", 15)
        self.assertEqual((self.top / "adjust.conf").read_text(), PUBLIC)
        self.assertEqual(self.local(), {"volume": "15"})

    def test_local_wins_and_is_changed_in_place(self):
        (self.top / "local.adjust.conf").write_text("# mine\nwifi              20\n")
        rows, _ = self.a.load()
        self.assertEqual([r.size for r in rows if r.el == "wifi"], [20])     # once, with local's size
        self.change("wifi", 21)
        self.assertEqual((self.top / "local.adjust.conf").read_text(), "# mine\nwifi              21\n")

    def test_reset_drops_the_override(self):
        # Back at adjust.conf's size, it follows adjust.conf again (an update may change it)
        rows, lines = self.change("claude", 20)
        self.change_row(rows, lines, "wifi", 18)
        self.change_row(rows, lines, "claude", 18)
        self.assertEqual(self.local(), {"wifi": "18"})
        self.change_row(rows, lines, "claude", 17)
        self.assertEqual(self.local(), {"wifi": "18", "claude": "17"})
        self.assertEqual((self.top / "adjust.conf").read_text(), PUBLIC)

    def test_a_reset_row_keeps_its_place(self):
        # A row reset and changed again after another row was added: both lines survive (review of #4746)
        rows, lines = self.change("wifi", 17.5)
        self.change_row(rows, lines, "wifi", 17)
        self.change_row(rows, lines, "volume", 18)
        self.change_row(rows, lines, "wifi", 19)
        self.assertEqual(self.local(), {"volume": "18", "wifi": "19"})
        self.change_row(rows, lines, "volume", 14)
        self.assertEqual(self.local(), {"volume": "14", "wifi": "19"})

    def change_row(self, rows, lines, el, size):
        next(r for r in rows if r.el == el).size = size
        self.a.save(rows, lines)

    def test_writes_through_a_link(self):
        # An overlay links local.adjust.conf into its own folder: the file there changes, the link stays
        overlay = Path(self.tmp.name, "overlay")
        overlay.mkdir()
        (overlay / "local.adjust.conf").write_text("text              13\n")
        (self.top / "local.adjust.conf").symlink_to(overlay / "local.adjust.conf")
        self.change("icon", 17)
        self.assertTrue((self.top / "local.adjust.conf").is_symlink())
        self.assertEqual(self.local(), {"text": "13", "icon": "17"})


if __name__ == "__main__":
    unittest.main()
