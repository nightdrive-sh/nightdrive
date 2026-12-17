#!/usr/bin/env python3
"""A run's account in the sessions bar (#3944, runs_bar.account_of): the one it was started on (runs.settings'
config), so the bar files a feature account's run under that account's Claude menu, not the default's. A fake
claude-accounts lists two; each case runs in a child with a throwaway home, as the modules read it on import."""

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class RunsBarAccount(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_", "CLAUDE"))}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        XDG_STATE_HOME=str(self.home / "state"), XDG_CONFIG_HOME=str(self.home / "config"))
        accounts = self.home / "claude-accounts"
        listed = json.dumps([{"name": "default", "dir": str(self.home / ".claude"), "default": True},
                             {"name": "feature", "dir": str(self.home / ".claude-feature"), "default": False}])
        accounts.write_text(f"#!/bin/sh\necho '{listed}'\n")
        accounts.chmod(accounts.stat().st_mode | stat.S_IEXEC)
        self.env["NIGHTDRIVE_CLAUDE_ACCOUNTS"] = str(accounts)

    def tearDown(self):
        self.tmp.cleanup()

    def account_of(self, config):
        """runs_bar.account_of for a run whose settings keep config (None: no settings at all)"""
        code = f"""
import json, sys
sys.path.insert(0, {str(HERE)!r})
import runs, runs_bar
if {config!r} is not None:
    runs.remember("s1", dir="/x", config={config!r})
print(json.dumps(runs_bar.account_of("s1")))
"""
        p = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, env=self.env,
                           timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return tuple(json.loads(p.stdout))

    def test_feature_run_is_on_feature(self):
        self.assertEqual(self.account_of(str(self.home / ".claude-feature")), ("feature", False))

    def test_default_run_is_on_default(self):
        self.assertEqual(self.account_of(str(self.home / ".claude")), ("", True))

    def test_unknown_is_default(self):
        # Started before Tasks kept the config: the default's, as before
        self.assertEqual(self.account_of(None), ("", True))
        self.assertEqual(self.account_of(""), ("", True))

    def test_unlisted_dir_by_its_name(self):
        # A config dir no account lists goes by its folder's name, as claude-sessions names a window's
        self.assertEqual(self.account_of(str(self.home / ".claude-work")), ("work", False))

    def test_pm_has_its_projects_look(self):
        """A PM's session carries its project's icon and colour by its id (#3979); a project without them gives ""."""
        code = f"""
import json, sys
sys.path.insert(0, {str(HERE)!r})
import pm, runs_bar, store
nd, plain = store.find_list("Nightdrive", make=True), store.find_list("Plain", make=True)
store.write(nd["path"] / "icon", "rocket\\n")
store.write(nd["path"] / "color", "#7198EB\\n")
pm.set_session(nd, "s-nd")
pm.set_session(plain, "s-plain")
print(json.dumps(runs_bar.sessions(with_pms=True)["looks"]))
"""
        p = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, env=self.env,
                           timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), {"s-nd": {"icon": "rocket", "color": "#7198eb"},
                                                "s-plain": {"icon": "", "color": ""}})


class RunsBarPutOff(unittest.TestCase):
    """An idle run whose task's due is ahead (#3950, runs_bar.put_off), a later day or a time later today (#4514), is
    left out of the bar until then"""

    def put_off(self, due, running=False, ask=None, waiting="", now="datetime(2026, 11, 30, 11, 5)"):
        """runs_bar.put_off at `now` (2026-11-30 11:05) for a task due `due` (an ics.time_line value, None: no due)"""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_", "CLAUDE"))}
        env.update(HOME=tmp.name, NIGHTDRIVE_TASKS_DIR=str(Path(tmp.name) / "tasks"),
                   XDG_STATE_HOME=str(Path(tmp.name) / "state"), XDG_CONFIG_HOME=str(Path(tmp.name) / "config"))
        code = f"""
import json, sys
from datetime import date, datetime
sys.path.insert(0, {str(HERE)!r})
import ics, runs_bar, track
t = ics.Task.new("x")
if {due!r} is not None:
    t.put(ics.time_line("DUE", eval({due!r})))
if {waiting!r}:
    t.set(track.WAITING, {waiting!r})
st = {{"running": {running!r}, "ask": {ask!r}, "at": 0}}
print(json.dumps(runs_bar.put_off(t, st, eval({now!r}))))
"""
        p = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_due_later_is_put_off(self):
        self.assertTrue(self.put_off("date(2026, 12, 6)"))
        self.assertTrue(self.put_off("datetime(2026, 12, 1, 0, 5)"))

    def test_due_today_or_before_shows(self):
        self.assertFalse(self.put_off("date(2026, 11, 30)"))
        self.assertFalse(self.put_off("datetime(2026, 11, 30, 9, 0)"))
        self.assertFalse(self.put_off("date(2026, 11, 2)"))
        self.assertFalse(self.put_off(None))

    def test_time_later_today_is_held_till_it_comes(self):
        # #4514: Forge 1 at rest, due 18:00 and waiting for the user, showed in the bar all morning; Needs you held it
        due, waiting = "datetime(2026, 11, 30, 18, 0)", "print at home"
        self.assertTrue(self.put_off(due, waiting=waiting))
        self.assertTrue(self.put_off(due))
        self.assertTrue(self.put_off(due, waiting=waiting, now="datetime(2026, 11, 30, 17, 59)"))
        self.assertFalse(self.put_off(due, waiting=waiting, now="datetime(2026, 11, 30, 18, 0)"))
        self.assertFalse(self.put_off(due, waiting=waiting, now="datetime(2026, 11, 30, 18, 1)"))

    def test_turn_or_ask_shows(self):
        # Written to (a turn runs) or asking: shown whatever the due, waiting or not
        for due in ("date(2026, 12, 6)", "datetime(2026, 11, 30, 18, 0)"):
            self.assertFalse(self.put_off(due, running=True))
            self.assertFalse(self.put_off(due, running=True, waiting="print at home"))
            self.assertFalse(self.put_off(due, ask={"tool": "Bash"}))
            self.assertFalse(self.put_off(due, ask={"tool": "AskUserQuestion"}, waiting="print at home"))

    def test_waiting_with_a_later_day_is_held(self):
        # Waiting for the user, but on a later day: out of Needs you till then (#4487), so out of the bar too
        self.assertTrue(self.put_off("date(2026, 12, 6)", waiting="a commit to approve"))


class RunsBarParents(unittest.TestCase):
    """A task's idle row is hidden while a task inside it, at any depth, runs (#4499, runs_bar.hide_parents): the
    running one names it instead, and once nothing inside runs the row is back"""

    def shown(self, states):
        """The rows hide_parents keeps, as {title: parentTask or 0}, for Ferry (1) ⊃ Dock (2) ⊃ Icon (3), and Other (4)
        alone; states: {title: "busy" | "waiting" | "idle"} of the ones with a row. Dock is saved in the store, so a
        row of Icon finds Ferry through it though Dock has none."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_", "CLAUDE"))}
        env.update(HOME=tmp.name, NIGHTDRIVE_TASKS_DIR=str(Path(tmp.name) / "tasks"),
                   XDG_STATE_HOME=str(Path(tmp.name) / "state"), XDG_CONFIG_HOME=str(Path(tmp.name) / "config"))
        code = f"""
import json, sys
sys.path.insert(0, {str(HERE)!r})
import ics, runs_bar, store, work
lst = store.find_list("Ferry", make=True)
made = {{}}
for n, (title, inside) in enumerate([("Ferry", None), ("Dock", "Ferry"), ("Icon", "Dock"), ("Other", None)], 1):
    t = ics.Task.new(title)
    if inside:
        work.set_parent(t, made[inside][1].get("UID"))
    store.save(store.path_for(lst, t), t)
    made[title] = (n, t)
shown = [({{"status": st, "task": made[k][0], "title": k}}, made[k][1]) for k, st in {states!r}.items()]
print(json.dumps({{r["title"]: r.get("parentTask", 0) for r in runs_bar.hide_parents(shown, store.lists())}}))
"""
        p = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_running_inside_hides_its_parent(self):
        self.assertEqual(self.shown({"Ferry": "idle", "Dock": "busy", "Other": "idle"}),
                         {"Dock": 1, "Other": 0})

    def test_any_depth_through_a_task_without_a_row(self):
        self.assertEqual(self.shown({"Ferry": "idle", "Icon": "busy"}), {"Icon": 1})

    def test_nearest_is_named_and_both_hidden(self):
        self.assertEqual(self.shown({"Ferry": "idle", "Dock": "idle", "Icon": "waiting"}), {"Icon": 2})

    def test_back_once_nothing_inside_runs(self):
        self.assertEqual(self.shown({"Ferry": "idle", "Dock": "idle"}), {"Ferry": 0, "Dock": 0})

    def test_a_parent_running_or_asking_stays(self):
        # Its own turn going on, or its question, is never hidden
        self.assertEqual(self.shown({"Ferry": "waiting", "Dock": "busy"}), {"Ferry": 0, "Dock": 0})
        self.assertEqual(self.shown({"Ferry": "busy", "Dock": "busy"}), {"Ferry": 0, "Dock": 0})


if __name__ == "__main__":
    unittest.main()
