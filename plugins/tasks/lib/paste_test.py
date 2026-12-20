#!/usr/bin/env python3
"""A picture pasted or a file dropped into a message field (#3937, #4172): kept with the task, or in Tasks' own folder for a project
manager and New task, never from the clipboard's text, and taken back only when it is Tasks' own. The clipboard is a
fake wl-paste on PATH. `.github/ci/check.py --test plugins/tasks/lib/paste_test.py`."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PNG = b"\x89PNG\r\n\x1a\n a screenshot"

# A clipboard: the types in $CLIP_TYPES, each type's content in $CLIP_DIR/<type with / as _>
FAKE = """#!/bin/sh
if [ "$1" = --list-types ]; then printf '%s\\n' $CLIP_TYPES; exit 0; fi
for a; do t=$a; done
cat "$CLIP_DIR/$(printf %s "$t" | tr / _)"
"""


class Paste(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.data = self.home / "tasks"
        self.state = self.home / "state/nightdrive/tasks"
        bin_ = self.home / "bin"
        bin_.mkdir()
        (bin_ / "wl-paste").write_text(FAKE)
        (bin_ / "wl-paste").chmod(0o755)
        self.clip = self.home / "clip"
        self.clip.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_"))}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.data), XDG_STATE_HOME=str(self.home / "state"),
                        NIGHTDRIVE_TASKS_NO_SIGNALS="1", PATH=f"{bin_}:{os.environ.get('PATH', '/usr/bin:/bin')}",
                        CLIP_DIR=str(self.clip), CLIP_TYPES="")

    def tearDown(self):
        self.tmp.cleanup()

    def clipboard(self, **types):
        """image_png=…: the type image/png ("_" for its "/"), the file the fake reads"""
        self.env["CLIP_TYPES"] = " ".join(t.replace("__", "-").replace("_", "/", 1) for t in types)
        for t, content in types.items():
            (self.clip / t.replace("__", "-")).write_bytes(content if isinstance(content, bytes) else content.encode())

    def tasks(self, *argv, ok=True):
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                           env=self.env, timeout=30)
        if ok:
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout)
        return p

    def test_a_screenshot_goes_with_the_task(self):
        uid = self.tasks("add", "--json", "--", "Look at it")["id"]
        self.clipboard(image_png=PNG, text_plain="ignored")
        got = self.tasks("paste", "--json", "--task", uid)["pasted"]
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0]["name"].startswith("pasted-") and got[0]["name"].endswith(".png"))
        self.assertEqual(Path(got[0]["path"]).read_bytes(), PNG)
        # It is the task's attachment: the page shows it, it moves with the task
        files = self.tasks("attachments", "--json", uid)["attachments"]
        self.assertEqual([f["path"] for f in files], [got[0]["path"]])
        # Two at once keep both
        again = self.tasks("paste", "--json", "--task", uid)["pasted"]
        self.assertNotEqual(again[0]["path"], got[0]["path"])

    def test_a_project_managers_picture_is_kept_in_tasks_own_folder(self):
        self.clipboard(image_jpeg=b"\xff\xd8jpeg")
        got = self.tasks("paste", "--json", "--list", "nightdrive")["pasted"]
        path = Path(got[0]["path"])
        self.assertEqual(path.parent, self.state / "pasted/nightdrive")
        self.assertEqual(path.suffix, ".jpg")
        self.assertNotIn("/tmp/", str(path).replace(str(self.home), ""))

    def test_text_on_the_clipboard_is_no_picture(self):
        self.clipboard(text_plain="hello")
        self.assertEqual(self.tasks("paste", "--json", "--list", "x")["pasted"], [])

    def test_files_copied_in_a_file_manager(self):
        shot, doc = self.home / "my shot.png", self.home / "notes.txt"
        shot.write_bytes(PNG)
        doc.write_text("notes")
        self.clipboard(text_uri__list=f"file://{str(shot).replace(' ', '%20')}\r\nfile://{doc}\r\n"
                                      f"file://{self.home}/gone.txt\r\n")
        got = self.tasks("paste", "--json")["pasted"]
        self.assertEqual([(g["name"], g["image"]) for g in got], [("my shot.png", True), ("notes.txt", False)])
        self.assertEqual(Path(got[0]["path"]).parent, self.state / "pasted/new")

    def test_three_pictures_copied_in_files_go_with_the_task(self):
        """Files' and Nautilus's own type, its first line copy (#5570): each picture the task's attachment"""
        shots = [self.home / f"shot {i}.png" for i in range(3)]
        for s in shots:
            s.write_bytes(PNG)
        uid = self.tasks("add", "--json", "--", "Look at them")["id"]
        listed = "\n".join("file://" + str(s).replace(" ", "%20") for s in shots)
        self.clipboard(x__special_gnome__copied__files="copy\n" + listed, text_uri__list="file:///nowhere.png\r\n",
                       text_plain="\n".join(map(str, shots)))
        got = self.tasks("paste", "--json", "--task", uid)["pasted"]
        self.assertEqual([(g["name"], g["image"]) for g in got], [(s.name, True) for s in shots])
        names = sorted(f["name"] for f in self.tasks("attachments", "--json", uid)["attachments"])
        self.assertEqual(names, [s.name for s in shots])

    def test_files_go_before_a_picture_of_one(self):
        """A file manager that offers a copied picture as image/png too: the file, with its own name"""
        shot = self.home / "kept name.png"
        shot.write_bytes(PNG)
        self.clipboard(image_png=b"\x89PNG other", text_uri__list="file://localhost" + str(shot).replace(" ", "%20"))
        got = self.tasks("paste", "--json", "--list", "x")["pasted"]
        self.assertEqual([g["name"] for g in got], ["kept name.png"])
        self.assertEqual(Path(got[0]["path"]).read_bytes(), PNG)

    def test_a_web_link_or_a_folder_leaves_the_picture(self):
        """A browser's copied picture with its address as a uri-list, or a folder copied: no file, so the picture"""
        (self.home / "folder").mkdir()
        self.clipboard(image_png=PNG, text_uri__list=f"https://example.com/a.png\r\nfile://{self.home}/folder\r\n")
        got = self.tasks("paste", "--json", "--list", "x")["pasted"]
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0]["name"].startswith("pasted-"))
        self.clipboard(text_uri__list=f"file://{self.home}/folder\r\n", text_plain=str(self.home / "folder"))
        self.assertEqual(self.tasks("paste", "--json", "--list", "x")["pasted"], [])

    def test_a_drop_takes_any_file_but_not_a_folder(self):
        shot, doc, folder = self.home / "a.webp", self.home / "a.pdf", self.home / "folder"
        shot.write_bytes(b"RIFF")
        doc.write_bytes(b"%PDF")
        folder.mkdir()
        uid = self.tasks("add", "--json", "--", "Read it")["id"]
        got = self.tasks("paste", "--json", "--task", uid, str(shot), str(doc), str(folder))["pasted"]
        self.assertEqual([(g["name"], g["image"]) for g in got], [("a.webp", True), ("a.pdf", False)])
        self.assertEqual(Path(got[1]["path"]).read_bytes(), b"%PDF")
        # A task's file becomes its attachment, a picture or not
        names = [f["name"] for f in self.tasks("attachments", "--json", uid)["attachments"]]
        self.assertEqual(sorted(names), ["a.pdf", "a.webp"])
        self.assertNotEqual(self.tasks("paste", "--json", "--list", "x", str(folder), ok=False).returncode, 0)

    def test_unpaste_takes_back_only_tasks_own(self):
        uid = self.tasks("add", "--json", "--", "Look at it")["id"]
        self.clipboard(image_png=PNG)
        att = self.tasks("paste", "--json", "--task", uid)["pasted"][0]["path"]
        own = self.tasks("paste", "--json", "--list", "x")["pasted"][0]["path"]
        mine = self.home / "keep.png"
        mine.write_bytes(PNG)
        p = self.tasks("unpaste", "--json", str(mine), ok=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertTrue(mine.exists())
        self.tasks("unpaste", "--json", att, own)
        self.assertFalse(Path(att).exists() or Path(own).exists())
        self.assertEqual(self.tasks("attachments", "--json", uid)["attachments"], [])
        # The attachment went to the trash, not away
        self.assertTrue(list((self.state / "trash").rglob("pasted-*.png")))


@unittest.skipUnless(shutil.which("node"), "needs node, to run the window's JavaScript")
class Message(unittest.TestCase):
    """kit/ClaudePasted.js: the pictures go as lines Claude reads, and your line in the thread shows them as thumbnails"""
    def js(self, expr):
        code = (HERE.parents[2] / "config/quickshell/kit/ClaudePasted.js").read_text().replace(".pragma library", "")
        p = subprocess.run(["node", "-e", code + f"\nprocess.stdout.write(JSON.stringify({expr}));"],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_the_words_and_pictures_go_and_come_back(self):
        files = '[{path: "/s/pasted/x/a b.png"}, {path: "/s/t.files/c.png"}]'
        sent = self.js(f'join("Look at these", {files})')
        self.assertEqual(sent, "Look at these\n\n[Image: /s/pasted/x/a b.png]\n\n[Image: /s/t.files/c.png]")
        back = self.js(f"split({json.dumps(sent)})")
        self.assertEqual(back["text"], "Look at these")
        self.assertEqual([f["name"] for f in back["files"]], ["a b.png", "c.png"])
        # Pictures alone, and words without any
        self.assertEqual(self.js(f'split(join("", {files}))')["text"], "")
        self.assertEqual(self.js('split("[Image: not a path] hi")'), {"text": "[Image: not a path] hi", "files": []})

    def test_another_file_goes_as_a_file_line(self):
        files = '[{path: "/s/t.files/a.pdf", image: false}, {path: "/s/t.files/b.png", image: true}, {path: "/s/c.jpg"}]'
        sent = self.js(f'join("Read this", {files})')
        self.assertEqual(sent, "Read this\n\n[File: /s/t.files/a.pdf]\n\n[Image: /s/t.files/b.png]\n\n[Image: /s/c.jpg]")
        back = self.js(f"split({json.dumps(sent)})")
        self.assertEqual(back["text"], "Read this")
        self.assertEqual([[f["name"], f["image"]] for f in back["files"]],
                         [["a.pdf", False], ["b.png", True], ["c.jpg", True]])


if __name__ == "__main__":
    unittest.main()
