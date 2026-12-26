"""The Today view's review of the day (#6026, protocol.md › Today): GET /api/today, what the desktop's Today shows, from its
own command (`today show --json`, plugins/today/lib/gather.py), so the parts, their order and what is in them are the
window's here too. The page (web/todayview.js) takes the events from Calendar's answer (calendarview.py), which has
tomorrow's as well.

Cut to what a row shows: no folder, command or mail id. The mail's senders and subjects go only in this answer, straight
to the page: nothing here is written to the Hub (snapshot.py, calendarcopy.py), and the page keeps them in memory alone.
Claude's suggestions are the day's kept ones; asking for them is the desktop's.

The command asks each app in turn, so its answer is kept for KEEP seconds; ?fresh=1 (the page changed something) asks
anew. Without the Today plugin on the answer is {installed: false}: the page then shows what it has itself.
"""
import datetime as dt
import json
import os
import subprocess
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TODAY = REPO / "plugins/today/bin/today"
PLUGINS = Path(os.path.expanduser("~/.cache/nightdrive/plugins"))
KEEP = 20               # seconds
TIMEOUT = 40            # s: gather.py gives each app 8, side by side
TASK = ("id", "number", "title", "due", "overdue", "list")
WORDS = 300             # characters of a text at most


def text(v):
    return str(v or "")[:WORDS]


def rows(v):
    return [r for r in v if isinstance(r, dict)] if isinstance(v, list) else []


def task(t):
    return {k: t.get(k) for k in TASK} | {"title": text(t.get("title"))}


def cut(g):
    """The command's review as the page reads it"""
    mail, inbox, claude, settings = (g.get(k) if isinstance(g.get(k), dict) else {}
                                     for k in ("mail", "inbox", "suggestions", "settings"))
    return {
        "installed": True, "date": text(g.get("date")),
        "sources": [text(s) for s in g.get("sources") or []],
        "errors": {text(k): text(v) for k, v in (g.get("errors") or {}).items()},
        "tasks": [task(t) for t in rows(g.get("tasks"))],
        "needs": [task(t) | {"state": text(t.get("state")), "why": text(t.get("why"))} for t in rows(g.get("needs"))],
        "quick": [{k: text(q.get(k)) for k in ("id", "kind", "title", "source", "icon")} for q in rows(g.get("quick"))],
        "mail": {"total": int(mail.get("total") or 0),
                 "threads": [{k: text(m.get(k)) for k in ("date", "authors", "subject")} for m in rows(mail.get("threads"))]},
        "inbox": {"unread": int(inbox.get("unread") or 0),
                  "messages": [{k: text(m.get(k)) for k in ("id", "title", "at", "from")} for m in rows(inbox.get("messages"))]},
        "sessions": [{k: text(s.get(k)) for k in ("id", "name", "window", "status")} | {"task": s.get("task") or 0}
                     for s in rows(g.get("sessions"))],
        # Only while they are on there, as Settings has it
        "suggestions": [{"task": s.get("task"), "title": text(s.get("title")), "why": text(s.get("why"))}
                        for s in rows(claude.get("suggestions"))] if settings.get("suggest") else []}


class Computer:
    def __init__(self, plugins=PLUGINS, command=TODAY):
        self.plugins, self.command = Path(plugins), str(command)
        self.lock = threading.Lock()        # one run at a time: two devices asking at once share its answer
        self.kept = None                    # (when it was asked for, the day, the answer)

    def installed(self):
        try:
            return "today" in {line.strip() for line in self.plugins.read_text().splitlines()}
        except OSError:
            return False

    def fetch(self):
        got = subprocess.run([self.command, "show", "--json"], capture_output=True, text=True, timeout=TIMEOUT,
                             stdin=subprocess.DEVNULL)
        if got.returncode != 0:
            raise OSError((got.stderr or got.stdout).strip()[-WORDS:] or "Today didn't answer")
        g = json.loads(got.stdout or "null")
        if not isinstance(g, dict):
            raise ValueError("Today's answer isn't a review")
        return g

    def read(self, fresh=False):
        if not self.installed():
            return {"installed": False}
        came = time.monotonic()
        with self.lock:
            day = dt.date.today()
            # fresh: only an answer whose asking began after this request came has the change it was made for
            if self.kept and self.kept[1] == day and self.kept[0] >= (came if fresh else came - KEEP):
                return self.kept[2]
            asked = time.monotonic()
            answer = cut(self.fetch())
            self.kept = (asked, day, answer)
            return answer


def get(view, parts, query):
    """(status, body) for GET /api/today (server.py)"""
    if parts:
        return 404, {"error": "Not found"}
    try:
        return 200, view.read(fresh=(query.get("fresh") or [""])[0] == "1")
    except (OSError, ValueError, TypeError, subprocess.SubprocessError) as e:
        return 500, {"error": f"Today didn't answer: {text(e)}"}
