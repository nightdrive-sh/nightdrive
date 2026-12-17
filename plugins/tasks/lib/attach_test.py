#!/usr/bin/env python3
"""A task's attachments (#3894): copied in beside the task, a taken name kept, and with the task wherever it goes:
another list and back by an undo, the trash and back, a list removed and its undo. `.github/ci/check.py --test
plugins/tasks/lib/attach_test.py`."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Attach(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.data = self.home / "tasks"
        self.trash = self.home / "state/nightdrive/tasks/trash"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_"))}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.data),
                        XDG_STATE_HOME=str(self.home / "state"), NIGHTDRIVE_TASKS_NO_SIGNALS="1")
        self.shot = self.home / "shot.png"
        self.shot.write_bytes(b"\x89PNG one")

    def tearDown(self):
        self.tmp.cleanup()

    def tasks(self, *argv, ok=True):
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                           env=self.env, timeout=30)
        if ok:
            self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout) if ok and "--json" in argv else p

    def names(self, uid):
        return [f["name"] for f in self.tasks("attachments", "--json", uid)["attachments"]]

    def test_attach_copies_and_keeps_a_taken_name(self):
        uid = self.tasks("add", "--json", "--", "Look at it")["id"]
        out = self.tasks("attach", "--json", uid, str(self.shot))
        self.assertEqual(out["attached"], ["shot.png"])
        self.shot.write_bytes(b"\x89PNG two")
        self.tasks("attach", "--json", uid, str(self.shot))
        files = self.tasks("attachments", "--json", uid)["attachments"]
        self.assertEqual([f["name"] for f in files], ["shot 2.png", "shot.png"])
        self.assertTrue(all(f["image"] for f in files))
        self.assertEqual(Path(files[1]["path"]).read_bytes(), b"\x89PNG one")     # a copy: /tmp can go
        # tasks show gives them too, and the task is still one task (the folder isn't one)
        self.assertEqual(len(self.tasks("show", "--json", uid)["attachments"]), 2)
        rows = self.tasks("list", "--json", "--view", "all")["tasks"]
        self.assertEqual(len(rows), 1)
        # Its row counts them (#4769): the window reads them again only when the count changes
        self.assertEqual(rows[0]["attached"], 2)
        other = self.tasks("add", "--json", "--", "Nothing here")["id"]
        rows = {r["id"]: r for r in self.tasks("list", "--json", "--view", "all")["tasks"]}
        self.assertEqual(rows[other]["attached"], 0)
        # A rename keeps the count but not the signature; a folder that can't be read fails no read of the lists
        sig = rows[uid]["attached_sig"]
        d = next((self.data / "tasks").glob("*.files"))
        os.utime(d, ns=(0, 0))
        (d / "shot.png").rename(d / "renamed.png")
        rows = {r["id"]: r for r in self.tasks("list", "--json", "--view", "all")["tasks"]}
        self.assertEqual(rows[uid]["attached"], 2)
        self.assertNotEqual(rows[uid]["attached_sig"], sig)
        if os.geteuid() != 0:          # root reads it all the same
            d.chmod(0)
            try:
                rows = {r["id"]: r for r in self.tasks("list", "--json", "--view", "all")["tasks"]}
                self.assertEqual(rows[uid]["attached"], 0)
            finally:
                d.chmod(0o755)

    def test_a_missing_file_attaches_nothing(self):
        uid = self.tasks("add", "--json", "--", "Look")["id"]
        p = self.tasks("attach", uid, str(self.shot), str(self.home / "gone.png"), ok=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(self.names(uid), [])

    def test_detach_to_the_trash(self):
        uid = self.tasks("add", "--json", "--", "Look")["id"]
        self.tasks("attach", "--json", uid, str(self.shot))
        self.tasks("detach", "--json", uid, "shot.png")
        self.assertEqual(self.names(uid), [])
        self.assertFalse(any(p.suffix == ".files" for p in (self.data / "tasks").iterdir()))   # no empty folder
        self.assertEqual(len(list(self.trash.glob("*/*.files/shot.png"))), 1)
        self.assertNotEqual(self.tasks("detach", uid, "../x", ok=False).returncode, 0)

    def test_follows_the_task_to_another_list_and_back(self):
        uid = self.tasks("add", "--json", "--", "Look")["id"]
        self.tasks("attach", "--json", uid, str(self.shot))
        moved = self.tasks("edit", "--json", "--list", "Other", uid)
        self.assertEqual(self.names(uid), ["shot.png"])
        self.assertTrue((self.data / "other").is_dir())
        self.tasks("restore", "--json", moved["undo"])
        self.assertEqual(self.names(uid), ["shot.png"])
        self.assertEqual(self.tasks("show", "--json", uid)["list"], "Tasks")

    def test_trash_and_back(self):
        uid = self.tasks("add", "--json", "--", "Look")["id"]
        self.tasks("attach", "--json", uid, str(self.shot))
        gone = self.tasks("trash", "--json", uid)
        self.assertEqual(len(list(self.trash.glob("*/*.files/shot.png"))), 1)
        self.tasks("restore", "--json", gone["undo"])
        self.assertEqual(self.names(uid), ["shot.png"])

    def test_a_list_removed_with_its_attachments_and_put_back(self):
        uid = self.tasks("add", "--json", "--list", "Trip", "--", "Look")["id"]
        self.tasks("attach", "--json", uid, str(self.shot))
        out = self.tasks("list-remove", "--json", "--with-tasks", "Trip")
        self.assertFalse((self.data / "trip").exists())
        self.tasks("restore", "--json", out["undo"])
        self.assertEqual(self.names(uid), ["shot.png"])

class CleanName(unittest.TestCase):
    def test_a_long_extension_never_leaves_a_hidden_name(self):
        # "a.bbb…" over the limit: cut from the extension, not down to it, which starts with a dot (#4709)
        sys.path.insert(0, str(HERE))
        import attach
        for name in ("a." + "b" * 300, "ab." + "b" * 300, "x" * 300 + ".txt"):
            got = attach.clean_name(name)
            self.assertFalse(got.startswith("."), got)
            self.assertLessEqual(len(got.encode()), 200)
        self.assertTrue(attach.clean_name("x" * 300 + ".txt").endswith(".txt"))


if __name__ == "__main__":
    unittest.main()
