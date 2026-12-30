"""What the page's Tasks view knows only from this computer (#4198): GET /api/tasks/live (protocol.md › The Tasks view).

The tasks themselves come from GET /api/tasks, in the iOS app from its own copy through the Hub, with their files'
fields (waiting, ready, a plan, the session's id). What isn't in a task's file is here: its Claude session's state (a
turn running, a question, a reply not yet read), its last line, and the branch waiting to land. The page reads Needs
you with Tasks' own Status.js from both, as the window does; with the computer off it has the files' alone.

The same pieces as Tasks' `list --json` and `runs --json` give the window (plugins/tasks/lib: runs, seen, worktree,
landing, work's last line), for the tasks the view has, kept for a moment, as the view asks every few seconds.
"""
import os
import re
import time

import sessions
import sessionscan
import taskview  # noqa: F401  (puts Tasks' library on the path)
import json  # noqa: E402
import landing  # noqa: E402
import quick  # noqa: E402
import runs  # noqa: E402
import seen  # noqa: E402
import store  # noqa: E402
import worktree  # noqa: E402

QID = re.compile(r"[A-Za-z0-9:_-]{1,120}")     # a quick task's id: a uid, or step:UID:ID
KEEP = 2.0          # seconds an answer is kept: the view asks every 3 s, and two pages may ask together
# claude-sessions' fields Status.js reads (sessionState): the rest (paths, accounts) stays on the computer
SESSION_KEYS = ("id", "status", "waitingFor", "since", "last")


class _Task:
    """work.last_line() reads a task's session id with .get: this is that much of a task's file"""

    def __init__(self, sid):
        self.sid = sid

    def get(self, name, default=""):
        return self.sid if name == "X-NIGHTDRIVE-SESSION" else default


_scan = sessionscan.Scan()      # its own: read in a request's thread, the state's in the loop's


def _sessions():
    """claude-sessions' rows (the bar's last scan, as sessions.py reads it), with only what Status.js needs"""
    return [{k: f.get(k) for k in SESSION_KEYS} for f in _scan.read(sessions.SESSIONS) if f.get("id")]


def _lands(tasks):
    """{number: {to_land, land_word, land_at, to_try}} of the open tasks whose branch waits to land (landing.py)"""
    try:
        ahead = worktree.waiting()
        counts = landing.repo_counts()
    except (OSError, ValueError):
        return {}
    lists = {l["id"]: l for l in store.lists()}
    out = {}
    for t in tasks:
        got = ahead.get(t.get("number") or 0)
        if got and not t["done"]:
            # One entry per repo whose branch waits (#4212); the page shows the first's word
            fields = landing.waiting_fields(lists.get(t["list"]), got, counts.get(t["number"], 1) > 1)
            out[str(t["number"])] = {k: fields[k] for k in ("to_land", "land_word", "land_at", "to_try")}
    return out


def _run(st):
    """A run's state (runs.state) as Status.js reads it: what it asks only by its tool and time, not its input (a
    command, a file's text), which the page reads from the session itself when it shows the question"""
    ask = st.get("ask") or None
    return {"running": bool(st.get("running")), "queued": st.get("queued") or 0, "status": st.get("status") or "",
            "message": st.get("message") or "", "at": st.get("at") or 0, "started": st.get("started") or 0,
            "ask": {"tool": ask.get("tool", ""), "at": ask.get("at", 0)} if isinstance(ask, dict) else None,
            "background": st.get("background") or [], "waits": bool(st.get("waits")), "waitedOut": st.get("waitedOut") or 0}


def _last(sid):
    """(last, before): work.last_lines', ("", "") when the transcript can't be read"""
    import work     # here: it reads Claude's transcripts, which only this needs
    try:
        return work.last_lines(_Task(sid))
    except (OSError, ValueError):
        return "", ""


def _uncommitted(tasks, said):
    """{uid: {count, folder, files}} of the open tasks whose run left its files uncommitted in the project's own
    folder (#4303, Tasks' uncommitted.py): Status.js shows them Uncommitted, not Ready"""
    import uncommitted   # here: as work, it reads transcripts and runs git, which only this needs
    out = {}
    for t in tasks:
        uid = t["uid"]
        if t["done"] or not t.get("session"):
            continue
        last = said.get(uid, ("", ""))[0]
        if not (t.get("ready_at") or last.lstrip("*_ ").startswith("✅")):
            continue        # the cheap test first: of() reads the task's file only for these
        try:
            _, _, task = store.find(uid)
            got = uncommitted.of(task, last)
        except (OSError, ValueError):
            continue
        if got:
            out[uid] = got
    return out


def _quick():
    """Tasks' quick tasks (#4493: a notification put off with Later, a step of the user's own) as the cache every
    change rewrites has them (quick.CACHE), with only what a row shows: no argv, which is the desktop's. They live on
    this computer alone (the Hub doesn't carry them), so the app with the computer off has none and no such view"""
    try:
        rows = json.loads(quick.CACHE.read_text()).get("rows") or []
    except (OSError, ValueError, AttributeError):
        return []
    out = []
    for r in rows:
        if not isinstance(r, dict) or not r.get("id"):
            continue
        task = r.get("task") if isinstance(r.get("task"), dict) else None
        out.append({"id": r["id"], "kind": r.get("kind") or "", "title": str(r.get("title") or "")[:200],
                    "body": str(r.get("body") or "").split("\n")[0][:200],
                    "app": str((r.get("app") or {}).get("name") or "") if isinstance(r.get("app"), dict) else "",
                    "task": {"number": task.get("number"), "title": str(task.get("title") or "")} if task else None,
                    "until": r.get("until") or "", "icon": str(r.get("icon") or "")[:60]})
    return out


def live(tasks):
    """The live part for these tasks (taskview's rows): {sessions, runs, seen, last, last_before, lands}"""
    sids = {t["session"] for t in tasks if t.get("session")}
    every = runs.every()
    marks = seen.every()
    said = {t["uid"]: _last(t["session"]) for t in tasks if t.get("session") and not t["done"]}
    return {
        "sessions": [s for s in _sessions() if s["id"] in sids],
        "runs": {sid: _run(st) for sid, st in every.items() if sid in sids},
        "seen": {t["uid"]: marks[t["uid"]] for t in tasks if t["uid"] in marks},
        # Claude's last line under an open task's title (Status.subline), as `list --json` has it, and the line
        # before it, which the row shows in place of a closing "✅ Valmis: #N" (#4295)
        "last": {uid: lines[0] for uid, lines in said.items() if lines[0]},
        "last_before": {uid: lines[1] for uid, lines in said.items() if lines[1]},
        "lands": _lands(tasks),
        "uncommitted": _uncommitted(tasks, said),
        "quick": _quick(),
    }


class Live:
    """GET /api/tasks/live on this computer, for the tasks the view (taskview.Files) has now"""

    def __init__(self, files):
        self.files = files
        self.kept = (0.0, None)
        self.turn = 0           # forget()'s count: an answer begun before it isn't kept after it

    def read(self):
        (at, got), turn = self.kept, self.turn
        if got is None or time.monotonic() - at > KEEP:
            got = live(self.files.read()["tasks"])
            if turn == self.turn:
                self.kept = (time.monotonic(), got)
        return got

    def forget(self):
        """A task was landed, its plan accepted or its due moved from the page: the next look reads it. The answer kept
        for the moment still had the branch waiting, and the page's Land came back with it (#6199)"""
        self.turn += 1
        self.kept = (0.0, None)

    def quick_done(self, qid):
        """POST /api/tasks/quick/ID/done, the view's ✓: `tasks quick done`, as the desktop's (its undo and signals are
        Tasks', a step's tick its task's). What the command answered"""
        import taskruns
        if not QID.fullmatch(str(qid)):
            raise ValueError("No such quick task")
        if not taskruns.TASKS:
            raise ValueError("Tasks isn't installed")
        got = taskruns._call([taskruns.TASKS, "quick", "done", "--json", "--", qid], timeout=20)
        self.forget()                   # the next look reads it gone
        return got if isinstance(got, dict) else {}


class Demo:
    """The demo's: one task's turn running, one asking, one replied and not read, one waiting to land"""

    def __init__(self, files):
        self.files = files
        self.cleared = set()        # quick tasks ✓ here: the computer's own untouched

    def forget(self):
        """Nothing is kept: each look reads the demo's files"""

    def quick_done(self, qid):
        self.cleared.add(str(qid))
        return {"id": str(qid), "done": True}

    def read(self):
        now = int(time.time() * 1000)
        by = {t["number"]: t for t in self.files.read()["tasks"] if t.get("number")}
        sid = lambda n: (by.get(n) or {}).get("session") or ""
        got = {"sessions": [], "runs": {}, "seen": {}, "last": {}, "last_before": {}, "lands": {},
               "quick": [{"id": "demo-q1", "kind": "later", "title": "Anna: the offer", "app": "Mail",
                          "body": "Can you look at it today?", "task": None, "until": "", "icon": "mail"}]}
        for n, run, last in ((4102, {"running": True, "started": now - 340_000}, "Reading Mail's sync code"),
                             (4105, {"running": True, "ask": {"tool": "Bash", "at": now - 60_000}}, ""),
                             (4101, {"running": False, "status": "done", "at": now - 900_000},
                              "The notes are in RELEASE.md: have a look.")):
            if sid(n):
                got["runs"][sid(n)] = dict({"queued": 0, "message": "", "background": []}, **run)
                if last:
                    got["last"][by[n]["uid"]] = last
        if 4104 in by:
            got["quick"].append({"id": "demo-q2", "kind": "step", "title": "Restart Quickshell", "app": "", "body": "",
                                 "task": {"number": 4104, "title": by[4104]["title"]}, "until": "", "icon": "terminal"})
        if 4104 in by and 4104 not in self.files.landed:
            got["lands"]["4104"] = {"to_land": 2, "land_word": "Land", "land_at": now - 1_800_000, "to_try": True}
        got["quick"] = [q for q in got["quick"] if q["id"] not in self.cleared]
        return got
