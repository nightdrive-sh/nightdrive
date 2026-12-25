"""Companion's view of the sessions (sessions.py): which windows it may type into, a permission request's id, and a
question's answers.

    python3 config/companion/lib/sessions_test.py
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sessions  # noqa: E402


class WindowTest(unittest.TestCase):
    def look(self, found, clients):
        s = sessions.Sessions()
        runs = {sessions.SESSIONS: found, "clients": clients, "activewindow": {}}
        with mock.patch.object(sessions, "_run_json", lambda argv, d: runs.get(argv[-1], d)), \
                mock.patch.object(sessions.sessionscan.Scan, "scan", lambda self, script: (runs[script], True)), \
                mock.patch.object(sessions.transcript, "last", return_value=""), \
                mock.patch.object(sessions, "STATE", tempfile.mkdtemp()):
            s.look()
        return s

    def test_only_a_listed_session(self):
        s = self.look([{"address": "0xa1", "dir": "/p"}], [{"address": "0xa1", "title": "✳ x"}, {"address": "0xb2"}])
        self.assertEqual(s.window("0xa1"), "0xa1")
        for other in ("0xb2", "0xa1/../x", ""):       # another window (a root terminal), or not a window at all
            with self.assertRaises(ValueError):
                s.window(other)

    def test_a_session_whose_window_is_gone(self):
        s = self.look([{"address": "0xa1", "dir": "/p"}], [])
        with self.assertRaises(ValueError):
            s.window("0xa1")


class ParentTest(unittest.TestCase):
    """A run inside a task whose own run the bar hides names that task, as the bar's chip does (#4501)"""
    RUN = {"address": "", "id": "0123abcd-0000-4000-8000-00000000cafe", "dir": "/w", "status": "busy", "task": 4502,
           "title": "Inner", "list": "Nightdrive"}

    def tiles(self, found, clients=()):
        runs = {sessions.SESSIONS: found, "clients": list(clients), "activewindow": {}}
        with mock.patch.object(sessions, "_run_json", lambda argv, d: runs.get(argv[-1], d)), \
                mock.patch.object(sessions.sessionscan.Scan, "scan", lambda self, script: (runs[script], True)), \
                mock.patch.object(sessions.transcript, "last", return_value=""), \
                mock.patch.object(sessions, "STATE", tempfile.mkdtemp()):
            return sessions.Sessions().look()

    def test_parent_on_a_run(self):
        got = self.tiles([dict(self.RUN, parentTask=4501, parentTitle="Outer")])
        self.assertEqual((got[0]["parentTask"], got[0]["parentTitle"]), (4501, "Outer"))

    def test_none_without_one_or_on_a_window(self):
        self.assertNotIn("parentTask", self.tiles([self.RUN])[0])
        self.assertNotIn("parentTask", self.tiles([dict(self.RUN, parentTask="4501")])[0])   # not a number
        got = self.tiles([{"address": "0xa1", "dir": "/p", "parentTask": 4501}], [{"address": "0xa1", "title": "✳ x"}])
        self.assertNotIn("parentTask", got[0])


class ActiveTest(unittest.TestCase):
    def test_nightdrive_app_by_its_title(self):
        win = {"address": "0x1", "class": "org.quickshell", "title": "Tasks"}
        self.assertEqual(sessions._active(win, [])["name"], "Tasks")

    def test_other_window_by_its_class(self):
        win = {"address": "0x2", "class": "kitty", "title": "~/dotfiles"}
        self.assertEqual(sessions._active(win, []), {"session": "", "name": "kitty", "detail": "~/dotfiles"})

    def test_quickshell_without_a_title(self):
        win = {"address": "0x3", "class": "org.quickshell", "title": ""}
        self.assertEqual(sessions._active(win, [])["name"], "org.quickshell")


class OrderTest(unittest.TestCase):
    def test_pms_first_in_the_bars_order(self):
        def pm(addr, started):
            return {"id": addr, "name": "Nightdrive Project Manager", "pm": True, "started": started}
        found = [{"id": "0xc3", "name": "work", "started": 1}, pm("0xa1", 2), pm("0xb2", 3)]
        ids = [s["id"] for s in sessions._ordered(found, ["0xc3", "0xb2", "0xa1"])]
        self.assertEqual(ids, ["0xb2", "0xa1", "0xc3"])

    def test_without_the_bar_as_started(self):
        found = [{"id": "0xb2", "name": "B PM", "pm": True, "started": 3},
                 {"id": "0xa1", "name": "A PM", "pm": True, "started": 2}]
        self.assertEqual([s["id"] for s in sessions._ordered(found, [])], ["0xa1", "0xb2"])
        # one the bar doesn't list (it was just opened) after those it does
        self.assertEqual([s["id"] for s in sessions._ordered(found, ["0xb2"])], ["0xb2", "0xa1"])


    def test_pm_is_claude_sessions_word(self):
        # #3079: a topic or project that mentions PM isn't a project manager; claude-sessions' pm (by the name) decides
        found = [{"id": "0xa1", "name": "#3078 Companion PM-järjestys", "project": "nightdrive-pm", "started": 1},
                 {"id": "0xb2", "name": "Cold Start PM", "pm": True, "started": 2}]
        out = sessions._ordered(found, [])
        self.assertEqual([(s["id"], s["pm"]) for s in out], [("0xb2", True), ("0xa1", False)])

class PermissionTest(unittest.TestCase):
    def setUp(self):
        self.state = tempfile.mkdtemp()
        patcher = mock.patch.object(sessions, "STATE", self.state)
        patcher.start()
        self.addCleanup(patcher.stop)

    def perm(self, data):
        with open(os.path.join(self.state, "0xa1.perm"), "w") as f:
            f.write(data if isinstance(data, str) else json.dumps(data))
        return sessions._permission("0xa1")

    def test_request_id(self):
        p = self.perm({"tool": "Bash", "what": "ls", "request": "aB3dE9", "allow": True})
        self.assertEqual((p["request"], p["allow"]), ("aB3dE9", True))

    def test_old_hook_gets_deny_only(self):
        # an old claude-notify only touches the file: no id, so no Allow
        self.assertFalse(self.perm("")["allow"])
        self.assertFalse(self.perm({"tool": "Bash", "what": "ls", "allow": True})["allow"])

    def test_answer_names_its_request(self):
        sessions.Sessions().answer("0xa1", "allow", "aB3dE9")
        with open(os.path.join(self.state, "0xa1.answer")) as f:
            self.assertEqual(f.read(), "allow aB3dE9\n")

    def test_a_window_has_no_allow_for_this_session(self):
        """Only a Tasks run's ask offers it (#4980): a terminal's hook knows allow and deny alone"""
        with self.assertRaises(ValueError):
            sessions.Sessions().answer("0xa1", "session", "aB3dE9")
        self.assertFalse(os.path.exists(os.path.join(self.state, "0xa1.answer")))

    def test_answer_without_a_good_id_is_refused(self):
        for bad in ("", "a b", "x\nallow y"):
            with self.assertRaises(ValueError):
                sessions.Sessions().answer("0xa1", "deny", bad)
        self.assertFalse(os.path.exists(os.path.join(self.state, "0xa1.answer")))



ASK = {"request": "Qx7", "questions": [
    {"question": "Which fruit?", "header": "Fruit", "multiSelect": False,
     "options": [{"label": "Apple", "description": "Red"}, {"label": "Pear", "description": ""}]},
    {"question": "Which colours?", "header": "Colours", "multiSelect": True, "options": [{"label": "Red"}]}]}


class QuestionTest(unittest.TestCase):
    def setUp(self):
        self.state = tempfile.mkdtemp()
        patcher = mock.patch.object(sessions, "STATE", self.state)
        patcher.start()
        self.addCleanup(patcher.stop)
        with open(os.path.join(self.state, "0xa1.ask"), "w") as f:
            json.dump(ASK, f)

    def test_read_whole(self):
        q = sessions._question("0xa1")
        self.assertEqual(q["request"], "Qx7")
        self.assertEqual([x["header"] for x in q["questions"]], ["Fruit", "Colours"])
        self.assertTrue(q["questions"][1]["multiSelect"])
        self.assertEqual(q["questions"][1]["options"], [{"label": "Red", "description": ""}])

    def test_reply_names_its_request(self):
        sessions.Sessions().reply("0xa1", "Qx7", {"Which fruit?": "Pear", "Which colours?": "Red, my own\nwords"})
        with open(os.path.join(self.state, "0xa1.answer")) as f:
            line = f.read()
        self.assertEqual(line.count("\n"), 1)                 # one line: the hook reads it with read -r
        verdict, req, answers = line.split(" ", 2)
        self.assertEqual((verdict, req), ("answer", "Qx7"))
        self.assertEqual(json.loads(answers), {"Which fruit?": "Pear", "Which colours?": "Red, my own words"})

    def test_reply_refused(self):
        for req, answers in (("other", {"Which fruit?": "Pear", "Which colours?": "Red"}),   # a newer question
                             ("Qx7", {"Which fruit?": "Pear"}),                              # one left unanswered
                             ("Qx7", {"Which fruit?": "Pear", "Which colours?": "  "}),
                             ("Qx7", ["Pear"])):
            with self.assertRaises(ValueError):
                sessions.Sessions().reply("0xa1", req, answers)
        self.assertFalse(os.path.exists(os.path.join(self.state, "0xa1.answer")))

    def test_no_question(self):
        os.remove(os.path.join(self.state, "0xa1.ask"))
        with self.assertRaises(ValueError):
            sessions.Sessions().reply("0xa1", "Qx7", {})


if __name__ == "__main__":
    unittest.main()
