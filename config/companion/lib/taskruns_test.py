"""Tasks' runs as Companion's tiles (taskruns.py, #3919): a row of Tasks' becomes a tile with its task's number and
title, what it asks becomes a permission or a question, and what the page does goes to the `tasks` command.

    .github/ci/check.py --test config/companion/lib/taskruns_test.py
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402  (at the top: imported inside a test, its ask module came half-initialised)
import sessions  # noqa: E402
import taskruns  # noqa: E402

SID = "4f7494ba-9457-4a73-ae00-3286cbd212a9"
QUESTION = {"id": "22ba95276a81", "tool": "AskUserQuestion", "at": 1, "input": {"questions": [
    {"question": "Land it?", "header": "Land", "multiSelect": False,
     "options": [{"label": "Land", "description": "into dev"}, {"label": "Try", "description": ""}]},
    {"question": "Tell the PM?", "header": "PM", "options": [{"label": "Yes"}]}]}}
EDIT = {"id": "a1b2c3d4e5f6", "tool": "Edit", "at": 1,
        "input": {"file_path": os.path.expanduser("~/x.py"), "old_string": "a", "new_string": "b"}}


def row(**more):
    return {"address": "", "id": SID, "dir": "/w/dotfiles-3929", "started": 10, "name": "#3929 Tasks: kysymyskortin",
            "status": "busy", "task": 3929, "project": "", "title": "Tasks: kysymyskortin vastaus", "list": "Nightdrive",
            "transcript": "", "last": "", **more}


class TileTest(unittest.TestCase):
    def test_a_windows_session_is_no_run(self):
        self.assertIsNone(taskruns.run_of(row(address="0xa1")))
        self.assertIsNone(taskruns.run_of(row(task=0)))             # neither a task nor a project
        self.assertIsNone(taskruns.run_of(row(id="../x")))

    def test_number_and_title(self):
        state, name, project, perm, q = taskruns.tile(row())
        self.assertEqual((state, name, project, perm, q), ("working", "#3929 Tasks: kysymyskortin vastaus",
                                                           "Nightdrive", None, None))
        # an older Tasks without title: its row's name
        self.assertEqual(taskruns.tile(row(title=""))[1], "#3929 Tasks: kysymyskortin")
        self.assertEqual(taskruns.tile(row(status="idle"))[0], "waiting")

    def test_a_question(self):
        state, _, _, perm, q = taskruns.tile(row(status="waiting", ask=QUESTION))
        self.assertEqual((state, perm), ("waiting", None))
        self.assertEqual(q["request"], "22ba95276a81")
        self.assertEqual([x["header"] for x in q["questions"]], ["Land", "PM"])
        self.assertEqual(q["questions"][0]["options"][0], {"label": "Land", "description": "into dev"})

    def test_a_permission_is_reviewed_unless_a_short_command(self):
        state, _, _, perm, _ = taskruns.tile(row(status="waiting", ask=EDIT))
        self.assertEqual(state, "permission")
        self.assertEqual(perm, {"tool": "Edit", "what": "~/x.py", "request": "a1b2c3d4e5f6", "allow": True,
                                "review": True})
        bash = {"id": "b1", "tool": "Bash", "input": {"command": "git status", "description": "Status"}}
        self.assertFalse(taskruns.permission_of(bash)["review"])
        long = dict(bash, input={"command": "x" * 500})
        self.assertTrue(taskruns.permission_of(long)["review"])
        # too long for the row to carry: Deny alone
        big = {"id": "b2", "tool": "Write", "input": {}, "big": True}
        self.assertEqual((taskruns.permission_of(big)["allow"], taskruns.permission_of(big)["review"]), (False, False))
        whole = {"id": "b3", "tool": "Write", "input": {"content": "x" * (taskruns.MAX_INPUT + 1)}}
        self.assertFalse(taskruns.permission_of(whole)["allow"])

    def test_allow_for_this_session_where_the_ask_names_it(self):
        """Tasks' ask carries what Allow for this session would allow (#4956): the permission says it, cut and with
        nothing hidden in it, and only where Allow is offered (#4980)"""
        bash = {"id": "b1", "tool": "Bash", "input": {"command": "tasks edit 4980 --note-append x"},
                "session": "Bash: ~/.local/bin/tasks edit …"}
        self.assertEqual(taskruns.permission_of(bash)["session"], "Bash: ~/.local/bin/tasks edit …")
        self.assertNotIn("session", taskruns.permission_of(dict(bash, session="")))
        self.assertNotIn("session", taskruns.permission_of(dict(bash, input={}, big=True)))
        hidden = taskruns.permission_of(dict(bash, session="Bash: rm\u202e x"))["session"]
        self.assertEqual(hidden, "Bash: rm⟨U+202E⟩ x")
        self.assertEqual(taskruns.permission_of(dict(bash, session="Bash: a\u2028b  c"))["session"], "Bash: a⟨U+2028⟩b c")
        long = taskruns.permission_of(dict(bash, session="Bash: " + "y" * 500))["session"]
        self.assertEqual((len(long), long[-1]), (taskruns.SHOWN, "…"))

    def test_review_fields_only_for_that_request(self):
        self.assertEqual([f["key"] for f in taskruns.fields(EDIT, "a1b2c3d4e5f6")], ["file_path", "old_string",
                                                                                      "new_string"])
        self.assertIsNone(taskruns.fields(EDIT, "another"))


class CommandTest(unittest.TestCase):
    def calls(self, fn, *args, out="{}"):
        got = []

        def run(argv, **kw):
            got.append(argv)
            return mock.Mock(returncode=0, stdout=out, stderr="")
        with mock.patch.object(taskruns, "TASKS", "/bin/tasks"), mock.patch.object(taskruns.subprocess, "run", run):
            fn(*args)
        return got

    def test_task_and_pm(self):
        task, pm = taskruns.Run(row()), taskruns.Run(row(task=0, project="Nightdrive"))
        self.assertEqual(self.calls(taskruns.say, task, "-n hello"),
                         [["/bin/tasks", "say", "--json", "3929", "--", "-n hello"]])
        self.assertEqual(self.calls(taskruns.say, pm, "hi"),
                         [["/bin/tasks", "pm", "say", "--json", "Nightdrive", "--", "hi"]])
        self.assertEqual(self.calls(taskruns.stop, task), [["/bin/tasks", "stop", "--json", "3929"]])
        self.assertEqual(self.calls(taskruns.permit, task, True, "22ba95276a81", ["Land", "-x"]),
                         [["/bin/tasks", "permit", "--json", "--request=22ba95276a81", "--answer=Land", "--answer=-x", "3929",
                           "allow"]])
        self.assertEqual(self.calls(taskruns.permit, pm, False, "a1b2c3d4e5f6"),
                         [["/bin/tasks", "pm", "permit", "--json", "--request=a1b2c3d4e5f6", "Nightdrive", "deny"]])
        self.assertEqual(self.calls(taskruns.permit, task, taskruns.SESSION, "a1b2c3d4e5f6"),
                         [["/bin/tasks", "permit", "--json", "--request=a1b2c3d4e5f6", "3929", "session"]])
        self.assertEqual(self.calls(taskruns.permit, pm, taskruns.SESSION, "a1b2c3d4e5f6"),
                         [["/bin/tasks", "pm", "permit", "--json", "--request=a1b2c3d4e5f6", "Nightdrive", "session"]])
        for none in (None, "", "a b"):              # an answer that names no request answers nothing
            with self.assertRaises(ValueError):
                self.calls(taskruns.permit, task, True, none)
        with self.assertRaises(ValueError):
            self.calls(taskruns.say, task, "  ")

    def test_an_answer_names_the_request_shown(self):
        """Allow, Deny and a question's answers reach Tasks with the id the page showed (#4777)"""
        s, addr = sessions.Sessions(), "run-" + SID
        s.runs[addr] = taskruns.Run(row())
        self.assertEqual(self.calls(s.answer, addr, "allow", EDIT["id"]),
                         [["/bin/tasks", "permit", "--json", "--request=a1b2c3d4e5f6", "3929", "allow"]])
        self.assertEqual(self.calls(s.answer, addr, "session", EDIT["id"]),
                         [["/bin/tasks", "permit", "--json", "--request=a1b2c3d4e5f6", "3929", "session"]])
        with mock.patch.object(taskruns, "fresh_ask", return_value=QUESTION):
            self.assertEqual(self.calls(s.reply, addr, QUESTION["id"], {"Land it?": "Try", "Tell the PM?": "Yes"}),
                             [["/bin/tasks", "permit", "--json", "--request=22ba95276a81", "--answer=Try",
                               "--answer=Yes", "3929", "allow"]])

    def test_the_page_allows_for_the_session_only_where_it_is_offered(self):
        """POST /api/sessions/ID/session (#4980): refused when the ask names no kind, or doesn't show all it allows"""
        answered = []
        perm = {"tool": "Bash", "what": "tasks edit 1", "request": "a1b2c3d4e5f6", "allow": True, "review": False,
                "session": "Bash: tasks edit …"}
        ses = mock.Mock(window=lambda sid: sid, answer=lambda *a: answered.append(a))
        handler = mock.Mock(state=mock.Mock(demo=False, sessions=ses))
        route = lambda what, p: (setattr(ses, "permission", lambda addr: p),
                                 server.Handler._route(handler, ["sessions", "run-x", what], {"request": p["request"]}))
        route("session", perm)
        self.assertEqual(answered, [("run-x", "session", "a1b2c3d4e5f6")])
        for p in ({k: v for k, v in perm.items() if k != "session"}, dict(perm, allow=False)):
            with self.assertRaises(ValueError):
                route("session", p)
        self.assertEqual(len(answered), 1)

    def test_thread_read_again_only_when_changed(self):
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl") as t:
            run = taskruns.Run(row(transcript=t.name, id="thread-" + SID[:8]))
            out = json.dumps({"thread": [{"role": "user", "kind": "text", "text": "x" * 7000}]})
            first = self.calls(lambda: self.assertEqual(len(taskruns.thread(run)[0]["text"]), taskruns.LONG), out=out)
            again = self.calls(taskruns.thread, run, out=out)
            self.assertEqual((first, again), ([["/bin/tasks", "thread", "--json", "3929"]], []))


    def test_only_the_last_threads_are_kept(self):
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl") as t, mock.patch.object(taskruns, "THREADS_KEPT", 2), \
                mock.patch.object(taskruns, "_threads", taskruns.OrderedDict()):
            runs = [taskruns.Run(row(transcript=t.name, id=f"keep-{i}-" + SID[:8])) for i in range(3)]
            out = json.dumps({"thread": []})
            for run in runs[:2] + runs[:1] + runs[2:]:    # the first asked again: the second is the oldest
                self.calls(taskruns.thread, run, out=out)
            self.assertEqual(list(taskruns._threads), [runs[0].sid, runs[2].sid])

class LookTest(unittest.TestCase):
    def test_a_run_is_a_tile(self):
        s = sessions.Sessions()
        runs = {sessions.SESSIONS: [row(status="waiting", ask=QUESTION), row(id="pm-1", task=0, project="Nightdrive",
                                                                                name="Nightdrive PM", title="")],
                "clients": [], "activewindow": {}}
        with mock.patch.object(sessions, "_run_json", lambda argv, d: runs.get(argv[-1], d)), \
                mock.patch.object(sessions.sessionscan.Scan, "scan", lambda self, script: (runs[script], True)), \
                mock.patch.object(sessions.transcript, "last", return_value=""), \
                mock.patch.object(sessions, "_bar_order", return_value=[]), \
                mock.patch.object(sessions, "STATE", tempfile.mkdtemp()):
            out = s.look()
        pm, task = out
        self.assertEqual((pm["id"], pm["pm"], pm["name"], pm["task"], pm["run"]), ("run-pm-1", True, "Nightdrive PM", 0, True))
        self.assertEqual((task["id"], task["name"], task["project"], task["asks"]),
                         ("run-" + SID, "#3929 Tasks: kysymyskortin vastaus", "Nightdrive", ""))
        self.assertTrue(task["wants"])
        self.assertEqual(task["question"]["request"], "22ba95276a81")
        self.assertIs(s.run("run-" + SID).task, 3929)
        self.assertEqual(s.window("run-" + SID), "run-" + SID)
        self.assertIsNone(s.run("0xa1"))


class DoneTest(unittest.TestCase):
    """A task's Done from the page (#3975): `tasks done N`, its undo `tasks undone N`, nothing when already so"""

    waits = []

    def calls(self, done):
        seen = []

        def call(argv, timeout=20):
            seen.append(argv[1:])
            return {"number": 3975, "title": "Companion", "done": done, "waits": self.waits} if argv[1] == "show" else {}
        with mock.patch.object(taskruns, "TASKS", "/bin/tasks"), mock.patch.object(taskruns, "_call", call):
            return seen, taskruns.task("3975"), call

    def test_done_and_undo(self):
        seen, got, call = self.calls(False)
        self.assertEqual(got, {"number": 3975, "title": "Companion", "done": False, "waits": []})
        with mock.patch.object(taskruns, "TASKS", "/bin/tasks"), mock.patch.object(taskruns, "_call", call):
            taskruns.mark("3975", True)
            taskruns.mark("3975", False)        # not done already: nothing runs
        self.assertEqual(seen, [["show", "--json", "3975"], ["show", "--json", "3975"],
                                ["done", "--json", "3975"], ["show", "--json", "3975"]])
        seen, _, call = self.calls(True)
        with mock.patch.object(taskruns, "TASKS", "/bin/tasks"), mock.patch.object(taskruns, "_call", call):
            taskruns.mark(3975, False)
        self.assertEqual(seen[-1], ["undone", "--json", "3975"])

    def test_what_waits_is_given_and_anyway_passed(self):
        # #4303: the page reads waits, asks, and its yes gives done --anyway
        self.waits = ["1 file uncommitted in ~/x"]
        seen, got, call = self.calls(False)
        self.assertEqual(got["waits"], ["1 file uncommitted in ~/x"])
        with mock.patch.object(taskruns, "TASKS", "/bin/tasks"), mock.patch.object(taskruns, "_call", call):
            taskruns.mark(3975, True, anyway=True)
        self.assertEqual(seen[-1], ["done", "--json", "--anyway", "3975"])

    def test_only_a_number_reaches_the_command(self):
        for bad in ("-h", "0", "12a", "../x", "", "1234567890"):
            with self.assertRaises(ValueError):
                taskruns._number(bad)

    def test_demo(self):
        d = taskruns.Demo()
        self.assertFalse(d.task("7")["done"])
        d.mark("7", True)
        self.assertTrue(d.task(7)["done"])
        d.mark(7, False)
        self.assertFalse(d.task("7")["done"])


class PageTest(unittest.TestCase):
    """A task's page in the Tasks view (#4199): its thread `tasks thread N`, a message `tasks say N -- TEXT`"""

    def test_thread_and_say(self):
        seen = []

        def call(argv, timeout=20):
            seen.append(argv[1:])
            if argv[1] == "thread":
                return {"number": 4199, "session": "abc", "thread": [
                    {"role": "assistant", "kind": "text", "text": "x" * (taskruns.LONG + 10)}, "junk",
                    {"role": "user", "kind": "text", "text": "x" * (taskruns.LONG + 10) + "\n\n[Image: /tmp/a.png]",
                     "whole": "x" * 9000}]}
            return {"queued": True}
        with mock.patch.object(taskruns, "TASKS", "/bin/tasks"), mock.patch.object(taskruns, "_call", call):
            got = taskruns.task_thread("4199")
            said = taskruns.task_say(4199, "  -n go on ")
            with self.assertRaises(ValueError):
                taskruns.task_say(4199, "   ")
            with self.assertRaises(ValueError):
                taskruns.task_thread("-h")
        self.assertEqual((got["number"], got["session"], len(got["thread"])), (4199, "abc", 2))
        self.assertEqual(len(got["thread"][0]["text"]), taskruns.LONG)
        self.assertEqual(got["thread"][1]["text"], "x" * taskruns.LONG + "\n\n[Image: /tmp/a.png]")     # its picture stays (#6110)
        self.assertNotIn("whole", got["thread"][1])      # the desktop's only (#6111)
        self.assertEqual(said, {"queued": True, "reopened": False})
        # "--": words that begin with a dash stay words
        self.assertEqual(seen, [["thread", "--json", "4199"], ["say", "--json", "4199", "--", "-n go on"]])

    def test_a_project_managers_thread_and_say(self):
        """#4982: its page in the Tasks view reads `tasks pm show LIST` and writes `tasks pm say LIST -- TEXT`"""
        seen = []

        def call(argv, timeout=20):
            seen.append(argv[1:])
            if argv[2] == "show":
                return {"list": "Nightdrive", "id": "nightdrive", "name": "Nightdrive PM", "session": "abc",
                        "account": "default", "thread": [{"role": "assistant", "kind": "text", "text": "hi"}, 3]}
            return {"queued": False, "session": "abc", "typed": False}
        with mock.patch.object(taskruns, "TASKS", "/bin/tasks"), mock.patch.object(taskruns, "_call", call):
            got = taskruns.pm_thread("nightdrive")
            said = taskruns.pm_say("cold-start-74", " -x hello ")
            for bad in ("-h", "", "../x", "a/b", "--json", "a b"):
                with self.assertRaises(ValueError):
                    taskruns.pm_thread(bad)
            with self.assertRaises(ValueError):
                taskruns.pm_say("nightdrive", "  ")
        self.assertEqual(got, {"list": "Nightdrive", "id": "nightdrive", "name": "Nightdrive PM", "session": "abc",
                               "thread": [{"role": "assistant", "kind": "text", "text": "hi"}]})
        self.assertEqual(said, {"queued": False, "session": "abc"})
        self.assertEqual(seen, [["pm", "show", "--json", "nightdrive"], ["pm", "say", "--json", "cold-start-74", "--", "-x hello"]])
        d = taskruns.Demo()
        d.pm_say("nightdrive", "go on")
        self.assertEqual(d.pm_thread("nightdrive")["thread"][-1]["text"], "go on")

    def test_buttons(self):
        seen = []

        def call(argv, timeout=20):
            seen.append(argv[1:])
            return {"number": 4199}
        with mock.patch.object(taskruns, "TASKS", "/bin/tasks"), mock.patch.object(taskruns, "_call", call):
            for what in ("accept", "land", "later"):
                taskruns.task_act("4199", what)
            with self.assertRaises(ValueError):
                taskruns.task_act("4199", "trash")
        self.assertEqual(seen, [["accept", "--json", "4199"], ["land", "--json", "--ready", "4199"],
                                ["snooze", "--json", "4199"]])

    def test_demo(self):
        d = taskruns.Demo()
        self.assertEqual(d.task_thread(4101)["session"], "demo-session-4101")
        self.assertEqual(d.task_thread(4110)["thread"], [])
        d.task_say(4110, "Hello")
        self.assertEqual(d.task_thread("4110")["thread"][-1]["text"], "Hello")


class AddedTest(unittest.TestCase):
    """An added card's Do task and Undo (#4484): `tasks start N` only for an open task with no session, and each
    task's `tasks restore SID` in the order the page gives"""

    def test_do_only_without_a_session(self):
        seen, shown = [], {"4112": {"number": 4112, "session": "", "done": False},
                           "4101": {"number": 4101, "session": "abc", "done": False},
                           "4106": {"number": 4106, "session": "", "done": True}}

        def call(argv, timeout=20):
            seen.append(argv[1:])
            return shown[argv[-1]] if argv[1] == "show" else {"number": int(argv[-1]), "resumed": False}
        with mock.patch.object(taskruns, "TASKS", "/bin/tasks"), mock.patch.object(taskruns, "_call", call):
            self.assertEqual(taskruns.task_do("4112"), {"number": 4112})
            for n in ("4101", "4106", "-h"):
                with self.assertRaises(ValueError):
                    taskruns.task_do(n)
        self.assertEqual(seen, [["show", "--json", "4112"], ["start", "--json", "4112"],
                                ["show", "--json", "4101"], ["show", "--json", "4106"]])

    def test_undo_each_and_only_undo_ids(self):
        seen = []

        def call(argv, timeout=20):
            seen.append(argv[1:])
            return {"restored": []}
        with mock.patch.object(taskruns, "TASKS", "/bin/tasks"), mock.patch.object(taskruns, "_call", call):
            self.assertEqual(taskruns.undo_added(["b2", "a1"]), {"undone": 2})
            for bad in ([], None, ["--all"], ["a1", "../x"], "a1"):
                with self.assertRaises(ValueError):
                    taskruns.undo_added(bad)
        self.assertEqual(seen, [["restore", "--json", "b2"], ["restore", "--json", "a1"]])

    def test_demo_changes_its_view(self):
        import taskview_demo
        view = taskview_demo.Demo()
        d = taskruns.Demo(view)
        cards = [l for l in d.task_thread(4101)["thread"] if l["kind"] == "added"]
        self.assertEqual([[t["number"] for t in c["from"]["tasks"]] for c in cards], [[4112, 4113], [4109]])
        d.task_do(4112)
        d.undo_added(["4113"])
        tasks = {t["number"]: t for t in view.read()["tasks"]}
        self.assertEqual(tasks[4112]["session"], "demo-session-4112")
        self.assertNotIn(4113, tasks)


if __name__ == "__main__":
    unittest.main()
