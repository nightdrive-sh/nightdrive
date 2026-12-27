#!/usr/bin/env python3
"""Ask Claude's pieces before they are sent (#4440, draft.py): run through `.github/ci/check.py --test FILE`. A file
dropped is named where it is; a pasted picture and a capture's parts are kept in the draft folder (600) under clean,
unique names, a selection's piece says its window and length; a password manager's copy is never read; unpaste removes
only the draft folder's own files."""

import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "draft.py"
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 32


class Draft(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(self.tmp)]))
        self.run_dir = self.tmp / "run"
        self.run_dir.mkdir(mode=0o700)
        self.draft = self.run_dir / "nightdrive/ask-claude/draft"
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.clip_types = ""

    def fake_clipboard(self, types, data=b""):
        """A wl-paste that lists types and gives data, so no test reads the real clipboard"""
        (self.tmp / "clip").write_bytes(data)
        w = self.bin / "wl-paste"
        w.write_text("#!/bin/sh\n"
                     f'[ "$1" = --list-types ] && {{ printf "%s\\n" {" ".join(repr(t) for t in types)}; exit 0; }}\n'
                     f'cat {self.tmp / "clip"}\n')
        w.chmod(0o755)

    def draft_cmd(self, *args, ok=True):
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "XDG_RUNTIME_DIR": str(self.run_dir), "HOME": str(self.tmp)}
        p = subprocess.run(["python3", "-I", str(SCRIPT), *args], capture_output=True, text=True, env=env)
        if ok:
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout)
        self.assertNotEqual(p.returncode, 0)
        return p.stderr

    def capture(self, meta, **files):
        d = self.tmp / "send"
        d.mkdir(exist_ok=True)
        (d / "meta.json").write_text(json.dumps(meta))
        for name, data in files.items():
            (d / name.replace("_", ".")).write_bytes(data)
        return d

    def test_dropped_files_stay_where_they_are(self):
        f = self.tmp / "notes.pdf"
        f.write_bytes(b"%PDF")
        pic = self.tmp / "shot.PNG"
        pic.write_bytes(PNG)
        out = self.draft_cmd("paste", "--json", "--", str(f), str(self.tmp), str(pic))["pasted"]
        self.assertEqual(out, [{"name": "notes.pdf", "path": str(f), "image": False},
                               {"name": "shot.PNG", "path": str(pic), "image": True}])
        self.assertIn("folder", self.draft_cmd("paste", "--", str(self.tmp), ok=False))

    def test_clipboard_picture_kept_in_draft(self):
        self.fake_clipboard(["text/plain", "image/png"], PNG)
        [p] = self.draft_cmd("paste", "--json", "--")["pasted"]
        path = Path(p["path"])
        self.assertEqual(path.parent, self.draft)
        self.assertTrue(p["image"])
        self.assertEqual(path.read_bytes(), PNG)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.draft.stat().st_mode & 0o777, 0o700)

    def test_clipboard_text_or_secret_left_to_the_field(self):
        self.fake_clipboard(["text/plain"], b"hello")
        self.assertEqual(self.draft_cmd("paste", "--json")["pasted"], [])
        self.fake_clipboard(["x-kde-passwordManagerHint", "image/png"], PNG)
        self.assertEqual(self.draft_cmd("paste", "--json")["pasted"], [])

    def test_selection_named_by_window(self):
        d = self.capture({"title": "Notes / Plan: ä", "class": "x"}, primary_txt="hyvää päivää".encode())
        [p] = self.draft_cmd("capture", "--json", "--", str(d), "selection")["pasted"]
        self.assertEqual(p["name"], "Notes   Plan: ä.txt")
        self.assertEqual(p["label"], "Notes   Plan: ä · 12 characters")
        self.assertEqual(p["glyph"], "text-cursor")
        self.assertFalse(p["image"])
        self.assertEqual(Path(p["path"]).read_text(), "hyvää päivää")
        # Twice: a name of its own each time
        [q] = self.draft_cmd("capture", "--", str(d), "selection")["pasted"]
        self.assertEqual(q["name"], "Notes   Plan: ä 2.txt")

    def test_capture_files_picture_screenshot(self):
        a = self.tmp / "a.txt"
        a.write_text("a")
        d = self.capture({"title": "Files"}, files=f"{a}\n{self.tmp}\n".encode(), clipboard_png=PNG, window_png=PNG)
        self.assertEqual([p["path"] for p in self.draft_cmd("capture", "--", str(d), "files")["pasted"]], [str(a)])
        [img] = self.draft_cmd("capture", "--", str(d), "image")["pasted"]
        self.assertTrue(img["image"] and img["name"].startswith("clipboard-"))
        [shot] = self.draft_cmd("capture", "--", str(d), "screenshot")["pasted"]
        # The window's title names it, in the field and for Claude (#6104)
        self.assertEqual(shot["label"], "Files")
        self.assertRegex(shot["name"], r"^Files \d{4}-\d\d-\d\d-\d{6}\.png$")
        wide = self.capture({"title": "𝗕" * 70}, window_png=PNG)
        [long] = self.draft_cmd("capture", "--", str(wide), "screenshot")["pasted"]
        self.assertTrue(Path(long["path"]).is_file())
        # Kept apart from the capture, which the next one empties
        subprocess.run(["rm", "-rf", str(d)])
        self.assertTrue(Path(shot["path"]).is_file())

    def test_capture_refuses_what_wasnt_gathered(self):
        d = self.capture({"title": "x"})
        (d / "primary.txt").symlink_to(self.tmp / "elsewhere")
        self.draft_cmd("capture", "--", str(d), "selection", ok=False)
        self.draft_cmd("capture", "--", str(d), "clipboard", ok=False)
        self.draft_cmd("capture", "--", str(d), "nonsense", ok=False)
        self.draft_cmd("capture", "--", str(self.tmp / "none"), "files", ok=False)

    def test_unpaste_only_draft_files(self):
        self.fake_clipboard(["image/png"], PNG)
        [p] = self.draft_cmd("paste")["pasted"]
        mine = self.tmp / "mine.png"
        mine.write_bytes(PNG)
        self.draft_cmd("unpaste", "--json", "--", p["path"], str(mine))
        self.assertFalse(Path(p["path"]).exists())
        self.assertTrue(mine.exists())

    def test_old_pieces_go(self):
        self.fake_clipboard(["image/png"], PNG)
        self.draft_cmd("paste")
        old = self.draft / "stale.png"
        old.write_bytes(PNG)
        t = time.time() - 25 * 3600
        os.utime(old, (t, t))
        [new] = self.draft_cmd("paste")["pasted"]
        self.assertFalse(old.exists())
        self.assertTrue(Path(new["path"]).exists())


if __name__ == "__main__":
    unittest.main()
