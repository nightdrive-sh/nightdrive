#!/usr/bin/env python3
"""The Tasks view's requests on the computer (taskview.py, #3401): the JSON the page reads from Tasks' files, the
look that answers "same" while nothing changed, and add, edit and a picture attached (#4416) through the real `tasks` command on a throwaway
store; the demo's own changes (taskview_demo.py), which write the files as the iOS app does.

    .github/ci/check.py --test config/companion/lib/taskview_test.py
"""
import base64
import json
import os
import sys
import tempfile
import threading
import time
import subprocess
import unittest
from unittest import mock
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = tempfile.mkdtemp(prefix="taskview-test-")
# Tasks' folders before its library is imported: store.py reads them once
os.environ["NIGHTDRIVE_TASKS_DIR"] = os.path.join(TMP, "tasks")
os.environ["XDG_STATE_HOME"] = os.path.join(TMP, "state")
os.environ["XDG_CONFIG_HOME"] = os.path.join(TMP, "config")
sys.path.insert(0, str(HERE))
import taskruns  # noqa: E402
import taskview  # noqa: E402
import taskview_demo  # noqa: E402

TASKS_CMD = str(HERE.parents[2] / "plugins/tasks/bin/tasks")
PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000")   # a picture's first bytes will do
B64 = base64.b64encode(PNG).decode()


def write(path, *props, uid="u1"):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Test//EN", "BEGIN:VTODO", f"UID:{uid}",
             "DTSTAMP:20261201T080000Z", "CREATED:20261201T080000Z", *props, "END:VTODO", "END:VCALENDAR"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\r\n".join(lines) + "\r\n")


class Read(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(dir=TMP))
        (self.root / "home").mkdir()
        (self.root / "home/displayname").write_text("Home\n")
        write(self.root / "home/a.ics", "SUMMARY:Pay\\, now", "DUE;VALUE=DATE:20261203", "X-NIGHTDRIVE-NUMBER:12",
              "CATEGORIES:Errands,bug", "PRIORITY:1", "DESCRIPTION:Line one\\nline two", uid="a")
        write(self.root / "home/b.ics", "SUMMARY:Inside", "RELATED-TO;RELTYPE=PARENT:a", "STATUS:NEEDS-ACTION",
              "DUE:20261202T143000", uid="b")
        write(self.root / "home/c.ics", "SUMMARY:Old done", "RELATED-TO;RELTYPE=PARENT:a", "STATUS:COMPLETED",
              "COMPLETED:20261101T100000Z", uid="c")
        write(self.root / "home/d.ics", "SUMMARY:Done today", "STATUS:COMPLETED", "COMPLETED:20261202T080000Z",
              uid="d")
        (self.root / "home/broken.ics").write_text("not a task")
        self.files = taskview.Files(self.root)
        self.now = datetime(2026, 12, 2, 12, 0)

    def test_fields_as_the_page_reads_them(self):
        got = self.files.read(now=self.now)
        self.assertEqual(got["lists"], [{"id": "home", "name": "Home", "icon": "", "color": "", "pinned": 0,
                                          "place": 0, "archived": False}])
        self.assertEqual(got["today"], "2026-12-02")
        by = {t["uid"]: t for t in got["tasks"]}
        a = by["a"]
        self.assertEqual((a["title"], a["note"], a["due"], a["number"], a["kind"], a["priority"], a["list"]),
                         ("Pay, now", "Line one\nline two", "2026-12-03", 12, "bug", "high", "home"))
        self.assertEqual((a["rank"], by["b"]["rank"]), (0, 1))     # high first in its due group (#4896)
        self.assertEqual(a["inner"], {"open": 1, "done": 1})       # the old done one counts, though not sent
        self.assertEqual((by["b"]["parent"], by["b"]["due"], by["b"]["number"]), ("a", "2026-12-02T14:30", None))
        self.assertTrue(by["d"]["done"])                             # done within DONE_DAYS: still sent
        self.assertNotIn("c", by)                                    # done a month ago: not
        self.assertEqual(len(by), 3)                                 # the broken file is skipped

    def test_rank_where_a_move_put_it(self):
        """#4896: a low one the desktop moved among the high ones (X-NIGHTDRIVE-PLACED) ranks with them"""
        write(self.root / "home/l.ics", "SUMMARY:Low", "PRIORITY:9", uid="l")
        write(self.root / "home/p.ics", "SUMMARY:Placed", "PRIORITY:9", "X-NIGHTDRIVE-PLACED:high", uid="p")
        by = {t["uid"]: t for t in self.files.read(now=self.now)["tasks"]}
        self.assertEqual((by["l"]["rank"], by["p"]["rank"], by["p"]["priority"]), (2, 0, "low"))

    def test_done_with_an_open_one_inside_counts_open(self):
        """#4403: a done task with an open one deeper inside counts as open in its parent's count, as the page shows"""
        write(self.root / "home/m.ics", "SUMMARY:Mid", "RELATED-TO;RELTYPE=PARENT:d", "STATUS:COMPLETED",
              "COMPLETED:20261202T080000Z", uid="m")
        write(self.root / "home/n.ics", "SUMMARY:Side", "RELATED-TO;RELTYPE=PARENT:d", "STATUS:COMPLETED",
              "COMPLETED:20261202T080000Z", uid="n")
        write(self.root / "home/l.ics", "SUMMARY:Leaf", "RELATED-TO;RELTYPE=PARENT:m", "STATUS:NEEDS-ACTION", uid="l")
        by = {t["uid"]: t for t in self.files.read(now=self.now)["tasks"]}
        self.assertEqual(by["d"]["inner"], {"open": 1, "done": 1})
        self.assertEqual(by["m"]["inner"], {"open": 1, "done": 0})

    def test_needs_you_from_the_file(self):
        """What Needs you reads in a task's own file (#4198), so the app's copy has it too: a done one waits for nothing"""
        write(self.root / "home/e.ics", "SUMMARY:Asks", "X-NIGHTDRIVE-SESSION:s-1", "X-NIGHTDRIVE-WAITING:Which one?",
              "X-NIGHTDRIVE-WAITING-AT:20261202T090000Z", "X-NIGHTDRIVE-READY:20261202T100000Z",
              "X-NIGHTDRIVE-PLAN-ACCEPTED:20261201T090000Z", uid="e")
        write(self.root / "home/f.ics", "SUMMARY:Closed", "X-NIGHTDRIVE-WAITING:Stale", "STATUS:COMPLETED",
              "COMPLETED:20261202T080000Z", uid="f")
        plan = "X-NIGHTDRIVE-PLAN:20261202T081000Z"
        write(self.root / "home/p.ics", "SUMMARY:Planned", plan, uid="p")
        write(self.root / "home/q.ics", "SUMMARY:Asks of its plan", plan, "X-NIGHTDRIVE-WAITING:Which one?", uid="q")
        by = {t["uid"]: t for t in self.files.read(now=self.now)["tasks"]}
        self.assertEqual((by["p"]["plan_at"], by["q"]["plan_at"]), ("20261202T081000Z",) * 2, "why it waits doesn't hide it (#6233)")
        e = by["e"]
        self.assertEqual((e["session"], e["waiting"], e["waiting_at"], e["ready_at"], e["plan_at"], e["accepted"]),
                         ("s-1", "Which one?", "20261202T090000Z", "20261202T100000Z", "", True))
        self.assertEqual((by["f"]["waiting"], by["a"]["session"], by["a"]["accepted"]), ("", "", False))

    def test_a_lists_look(self):
        for name, text in (("icon", "rocket\n"), ("color", "#C071EBFF\n"), ("pinned", "2\n"), ("place", "3\n"),
                           ("archived", "2026-12-01\n")):
            (self.root / "home" / name).write_text(text)
        self.assertEqual(self.files.read(now=self.now)["lists"],
                         [{"id": "home", "name": "Home", "icon": "rocket", "color": "#c071eb", "pinned": 2, "place": 3,
                           "archived": True}])
        (self.root / "home/icon").write_text("<b>x</b>")
        self.assertEqual(self.files.read(now=self.now)["lists"][0]["icon"], "")

    def test_done_of_numbers(self):
        """However long ago it was done; a number no task has, and what is no number, are left out (#6369)"""
        write(self.root / "home/e.ics", "SUMMARY:Long ago", "STATUS:COMPLETED", "COMPLETED:20250101T100000Z",
              "X-NIGHTDRIVE-NUMBER:3900", uid="e")
        self.assertEqual(self.files.done_of(["12", "3900", "99", "x", "", "²"]), {"12": False, "3900": True})

    def test_same_until_a_file_changes(self):
        first = self.files.read(now=self.now)
        self.assertEqual(self.files.read(first["version"]), {"version": first["version"], "same": True})
        time.sleep(0.01)
        write(self.root / "home/b.ics", "SUMMARY:Inside, renamed", "RELATED-TO;RELTYPE=PARENT:a", uid="b")
        again = self.files.read(first["version"], now=self.now)
        self.assertNotIn("same", again)
        self.assertIn("Inside, renamed", [t["title"] for t in again["tasks"]])

    def test_two_reads_at_once(self):
        # /api/tasks and /api/tasks/live read at once: both deleted a gone file's key, and one raised KeyError (#4779).
        # The second waits for the first, whose drop of what went can't be paused here to show the race itself
        self.files.read(now=self.now)
        self.files.parsed["/gone.ics"] = ((0, 0), None)
        time.sleep(0.01)
        write(self.root / "home/b.ics", "SUMMARY:Changed", uid="b")
        inside, go, errors = threading.Event(), threading.Event(), []
        real, calls = taskview.task_json, []

        def slow(*a):
            calls.append(1)
            if len(calls) == 1:     # the first read waits here, after its look and before it drops what went
                inside.set()
                go.wait(5)
            return real(*a)

        def read():
            try:
                self.files.read(now=self.now)
            except Exception as e:
                errors.append(e)
        with mock.patch.object(taskview, "task_json", slow):
            first = threading.Thread(target=read)
            first.start()
            self.assertTrue(inside.wait(5))
            second = threading.Thread(target=read)
            second.start()
            time.sleep(0.2)
            self.assertTrue(second.is_alive())
            go.set()
            first.join(5)
            second.join(5)
        self.assertEqual(errors, [])
        self.assertNotIn("/gone.ics", self.files.parsed)

    def test_due_fields(self):
        self.assertEqual(taskview.due_fields("2026-12-04"), {"day": "2026-12-04", "time": ""})
        self.assertEqual(taskview.due_fields("2026-12-04T09:30"), {"day": "2026-12-04", "time": "09:30"})
        self.assertEqual(taskview.due_fields(None), {"day": "", "time": ""})
        with self.assertRaises(ValueError):
            taskview.due_fields("tomorrow; rm -rf")


def merges(case, view, uid):
    """A note written from an old copy (#4778): an addition made meanwhile stays, the same line changed on both sides
    writes nothing, the title sent with it neither"""
    base = "- [ ] one\n- [ ] two"
    view.edit({"uid": uid, "note": base + "\n\nlog"})
    got = view.edit({"uid": uid, "note": "- [ ] one\n- [x] two", "note_base": base})["task"]
    case.assertEqual(got["note"], "- [ ] one\n- [x] two\n\nlog")
    with case.assertRaises(taskview.Conflict) as c:
        view.edit({"uid": uid, "title": "Lost", "note": "- [ ] one\n- [ ] three", "note_base": base})
    case.assertEqual((c.exception.note, c.exception.merged),
                     ("- [ ] one\n- [x] two\n\nlog", "- [ ] one\n- [ ] three\n- [x] two\n\nlog"))
    case.assertEqual((view.one(uid)["title"], view.one(uid)["note"]), ("Note", "- [ ] one\n- [x] two\n\nlog"))


class Demo(unittest.TestCase):
    def test_add_edit_done_with_the_tasks_inside(self):
        demo = taskview_demo.Demo(today=date(2026, 12, 2))
        new = demo.add({"title": "Buy coffee beans", "list": "home", "due": "2026-12-04T09:30", "kind": "idea"})["task"]
        self.assertEqual((new["number"], new["due"], new["kind"], new["list"]), (None, "2026-12-04T09:30", "idea", "home"))
        got = demo.edit({"uid": new["uid"], "title": "Buy beans", "due": None, "note": "Dark roast"})["task"]
        self.assertEqual((got["title"], got["due"], got["note"]), ("Buy beans", None, "Dark roast"))
        demo.edit({"uid": "demo-effort", "done": True})
        by = {t["uid"]: t for t in demo.read()["tasks"]}
        self.assertTrue(by["demo-effort"]["done"])
        self.assertTrue(all(t["done"] for t in by.values() if t["parent"] == "demo-effort"))
        with self.assertRaises(ValueError):
            demo.add({"title": " "})
        with self.assertRaises(ValueError):
            demo.edit({"uid": "../x"})

    def test_a_note_keeps_what_came_meanwhile(self):
        demo = taskview_demo.Demo(today=date(2026, 12, 2))
        merges(self, demo, demo.add({"title": "Note", "list": "home"})["task"]["uid"])

    def test_a_step_ticked(self):
        demo = taskview_demo.Demo(today=date(2026, 12, 2))
        t = next(t for t in demo.read()["tasks"] if t["steps"])
        key = {"text": t["steps"][0]["text"], "cmd": t["steps"][0]["cmd"], "at": 0}
        self.assertTrue(demo.step({"uid": t["uid"], "step": key, "on": True})["task"]["steps"][0]["done"])
        self.assertFalse(demo.step({"uid": t["uid"], "step": key, "on": False})["task"]["steps"][0]["done"])

    def test_a_picture_into_the_tasks_files_folder(self):
        demo = taskview_demo.Demo(today=date(2026, 12, 2))
        new = demo.add({"title": "With a picture", "list": "home"})["task"]
        got = demo.attach({"uid": new["uid"], "name": "image.png", "data": B64})
        again = demo.attach({"uid": new["uid"], "name": "image.png", "data": B64})
        self.assertEqual((got["task"]["uid"], got["name"], again["name"]), (new["uid"], "image.png", "image 2.png"))
        folder = demo.root / "home" / f"{new['uid']}.files"
        self.assertEqual((folder / "image.png").read_bytes(), PNG)


class Picture(unittest.TestCase):
    """What the page's picture may be: a picture's name, base64, not too big"""

    def test_name_and_bytes(self):
        self.assertEqual(taskview.picture({"name": "../.Shot.PNG", "data": B64}), ("Shot.PNG", PNG))

    def test_refused(self):
        for body in ({"name": "notes.txt", "data": B64}, {"name": "a.png"}, {"name": "a.png", "data": "not base64!"},
                     {"name": "a.png", "data": "A" * (taskview.PICTURE_MAX * 2)}):
            with self.assertRaises(ValueError):
                taskview.picture(body)


@unittest.skipUnless(os.access(TASKS_CMD, os.X_OK), "no tasks command")
class Computer(unittest.TestCase):
    """Through the real `tasks` command, on the throwaway store set above"""

    def setUp(self):
        self.old = taskruns.TASKS
        taskruns.TASKS = TASKS_CMD

    def tearDown(self):
        taskruns.TASKS = self.old

    def test_add_gets_a_number_and_edit_and_done_go_through(self):
        view = taskview.Computer()
        got = view.add({"title": "--not an option", "list": "Home", "due": "2026-12-24", "kind": "bug"})["task"]
        self.assertEqual((got["title"], got["due"], got["kind"]), ("--not an option", "2026-12-24", "bug"))
        self.assertIsInstance(got["number"], int)                    # the computer numbers its own at once
        inner = view.add({"title": "Inside", "parent": got["uid"]})["task"]
        self.assertEqual((inner["parent"], inner["list"]), (got["uid"], got["list"]))
        got = view.edit({"uid": got["uid"], "title": "Renamed", "due": "2026-12-25T10:00", "note": "N"})["task"]
        self.assertEqual((got["title"], got["due"], got["note"]), ("Renamed", "2026-12-25T10:00", "N"))
        got = view.edit({"uid": got["uid"], "due": ""})["task"]
        self.assertIsNone(got["due"])
        got = view.edit({"uid": got["uid"], "done": True})["task"]
        self.assertTrue(got["done"])
        self.assertTrue(view.one(inner["uid"])["done"])             # with the tasks inside, as the page asked
        self.assertFalse(view.edit({"uid": got["uid"], "done": False})["task"]["done"])
        moved = view.edit({"uid": got["uid"], "due": "2026-12-26"})
        taskruns.undo_added(moved["undo"])          # the Today view's Undo (#6026)
        self.assertEqual((moved["task"]["due"], view.one(got["uid"])["due"]), ("2026-12-26", None))
        with self.assertRaises(ValueError):
            view.edit({"uid": got["uid"], "title": ""})

    def test_a_note_keeps_what_came_meanwhile(self):
        view = taskview.Computer()
        merges(self, view, view.add({"title": "Note", "list": "Home"})["task"]["uid"])

    def test_a_picture_through_tasks_attach(self):
        view = taskview.Computer()
        got = view.add({"title": "Picture", "list": "Home"})["task"]
        self.assertEqual(view.attach({"uid": got["uid"], "name": "image.png", "data": B64})["name"], "image.png")
        self.assertEqual(view.attach({"uid": got["uid"], "name": "image.png", "data": B64})["name"], "image 2.png")
        files = sorted(Path(TMP, "tasks").glob("*/*.files/*"))
        self.assertEqual([f.name for f in files], ["image 2.png", "image.png"])
        self.assertEqual(files[0].read_bytes(), PNG)
        with self.assertRaises(ValueError):
            view.attach({"uid": "no-such-task", "name": "image.png", "data": B64})

    def test_done_with_steps_of_the_users_own(self):
        """A step not ticked refuses a plain Done; the page asked, so steps_done ticks it with the Done (#4205)"""
        view = taskview.Computer()
        got = view.add({"title": "With a step", "list": "Home"})["task"]
        subprocess.run([TASKS_CMD, "edit", got["uid"], "--step", "Update the Hub", "--cmd", "nightdrive hub update"],
                       check=True, capture_output=True)
        got = view.one(got["uid"])
        self.assertEqual([{k: v for k, v in st.items() if k != "id"} for st in got["steps"]],   # each has an id (#4488)
                         [{"text": "Update the Hub", "cmd": "nightdrive hub update", "done": "",
                           "icon": "terminal"}])     # its sort's, set when added (#4518)
        with self.assertRaises(ValueError):
            view.edit({"uid": got["uid"], "done": True})
        got = view.edit({"uid": got["uid"], "done": True, "steps_done": True})["task"]
        self.assertTrue(got["done"])

    def test_a_step_ticked_and_opened_again(self):
        """The page's tick (#6032) is the desktop's: `tasks step`, by the step's id, and its undo; its command isn't run"""
        view = taskview.Computer()
        uid = view.add({"title": "Two steps", "list": "Home"})["task"]["uid"]
        ran = Path(TMP, "ran")
        for text, cmd in (("Restart", f"touch {ran}"), ("Look at it", "")):
            subprocess.run([TASKS_CMD, "edit", uid, "--step", text, "--cmd", cmd], check=True, capture_output=True)
        first, second = view.one(uid)["steps"]
        got = view.step({"uid": uid, "step": {**first, "at": 0}, "on": True})
        self.assertEqual([bool(s["done"]) for s in got["task"]["steps"]], [True, False])
        self.assertFalse(ran.exists())
        shown = json.loads(subprocess.run([TASKS_CMD, "show", "--json", uid], check=True, capture_output=True).stdout)
        self.assertEqual([bool(s["done"]) for s in shown["steps"]], [True, False])      # what the desktop's page reads
        self.assertEqual(len(got["undo"]), 1)
        # Opened again on the desktop: the page reads it so; and from the page
        subprocess.run([TASKS_CMD, "step", "--untick", "1", uid], check=True, capture_output=True)
        self.assertFalse(view.one(uid)["steps"][0]["done"])
        view.step({"uid": uid, "step": {"id": second["id"], "text": "", "at": 0}, "on": True})
        got = view.step({"uid": uid, "step": {"id": second["id"]}, "on": False})["task"]
        self.assertEqual([s["done"] for s in got["steps"]], ["", ""])
        # The app's copy has no ids: by its words, though the one before it was removed meanwhile
        subprocess.run([TASKS_CMD, "step", "--remove", "1", uid], check=True, capture_output=True)
        got = view.step({"uid": uid, "step": {"text": "Look at it", "cmd": "", "at": 1}, "on": True})["task"]
        self.assertTrue(got["steps"][0]["done"])
        for bad in ({"step": {"id": first["id"]}, "on": True}, {"step": {"text": "Restart", "at": 0}, "on": True},
                    {"step": {"id": second["id"]}}, {"step": 1, "on": True}):
            with self.assertRaises(ValueError):
                view.step({"uid": uid, **bad})


class StepOf(unittest.TestCase):
    """Which step the page means (taskview.step_of): `tasks step`'s name of it"""

    def test_by_id_place_or_words(self):
        every = [{"text": "Run", "cmd": "a"}, {"text": "Run", "cmd": "b"}, {"text": "Run", "cmd": "b", "id": "s1"}]
        name = lambda **step: taskview.step_of({"step": step, "on": True}, every)
        self.assertEqual(name(id="s1", at=0), "s1")
        self.assertEqual(name(text="Run", cmd="a", at=2), "1")       # one from before ids: by its place, from 1
        self.assertEqual((name(text="Run", cmd="b", at=1), name(text="Run", cmd="b", at=2)), ("2", "s1"))
        for unknown in ({"text": "Run", "cmd": "b", "at": 0}, {"text": "Gone", "at": 0}, {"id": "s2", "text": "Run", "cmd": "a", "at": 0}):
            with self.assertRaises(ValueError):
                name(**unknown)


if __name__ == "__main__":
    unittest.main()
