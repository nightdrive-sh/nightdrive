"""What Companion's Today view makes itself (web/todayparts.js, #6026), run in node: from the page's own copies the same
tasks, Needs you, quick tasks and Inbox as the desktop's Today (plugins/today/lib/gather.py) from the same, the same words of
what the day has, a change made here over a review from before it, and the days a task can be moved to.

    .github/ci/check.py --test config/companion/lib/todayparts_test.py
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sharedjs  # noqa: E402
import todayview_demo  # noqa: E402

NODE = shutil.which("node")
NOW = "2026-12-03T13:20"

# argv: the page's folder, the one with Status.js and its imports as modules, the input; the input's `do` picks what is asked
PROG = r"""
import { readFileSync } from "node:fs";
const P = await import("file://" + process.argv[2] + "/todayparts.js"), Status = await import("file://" + process.argv[3] + "/Status.js"), Order = await import("file://" + process.argv[3] + "/Order.js");
const i = JSON.parse(readFileSync(process.argv[4], "utf8"));
const addDays = (day, n) => { const [y, m, d] = day.split("-").map(Number); return new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10); };
const out = {
  own: () => P.ownTasks({ rows: i.rows, lists: i.lists, today: i.now.slice(0, 10), now: i.now }, Status, Order),
  words: () => i.reviews.map(r => P.words(P.parts({ today: r.events, tomorrow: [] }, r))),
  parts: () => P.parts(i.day, i.review, n => (i.taken || []).includes(n)).map(p => [p.key, p.rows.length, p.count, p.error]),
  changed: () => { const e = new Map(i.edited.map(x => [x, 1])), r = P.changed(i.review, i.own, e, new Set(i.gone || []));
    return { tasks: r.tasks.map(t => t.id), needs: r.needs.map(t => t.id), inbox: r.inbox, has: i.edited.map(x => [P.has(i.review, i.own, x), P.has(r, i.own, x)]) }; },
  days: () => i.days.map(([due, today]) => P.days(due, today, addDays).map(d => [d.name, d.day])),
}[i.do]();
console.log(JSON.stringify(out));
"""


def task(n, title, due="", **more):
    return {"id": f"t{n}", "number": n, "title": title, "due": due, "list": "Home", "list_id": "home", "overdue": False, "done": False,
            "ready": False, "plan_ready": False, "waiting": "", "rank": 1, "order": f"{n:03}", "parent": "", **more}


TASKS = [task(1, "Late", "2026-12-01", overdue=True), task(2, "Today"), task(3, "Today, by nine", "2026-12-03T09:00", overdue=True),
         task(4, "Tomorrow", "2026-12-04"), task(5, "Waits", waiting="Which one?"), task(6, "Waits, only tonight", "2026-12-03T18:00", waiting="Which?"),
         task(7, "A plan", plan_ready=True), task(8, "Ready", "2026-12-03", ready=True), task(9, "Ready, due later", "2026-12-10", ready=True),
         task(10, "Done", "2026-12-03", done=True), task(11, "Low", "2026-12-03", rank=2), task(12, "High", "2026-12-03", rank=0),
         task(13, "Archived", "2026-12-03", list_id="old"), task(14, "Archived, waits", list_id="old", waiting="What?")]
TASKS[1]["due"] = "2026-12-03"


@unittest.skipUnless(NODE, "needs node for the page's JavaScript")
class TodayParts(unittest.TestCase):
    maxDiff = None

    def node(self, **given):
        with tempfile.TemporaryDirectory() as tmp:
            files = [Path(tmp) / "p.mjs", Path(tmp), Path(tmp) / "in.json"]
            files[0].write_text(PROG)
            files[2].write_text(json.dumps(given))
            (Path(tmp) / "package.json").write_text('{"type": "module"}')
            for name in ("Status.js", "Background.js", "Order.js", "Search.js", "Nest.js", "PlainLine.js"):
                (Path(tmp) / name).write_bytes(sharedjs.served("shared/" + name))
            out = subprocess.run([NODE, files[0], HERE.parent / "web", *files[1:]], capture_output=True, text=True,
                                 env={"PATH": os.environ.get("PATH", ""), "TZ": "Europe/Helsinki"})
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_own_tasks_are_the_desktops(self):
        g = todayview_demo.gather()
        shown = sorted((t for t in TASKS if not t["done"]), key=lambda t: (not t["due"], t["due"], t["rank"], t["order"]))
        with mock.patch.object(g, "now_text", lambda: NOW):
            # `tasks list --view today` leaves an archived project's out, `--view open` doesn't
            want = {"tasks": g.tasks({"tasks": [t for t in shown if t["due"] and t["due"][:10] <= NOW[:10] and t["list_id"] != "old"]}),
                    "needs": g.needs({"tasks": shown})}
        got = self.node(do="own", rows=TASKS, lists=[{"id": "home"}, {"id": "old", "archived": True}], now=NOW)
        for part, keys in (("tasks", ("id", "due", "overdue", "list")), ("needs", ("id", "state", "why"))):
            self.assertEqual([[t[k] for k in keys] for t in got[part]], [[t[k] for k in keys] for t in want[part]], part)
        self.assertEqual([t["id"] for t in got["tasks"]], ["t1", "t12", "t2", "t11", "t3", "t6"])

    def test_a_task_ticked_in_tasks_view_is_gone(self):
        got = self.node(do="own", rows=[task(1, "Ticked", "2026-12-03", shownDone=True)], lists=[], now=NOW)
        self.assertEqual(got, {"tasks": [], "needs": []})

    def test_words_are_the_desktops(self):
        g = todayview_demo.gather()
        def review(events=0, tasks=0, needs=0, quick=0, unread=0, box=0, waits=(), errors=None):
            return {"events": [{}] * events, "tasks": [{}] * tasks, "needs": [{}] * needs, "quick": [{}] * quick,
                    "mail": {"total": unread, "threads": []}, "inbox": {"unread": box, "messages": []},
                    "sessions": [{"status": s} for s in waits], "errors": errors or {}}
        reviews = [review(), review(1, 1, 1, 1, 1, 1, ("asking",)), review(3, 5, 2, 2, 12, 2, ("waiting", "asking", "done")),
                   review(tasks=5, unread=2), review(waits=("done",)), review(tasks=1, errors={"tasks": "no", "needs": "no", "mail": "no"}),
                   review(errors={"inbox": "no"})]
        want = [g.summary(r) for r in reviews]
        self.assertEqual(self.node(do="words", reviews=reviews), ["" if w == "A clear day" else w for w in want])

    REVIEW = {"tasks": [{"id": "a", "due": "2026-12-03"}, {"id": "b", "due": "2026-12-03"}], "needs": [{"id": "n", "state": "ready"}],
              "inbox": {"unread": 9, "messages": [{"id": "m1"}, {"id": "m2"}]}}

    def test_a_change_here_over_an_older_review(self):
        # b done here, c brought to today, m1 read; z, which the page doesn't know as changed, stays the computer's
        own = {"tasks": [{"id": "c", "due": "2026-12-01"}, {"id": "a", "due": "2026-12-03"}], "needs": []}
        got = self.node(do="changed", review=self.REVIEW, own=own, edited=["b", "c"], gone=["m1"])
        self.assertEqual((got["tasks"], got["needs"]), (["c", "a"], ["n"]))
        self.assertEqual(got["inbox"], {"unread": 8, "messages": [{"id": "m2"}]})
        self.assertEqual(got["has"], [[False, True], [False, True]])

    def test_a_move_within_today_waits_for_its_own_due(self):
        """A late task put on today is among the day's tasks before and after: the review has it only with the new due"""
        own = {"tasks": [{"id": "a", "due": "2026-12-04"}, {"id": "b", "due": "2026-12-03"}], "needs": []}
        self.assertEqual(self.node(do="changed", review=self.REVIEW, own=own, edited=["a", "b"])["has"], [[False, True], [True, True]])
        failed = {**self.REVIEW, "tasks": [], "errors": {"tasks": "no answer"}}
        self.assertEqual(self.node(do="changed", review=failed, own={"tasks": [], "needs": []}, edited=["a"])["has"], [[False, False]])

    def test_parts_only_what_the_computer_reads(self):
        review = {**self.REVIEW, "sources": ["tasks", "needs", "sessions"], "errors": {"needs": "no answer"}, "quick": [],
                  "mail": {"total": 3, "threads": []}, "sessions": [{"status": "done"}], "suggestions": [{"task": 1}, {"task": 2}]}
        self.assertEqual(self.node(do="parts", day={"today": [{}], "tomorrow": []}, review=review, taken=[2]),
                         [["events", 1, 1, ""], ["tasks", 2, 2, ""], ["needs", 1, 1, "no answer"], ["suggest", 1, 1, ""], ["sessions", 1, 0, ""]])

    def test_days(self):
        monday = dt.date(2026, 12, 7)
        for n in range(7):      # the next Monday from each day of a week: never the same day
            day = monday + dt.timedelta(days=n)
            [got] = self.node(do="days", days=[["", day.isoformat()]])
            self.assertEqual(dict(got)["Next Monday"], "2026-12-14")
        late, today, timed = self.node(do="days", days=[["2026-12-01", "2026-12-03"], ["2026-12-03", "2026-12-03"], ["2026-12-04T10:00", "2026-12-03"]])
        self.assertEqual([d[0] for d in late], ["Today", "Tomorrow", "Next Monday", "In a week", "No due"])
        self.assertEqual([d[0] for d in today], ["Tomorrow", "Next Monday", "In a week", "No due"])
        self.assertEqual([d[0] for d in timed], ["Today", "Next Monday", "In a week", "No due"])


if __name__ == "__main__":
    unittest.main()
