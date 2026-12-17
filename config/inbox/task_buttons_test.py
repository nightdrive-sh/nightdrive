#!/usr/bin/env python3
"""A run's Try and Land buttons in Inbox (#3971, task_buttons.py): run with `.github/ci/check.py --test
config/inbox/task_buttons_test.py`. Both go through Tasks' own commands (a stand-in `tasks` here): show gives each its
task's state, Try opens the only thing to try or lists several, Land shows its commits first, lands only with --yes,
and does nothing once landed."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLI = HERE / "cli.py"
SID = "4ff6a8b3-7364-4eef-8dc2-9dcbb23180a7"

# A stand-in for `tasks`: answers from state.json (what its branch has), and writes down every call
FAKE = r'''#!/usr/bin/env python3
import json, sys
from pathlib import Path
here = Path(__file__).resolve().parent.parent
st = json.loads((here / "state.json").read_text())
with open(here / "calls.log", "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
args = [a for a in sys.argv[1:] if a not in ("--json", "--")]
if args[:2] == ["land", "--state"]:
    print(json.dumps({"number": 5, "state": st["state"], "commits": st["commits"], "base": "dev",
                      "checkout": "/repo", "landed": ["abc123456"] if st["state"] == "landed" else [], "title": "T"}))
elif args[:2] == ["try", "--list"]:
    print(json.dumps({"number": 5, "targets": st["targets"]}))
elif args[0] == "try":
    print(json.dumps({"number": 5, "label": args[2], "opened": True}))
elif args[0] == "land":
    st.update(state="landed", commits=[]); (here / "state.json").write_text(json.dumps(st))
    print(json.dumps({"landed": True, "commits": ["abc1234 One (#5)"], "base": "dev", "head": "abc123456",
                      "checkout": "/repo", "removed": False, "number": 5}))
else:
    sys.exit(1)
'''


class TaskButtons(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.project = self.home / "Projects" / "dotfiles"
        self.project.mkdir(parents=True)
        sessions = self.home / ".claude" / "sessions"
        sessions.mkdir(parents=True)
        (sessions / "1.json").write_text(json.dumps({"sessionId": SID, "cwd": str(self.project), "name": "#5 Run"}))
        self.bin = self.home / "bin"
        self.bin.mkdir()
        (self.bin / "tasks").write_text(FAKE)
        (self.bin / "tasks").chmod(0o755)
        self.set_state("ready", ["abc1234 One (#5)"], [{"id": "app:inbox", "kind": "app", "label": "Inbox", "ready": True}])

    def tearDown(self):
        self.tmp.cleanup()

    def set_state(self, state, commits, targets):
        (self.home / "state.json").write_text(json.dumps({"state": state, "commits": commits, "targets": targets}))

    def calls(self):
        log = self.home / "calls.log"
        return log.read_text().splitlines() if log.exists() else []

    def jcli(self, *args, ok=True):
        env = {"HOME": str(self.home), "PATH": f"{self.bin}:/usr/bin:/bin", "CLAUDE_CODE_SESSION_ID": SID}
        p = subprocess.run([sys.executable, "-I", str(CLI), *args, "--json"], capture_output=True, text=True,
                           env=env, cwd=self.project)
        self.assertEqual(p.returncode == 0, ok, p.stderr)
        return json.loads(p.stdout) if ok else p.stderr

    def post(self):
        return self.jcli("post", "Done", "--action", "try", "", "5", "--action", "land", "Vie deviin", "#5")["id"]

    def test_show_gives_each_its_state_asked_once(self):
        mid = self.post()
        acts = self.jcli("show", mid)["actions"]
        self.assertEqual([(a["kind"], a["label"], a["task"]) for a in acts], [("try", "Try", 5), ("land", "Vie deviin", 5)])
        self.assertEqual([a["state"]["state"] for a in acts], ["ready", "ready"])
        self.assertEqual(len([c for c in self.calls() if c.startswith("land --state")]), 1, "one task, asked once")

    def test_try_opens_the_only_one_or_lists_several(self):
        mid = self.post()
        done = self.jcli("press", mid, "0")
        self.assertEqual((done["tried"], done["open"]), ("app:inbox", False))
        self.assertIn("try --json -- 5 app:inbox", self.calls())
        self.set_state("ready", [], [{"id": "app:inbox", "kind": "app", "label": "Inbox", "ready": True},
                                     {"id": "terminal", "kind": "terminal", "label": "Terminal", "ready": True}])
        self.assertEqual([t["id"] for t in self.jcli("press", mid, "0")["choose"]], ["app:inbox", "terminal"])
        self.assertEqual(self.jcli("press", mid, "0", "--target", "terminal")["tried"], "terminal")
        self.set_state("landed", [], [])
        self.assertIn("nothing to try", self.jcli("press", mid, "0", ok=False))

    def test_land_shows_its_commits_then_lands_only_with_yes_and_once(self):
        mid = self.post()
        asked = self.jcli("press", mid, "1")
        self.assertEqual((asked["ask"], asked["commits"], asked["base"]), (True, ["abc1234 One (#5)"], "dev"))
        self.assertFalse([c for c in self.calls() if c.startswith("land --json")], "nothing landed without --yes")
        done = self.jcli("press", mid, "1", "--yes")
        self.assertEqual((done["landed"], done["base"], done["task"]), (True, "dev", 5))
        self.assertEqual(self.jcli("show", mid)["actions"][1]["state"]["state"], "landed")
        again = self.jcli("press", mid, "1", "--yes")
        self.assertEqual((again["landed"], again["already"]), (False, True))
        self.assertEqual(len([c for c in self.calls() if c.startswith("land --json")]), 1, "landed once")
        self.set_state("nothing", [], [])
        self.assertIn("nothing to land", self.jcli("press", mid, "1", "--yes", ok=False))

    def test_a_button_of_one_repo_asks_and_lands_that_repos_branch(self):
        # #4212: a task with worktrees in two repos has a Land for each, the repo named on the button
        env = {"HOME": str(self.home), "PATH": f"{self.bin}:/usr/bin:/bin", "CLAUDE_CODE_SESSION_ID": SID}
        data = {"title": "Done", "actions": [{"kind": "land", "label": "Vie main-haaraan · companion", "task": 5,
                                              "repo": "companion"}, {"kind": "land", "task": 5, "repo": "../x"}]}
        p = subprocess.run([sys.executable, "-I", str(CLI), "post", "--stdin-json", "--json"], input=json.dumps(data),
                           capture_output=True, text=True, env=env, cwd=self.project)
        self.assertIn("isn't a repo's name", p.stderr)
        data["actions"].pop()
        p = subprocess.run([sys.executable, "-I", str(CLI), "post", "--stdin-json", "--json"], input=json.dumps(data),
                           capture_output=True, text=True, env=env, cwd=self.project)
        mid = json.loads(p.stdout)["id"]
        self.assertEqual(self.jcli("show", mid)["actions"][0]["repo"], "companion")
        self.jcli("press", mid, "0", "--yes")
        self.assertIn("land --state --json --repo companion -- 5", self.calls())
        self.assertIn("land --json --ready --repo companion -- 5", self.calls())

    def test_without_tasks_the_state_says_why(self):
        (self.bin / "tasks").unlink()
        mid = self.post()
        st = self.jcli("show", mid)["actions"][1]["state"]
        self.assertEqual((st["state"], st["reason"]), ("error", "Nightdrive Tasks isn't installed"))
        self.assertIn("isn't installed", self.jcli("press", mid, "1", "--yes", ok=False))


if __name__ == "__main__":
    unittest.main()
