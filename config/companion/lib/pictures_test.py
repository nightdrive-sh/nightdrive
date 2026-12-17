"""A message's pictures from the page (pictures.py, #4793): where each is kept (a task's attachments, a project
manager's pasted folder through `tasks paste`, Companion's own folder for a terminal's session and Ask Claude), what a
picture may be, the run's message keeping its pictures' lines, and only Companion's own pictures going to Ask Claude.
`tasks` is a stand-in script that writes down its arguments; the folders are throwaway ones.

    .github/ci/check.py --test config/companion/lib/pictures_test.py
"""
import base64
import json
import os
import shutil
import stat
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import control  # noqa: E402
import pictures  # noqa: E402
import taskruns  # noqa: E402

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 32).decode()
SID = "0f8fbd8e-0000-4000-8000-000000000001"


class Sessions:
    """sessions.Sessions as pictures.py asks it: a task's run, a project manager's, a terminal's session"""
    RUNS = {"run-task": {"id": SID, "task": 4793}, "run-pm": {"id": SID, "project": "Nightdrive"}}

    def window(self, addr):
        if addr == "gone":
            raise ValueError("No such session (it may have ended)")
        return addr

    def run(self, addr):
        row = self.RUNS.get(addr)
        return taskruns.Run(row) if row else None


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.log = os.path.join(self.dir, "args")
        self.tasks = os.path.join(self.dir, "tasks")
        # `tasks paste` as Tasks answers it: the file's copy in its place, here beside the log
        with open(self.tasks, "w") as f:
            f.write(f'#!/bin/sh\nprintf "%s\\n" "$@" >> {self.log}\n'
                    'for last; do :; done\n'
                    f'echo "{{\\"pasted\\": [{{\\"name\\": \\"$(basename "$last")\\", '
                    f'\\"path\\": \\"/kept/$(basename "$last")\\", \\"image\\": true}}]}}"\n')
        os.chmod(self.tasks, 0o755)
        self.folder = os.path.join(self.dir, "pictures")
        self.pics = pictures.Pictures(Sessions(), self.folder, tasks=self.tasks)

    def args(self):
        try:
            with open(self.log) as f:
                return f.read().split("\n")[:-1]
        except FileNotFoundError:
            return []


class Where(Base):
    def test_a_task_and_its_run_keep_it_as_its_attachment(self):
        for to in ("task:4793", "session:run-task"):
            os.path.exists(self.log) and os.remove(self.log)
            got = self.pics.keep({"to": to, "name": "IMG_1234.jpg", "data": PNG})
            self.assertEqual(got, {"name": "IMG_1234.jpg", "path": "/kept/IMG_1234.jpg", "image": True})
            self.assertEqual(self.args()[:5], ["paste", "--json", "--task", "4793", "--"])
            self.assertEqual(os.path.basename(self.args()[5]), "IMG_1234.jpg")

    def test_a_project_manager_keeps_it_in_its_projects_folder(self):
        self.pics.keep({"to": "session:run-pm", "name": "a.png", "data": PNG})
        self.assertEqual(self.args()[:5], ["paste", "--json", "--list", "Nightdrive", "--"])

    def test_a_project_managers_page_keeps_it_in_its_projects_folder(self):
        self.pics.keep({"to": "pm:nightdrive", "name": "a.png", "data": PNG})      # its page in the Tasks view (#4982)
        self.assertEqual(self.args()[:5], ["paste", "--json", "--list", "nightdrive", "--"])

    def test_a_terminal_and_ask_claude_keep_it_here_alone(self):
        a = self.pics.keep({"to": "session:0x55aa", "name": "a.png", "data": PNG})
        b = self.pics.keep({"to": "ask", "name": "a.png", "data": PNG})
        self.assertEqual((a["name"], b["name"]), ("a.png", "a 2.png"))
        self.assertEqual(self.args(), [])
        with open(b["path"], "rb") as f:
            self.assertEqual(f.read(), base64.b64decode(PNG))
        self.assertEqual(stat.S_IMODE(os.stat(self.folder).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(b["path"]).st_mode), 0o600)

    def test_no_tasks_keeps_a_tasks_picture_here(self):
        self.pics.tasks = ""
        got = self.pics.keep({"to": "task:4793", "name": "a.png", "data": PNG})
        self.assertEqual(os.path.dirname(got["path"]), self.folder)

    def test_refused(self):
        for body in ({"to": "task:12x", "name": "a.png", "data": PNG}, {"to": "session:gone", "name": "a.png", "data": PNG},
                     {"to": "pm:-h", "name": "a.png", "data": PNG}, {"to": "pm:../x", "name": "a.png", "data": PNG},
                     {"to": "elsewhere", "name": "a.png", "data": PNG}, {"to": "ask", "name": "a.pdf", "data": PNG},
                     {"to": "ask", "name": ".png", "data": PNG}, {"to": "ask", "name": "a.png", "data": "not base64!"},
                     {"to": "ask", "name": "a.png", "data": ""}, {"to": "ask", "name": "a.png"}, None,
                     {"to": "ask", "name": "a.png", "data": "A" * (pictures.PICTURE_MAX * 4 // 3 + 8)}):
            with self.assertRaises(ValueError, msg=body):
                self.pics.keep(body)
        self.assertEqual(self.args(), [])

    def test_a_name_kept_clean(self):
        got = self.pics.keep({"to": "ask", "name": "../../.x \x07evil.png", "data": PNG})
        self.assertEqual(got["name"], "x evil.png")
        # a bracket would end the message's "[Image: path]" early
        self.assertEqual(self.pics.keep({"to": "ask", "name": "shot [2].png", "data": PNG})["name"], "shot (2).png")
        self.assertEqual(os.path.dirname(got["path"]), self.folder)
        self.assertNotIn("/", got["name"])
        self.assertFalse(got["name"].startswith("."))

    def test_old_ones_go(self):
        old = self.pics.keep({"to": "ask", "name": "old.png", "data": PNG})["path"]
        then = time.time() - (pictures.KEEP_DAYS + 1) * 86400
        os.utime(old, (then, then))
        self.pics.keep({"to": "ask", "name": "new.png", "data": PNG})
        self.assertFalse(os.path.exists(old))


class Own(Base):
    def test_only_its_own_pictures(self):
        mine = self.pics.keep({"to": "ask", "name": "a.png", "data": PNG})["path"]
        self.assertEqual(self.pics.own(mine), os.path.realpath(mine))
        other = os.path.join(self.dir, "other.png")
        open(other, "wb").close()
        os.symlink(other, os.path.join(self.folder, "link.png"))
        for path in (other, os.path.join(self.folder, "link.png"), os.path.join(self.folder, "gone.png"),
                     self.folder, os.path.join(self.folder, "..", "other.png"), "", None):
            with self.assertRaises(ValueError, msg=path):
                self.pics.own(path)
        self.pics.drop(other)
        self.assertTrue(os.path.exists(other))
        self.pics.drop(mine)
        self.assertFalse(os.path.exists(mine))


class Marks(unittest.TestCase):
    def test_a_runs_message_keeps_its_pictures_lines(self):
        text = "Look at\nthis one\n\n[Image: /k/a b.png]\n\n[Image: /k/c.jpg]"
        self.assertEqual(pictures.with_marks(text, control.clean), "Look at this one\n\n[Image: /k/a b.png]\n\n[Image: /k/c.jpg]")
        self.assertEqual(pictures.with_marks("[Image: /k/a.png]", control.clean), "[Image: /k/a.png]")
        self.assertEqual(pictures.with_marks("plain\nwords", control.clean), "plain words")
        self.assertEqual(pictures.with_marks("see [Image: /k/a\x00b.png]", control.clean), "see\n\n[Image: /k/ab.png]")


if __name__ == "__main__":
    unittest.main()
