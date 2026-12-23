"""Today's review gathered (#3287): the day's events, tasks, unread mail, Inbox and the Claude sessions waiting, read from
the commands that already have them, as one JSON: `today --json`, the window's Store, the invitation and Claude's
suggestions all read this. No data of its own and nothing kept.

Each source is its app's command, run side by side with a time limit, so one slow source doesn't hold the others:
  events    calendar events TODAY TOMORROW --json     (Calendar)
  tasks     tasks list --view today --json            (Tasks: overdue and due today)
  needs     tasks list --view open --json             (Tasks' Needs you: ready, waiting for you, a plan to accept)
  mail      nightmail unread N                        (Mail: unread threads in the inboxes)
  inbox     nightdrive inbox list --json --unread     (Inbox)
  sessions  nightdrive signals state session.status --json   (the sessions bar's look, through the bus)
A source whose command isn't installed is missing from "sources" (the window hides its section); one that failed is
in "errors" with why, and its section says so.
"""
import concurrent.futures
import datetime
import json
import os
import shutil
import subprocess

TIMEOUT = 8          # s for one source: khal's first read of a month is the slowest
MAIL_MAX = 8         # unread threads shown; the total is counted anyway
INBOX_MAX = 8
NOTE_MAX = 0         # tasks' notes left out: titles are what the review shows
SESSION_SHOWN = ("asking", "waiting", "done")   # a session working or ended needs nothing from you


def env():
    """~/.local/bin first: a rule's runner and the compositor may start us without it."""
    e = dict(os.environ)
    local = os.path.expanduser("~/.local/bin")
    if local not in e.get("PATH", "").split(":"):
        e["PATH"] = local + ":" + e.get("PATH", "/usr/bin:/bin")
    return e


def run_json(argv, e):
    p = subprocess.run(argv, env=e, capture_output=True, text=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        lines = (p.stderr or p.stdout).strip().splitlines()
        raise RuntimeError(lines[-1] if lines else f"exit {p.returncode}")
    return json.loads(p.stdout or "null")


# --- each source: its command's output → the review's rows ----------------------------------------------------------

def events(out):
    keep = ("uid", "calendar", "calendar_name", "color", "title", "start", "end", "all_day", "location")
    rows = []
    for ev in (out or {}).get("events", []):
        r = {k: ev.get(k) for k in keep}
        r["meeting"] = (ev.get("meeting") or {}).get("url", "")
        rows.append(r)
    # All-day first, then by start: as the clock menu's Today lists them
    rows.sort(key=lambda r: (not r["all_day"], r["start"] or ""))
    return rows


def task_row(t):
    return {"number": t.get("number"), "id": t.get("id"), "title": t.get("title", ""), "due": t.get("due") or "",
            "due_label": t.get("due_label") or "", "overdue": bool(t.get("overdue")), "list": t.get("list", ""),
            "priority": t.get("priority") or "", "kind": t.get("kind") or ""}


def tasks(out):
    # Needs you's own go there, not twice (needs)
    return [task_row(t) for t in (out or {}).get("tasks", []) if not needs_now(t)]


def now_text():
    """cli.py's now, "YYYY-MM-DDTHH:MM", local"""
    return datetime.datetime.now().strftime("%Y-%m-%dT%H:%M")


def later(t, now):
    """Its due is ahead (Tasks' Status.js later): a day after today's, or a time after now's"""
    due = t.get("due") or ""
    if not due:
        return False
    return due > now[:10] if len(due) <= 10 else due[:16] > now[:16]


def needs_now(t, now=None):
    """Its Needs you state now: one whose due is ahead waits out of Needs you till then, as Tasks' own (Status.js
    held, #4487), and today's tasks show it instead when that is today"""
    return "" if later(t, now or now_text()) else needs_state(t)


def needs_state(t):
    if t.get("plan_ready"):
        return "plan"
    if t.get("ready"):
        return "ready"
    if t.get("waiting"):
        return "waiting"
    return ""


def needs(out):
    rows = []
    for t in (out or {}).get("tasks", []):
        s = needs_now(t)
        if s:
            rows.append({**task_row(t), "state": s, "why": t.get("waiting") or ""})
    # What waits for an answer first, then what is ready to look at
    order = {"waiting": 0, "plan": 1, "ready": 2}
    rows.sort(key=lambda r: order[r["state"]])
    return rows


def quick(out):
    """Quick tasks (Tasks' quick.py, #4493): a notification put off with Later, a step of the user's own; the held
    ones (a task due later) are already left out by the list"""
    rows = []
    for r in (out or {}).get("rows", []):
        task = r.get("task") or {}
        source = f"#{task.get('number')} {task.get('title', '')}" if r.get("kind") == "step" else \
            (r.get("app") or {}).get("name", "")
        rows.append({"id": r["id"], "kind": r.get("kind", ""), "title": r.get("title", ""), "source": source,
                     "cmd": r.get("cmd", ""), "icon": r.get("icon", "")})
    return rows


def mail(out):
    out = out or {}
    keep = ("id", "date", "authors", "subject", "messages")
    threads = [{k: th.get(k) for k in keep} for th in out.get("threads", [])[:MAIL_MAX]]
    for th in threads:
        th["message"] = newest_message(th["id"])
    return {"total": out.get("total", len(out.get("threads", []))), "note": out.get("note") or "", "threads": threads}


def newest_message(thread):
    """The thread's newest message id, which `nightmail show` opens (Mail opens a message, not a thread); "" when
    notmuch can't say, and the row opens Mail as it is."""
    if not thread or not shutil.which("notmuch"):
        return ""
    try:
        p = subprocess.run(["notmuch", "search", "--output=messages", "--sort=newest-first", "--limit=1", thread],
                           capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    line = p.stdout.split("\n")[:1]     # not splitlines: an id may hold what it cuts at (Mail's ids.printed)
    return line[0][3:] if p.returncode == 0 and line and line[0].startswith("id:") else ""


def inbox(out):
    msgs = (out or {}).get("messages", [])
    rows = [{"id": m.get("id"), "title": m.get("title", ""), "at": m.get("at", ""),
             "from": (m.get("from") or {}).get("name", ""), "task": m.get("task")} for m in msgs]
    return {"unread": len(rows), "messages": rows[:INBOX_MAX]}


def sessions(out):
    rows = []
    for s in (out or {}).get("signals", []):
        d = s.get("data") or {}
        if d.get("status") in SESSION_SHOWN:
            rows.append({"id": d.get("id", ""), "name": d.get("name", ""), "task": d.get("task") or 0,
                         "dir": d.get("dir", ""), "window": d.get("window", ""), "status": d["status"],
                         "ts": s.get("ts", 0)})
    order = {"asking": 0, "waiting": 1, "done": 2}
    rows.sort(key=lambda r: (order[r["status"]], -r["ts"]))
    return rows


# --- all of them ----------------------------------------------------------------------------------------------------

def sources(day):
    """name → (the command that must be installed, argv, shape)."""
    tomorrow = (datetime.date.fromisoformat(day) + datetime.timedelta(days=1)).isoformat()
    return {
        "events": ("calendar", ["calendar", "events", day, tomorrow, "--json"], events),
        "tasks": ("tasks", ["tasks", "list", "--view", "today", "--json", "--note-chars", str(NOTE_MAX)], tasks),
        "needs": ("tasks", ["tasks", "list", "--view", "open", "--json", "--note-chars", str(NOTE_MAX)], needs),
        "quick": ("tasks", ["tasks", "quick", "list", "--json"], quick),
        "mail": ("nightmail", ["nightmail", "unread", str(MAIL_MAX)], mail),
        "inbox": ("inbox", ["nightdrive", "inbox", "list", "--json", "--unread", "--limit", "0"], inbox),
        "sessions": ("nightdrive", ["nightdrive", "signals", "state", "session.status", "--json"], sessions),
    }


def gather(day=None, only=None):
    day = day or datetime.date.today().isoformat()
    e = env()
    todo = {k: v for k, v in sources(day).items() if (only is None or k in only) and shutil.which(v[0], path=e["PATH"])}
    out = {"date": day, "now": datetime.datetime.now().strftime("%Y-%m-%dT%H:%M"), "sources": sorted(todo),
           "errors": {}}
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(todo) or 1) as pool:
        futures = {k: pool.submit(run_json, argv, e) for k, (_, argv, _) in todo.items()}
        for k, f in futures.items():
            try:
                out[k] = todo[k][2](f.result())
            except subprocess.TimeoutExpired:
                out["errors"][k] = f"no answer in {TIMEOUT} s"
            except (RuntimeError, OSError, ValueError, AttributeError, TypeError) as err:
                out["errors"][k] = str(err) or type(err).__name__
    return out


def counts(g):
    """How much the day has, for the invitation's line and the sidebar's counts."""
    return {"events": len(g.get("events") or []), "tasks": len(g.get("tasks") or []),
            "needs": len(g.get("needs") or []), "quick": len(g.get("quick") or []),
            "mail": (g.get("mail") or {}).get("total", 0),
            "inbox": (g.get("inbox") or {}).get("unread", 0),
            "sessions": len([s for s in g.get("sessions") or [] if s["status"] != "done"])}


# A failed source's name in the summary; tasks' three parts are one command's
UNREAD = {"events": "calendar", "tasks": "tasks", "needs": "tasks", "quick": "tasks", "mail": "mail",
          "inbox": "Inbox", "sessions": "sessions"}


def summary(g):
    """'3 events · 5 tasks · 12 unread': what there is, nothing for an empty part. A part that couldn't be read is said,
    not counted as none: the morning's line was "A clear day" with every source failing (#4796)."""
    c = counts(g)
    parts = []
    for key, one, many in (("events", "event", "events"), ("tasks", "task", "tasks"),
                           ("needs", "needs you", "need you"), ("quick", "quick task", "quick tasks"),
                           ("mail", "unread", "unread"),
                           ("inbox", "in Inbox", "in Inbox"), ("sessions", "session waiting", "sessions waiting")):
        n = c[key]
        if n:
            parts.append(f"{n} {one if n == 1 else many}")
    failed = list(dict.fromkeys(UNREAD.get(k, k) for k in g.get("errors") or {}))
    if failed:
        parts.append(("couldn't read " if parts else "Couldn't read ") + ", ".join(failed))
    return " · ".join(parts) or "A clear day"
