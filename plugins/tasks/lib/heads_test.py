#!/usr/bin/env python3
"""heads.heads() (#4003): every task's session and number from a cache keyed by each file's inode, mtime and size, the
same a full store.load() gives, a changed file read again; and runs_bar.sessions on it lists the same runs as before.
Each case runs in a child with a throwaway home, as the modules read it on import."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

PRELUDE = f"""
import json, sys, time
sys.path.insert(0, {str(HERE)!r})
import heads, numbering, runs, runs_bar, store, work
from ics import Task
def add(lst, title, sid="", n=None):
    t = Task.new(title)
    if sid:
        t.set(work.SESSION, sid)
    if n is not None:
        numbering.give(t, n)
    p = store.path_for(lst, t)
    store.save(p, t)
    return p, t
def view():
    return [(l["id"], p.name, s, n) for l, p, s, n in heads.heads()]
def full():
    return [(l["id"], p.name, t.get(work.SESSION), numbering.number(t)) for l, p, t in store.load()]
"""


class Heads(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_", "CLAUDE"))}
        self.env.update(HOME=str(home), NIGHTDRIVE_TASKS_DIR=str(home / "tasks"),
                        XDG_STATE_HOME=str(home / "state"), XDG_CONFIG_HOME=str(home / "config"),
                        NIGHTDRIVE_TASKS_NO_SIGNALS="1")

    def tearDown(self):
        self.tmp.cleanup()

    def run_code(self, code):
        p = subprocess.run([sys.executable, "-I", "-c", PRELUDE + code], capture_output=True, text=True,
                           env=self.env, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_same_as_full_load_and_follows_changes(self):
        out = self.run_code("""
a, b = store.find_list("A", make=True), store.find_list("B", make=True)
add(a, "one", "s1", 1); add(a, "two", "", 2); p3, t3 = add(b, "three", "s3", 3)
store.write(b["path"] / "event.ics", "BEGIN:VCALENDAR\\nBEGIN:VEVENT\\nEND:VEVENT\\nEND:VCALENDAR\\n")
first = view() == full()
cached = view() == full()           # the second time from the cache
t3.set(work.SESSION, "s3b")
store.save(p3, t3)                  # a changed file is read again
changed = view() == full() and ("b", p3.name, "s3b", 3) in [tuple(x) for x in view()]
p3.unlink()                         # a removed one goes
removed = view() == full() and len(view()) == 2
print(json.dumps([first, cached, changed, removed, heads.CACHE.is_file()]))
""")
        self.assertEqual(out, [True, True, True, True, True])

    def test_due_and_found_as_a_full_load(self):
        """due.py's check and a task by its number read only the tasks heads names (#5776)"""
        out = self.run_code("""
from datetime import date, datetime, timedelta
from ics import Line
import due
a, now = store.find_list("A", make=True), datetime.now()
def with_due(title, n, line, done=False):
    t = Task.new(title); numbering.give(t, n)
    if line: t.put(line)
    if done: t.set("STATUS", "COMPLETED")
    p = store.path_for(a, t); store.save(p, t); return p, t
day = lambda d: Line("DUE", {"VALUE": "DATE"}, (now + timedelta(days=d)).strftime("%Y%m%d"))
at = lambda d: Line("DUE", {}, (now + timedelta(days=d)).strftime("%Y%m%dT%H%M%S"))
with_due("late", 1, day(-3)); with_due("done", 2, day(-3), done=True); with_due("none", 3, None)
with_due("an hour ago", 4, at(-1 / 24)); with_due("next week", 5, day(7))
# Tonight's in a zone half a day away may be today's here
with_due("zoned", 6, Line("DUE", {"TZID": "Pacific/Kiritimati"}, (now + timedelta(days=1)).strftime("%Y%m%dT%H%M%S")))
p7, t7 = with_due("moved here", 7, day(9))
names = lambda: sorted(t.get("SUMMARY") for _, t in due.maybe_due(now))
before = names()
t7.put(day(-1)); store.save(p7, t7)         # its new day is read, not the kept one
found = [numbering.find(f"#{n}")[2].get("SUMMARY") for n in (1, 5, 7)]
numbering.give(t7, None); top = numbering.highest()
try:
    numbering.find("#99"); gone = False
except store.NotFound:
    gone = True
print(json.dumps([before, names(), found, top, gone, numbering.find("not a number")]))
""")
        self.assertEqual(out[0], ["an hour ago", "late", "zoned"])
        self.assertEqual(out[1], ["an hour ago", "late", "moved here", "zoned"])
        self.assertEqual(out[2:], [["late", "next week", "moved here"], 7, True, None])

    def test_sessions_lists_the_runs_of_tasks(self):
        out = self.run_code("""
a = store.find_list("A", make=True)
add(a, "busy one", "s1", 1); add(a, "nobody's", "", 2)
p, t = add(a, "done one", "s2", 3)
t.set("STATUS", "COMPLETED"); store.save(p, t)
for sid in ("s1", "s2", "s9"):      # s9: a run of no task
    runs.remember(sid, dir="/x")
    runs.files(sid)["spec"].write_text(json.dumps({"name": sid, "dir": "/x"}))
    # A turn that ended just now: idle, recent
    runs.files(sid)["events"].write_text(json.dumps({"type": "nightdrive_end", "status": "done",
                                                     "at": time.time() * 1000}) + "\\n")
rows = runs_bar.sessions()
print(json.dumps(sorted((r["id"], r["task"], r["title"]) for r in rows)))
""")
        # The done task's finished turn and the run of no task are left out, as before (#3869)
        self.assertEqual(out, [["s1", 1, "busy one"]])


if __name__ == "__main__":
    unittest.main()
