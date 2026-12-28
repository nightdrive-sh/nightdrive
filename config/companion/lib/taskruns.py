"""Tasks' runs as Companion's tiles (#3919): Do task, tasks_run and a project's PM run inside Tasks as `claude -p`
turns, with no terminal window. claude-sessions lists them after the windows' sessions (its rows from `tasks runs
--sessions --json`: address "", `task` its number, or `project` for a PM), with `title`, `list` and `ask` (what the
turn waits to be allowed, or asks with choices: plugins/tasks/lib/runs_bar.py).

Everything done to one goes through the `tasks` command, never Tasks' files: a message is `tasks say N` (the next
turn, or the running one's next step), Stop `tasks stop N`, an answer `tasks permit --request ASK N allow|session|deny [--answer …]`, its conversation
`tasks thread N` (the whole transcript, #3917); a PM's the same through `tasks pm ACTION LIST`. Its tile's tap opens
the task (or the project) in Tasks on the desktop, as the sessions bar's click does.
"""
import json
import os
import re
import shutil
import subprocess
import threading
from collections import OrderedDict

import permission
import transcript

HOME = os.path.expanduser("~")
# Where link.sh links it, not only PATH: a service's PATH may lack ~/.local/bin (#3891)
TASKS = next((p for p in (f"{HOME}/.local/bin/tasks",) if os.access(p, os.X_OK)), None) or shutil.which("tasks") or ""
PREFIX = "run-"                    # a run's id in the state: its session's id after it (a window's is 0x…)
SID = re.compile(r"[A-Za-z0-9-]{1,64}")
SHOWN = 160                        # characters of what a permission request runs, on its tile
KEYS = ("command", "file_path", "notebook_path", "url", "pattern", "query", "description", "prompt", "skill")
QUICK = {"command", "description", "timeout"}   # a Bash request with no more than these shows all it allows
ASK = "AskUserQuestion"
LONG = transcript.LONG             # characters of one text in its view
UNDO_MAX = 100                     # undos in one added card's Undo (a run adds a few dozen at most)
THREADS_KEPT = 16                  # runs' threads kept for the view, the most recently asked (one can be long)
MAX_INPUT = 200_000                # characters of an input shown for Review: past it, Deny alone (runs_bar.MAX_ASK)


class Run:
    """What a tile's actions need: the task's number, or the PM's project (its list's name)."""

    def __init__(self, row):
        self.sid = str(row.get("id", ""))
        self.task = int(row.get("task") or 0)
        self.project = str(row.get("project") or "")
        self.transcript = row.get("transcript") or ""

    def argv(self, action, *rest):
        if not TASKS:
            raise ValueError("Tasks isn't installed")
        if self.task:
            return [TASKS, action, "--json", str(self.task), *rest]
        return [TASKS, "pm", action, "--json", self.project, *rest]


def run_of(row):
    """A Run for a row of Tasks' (no window; a task's number or a project), or None"""
    if row.get("address") or not SID.fullmatch(str(row.get("id", ""))):
        return None
    if not row.get("task") and not row.get("project"):
        return None
    return Run(row)


def _call(argv, timeout=20):
    # The phone's taps are the user's: Tasks takes a `tasks done` from a Claude session's environment (one that
    # started this server) for Claude's, which only marks the task ready (#4054)
    env = dict(os.environ, NIGHTDRIVE_TASKS_BY="user")
    out = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL, env=env)
    if out.returncode != 0:
        said = (out.stderr or out.stdout).strip().splitlines()
        raise ValueError(said[-1] if said else "Tasks said no")
    return json.loads(out.stdout) if out.stdout.strip() else {}


def _what(tool, given):
    for k in KEYS:
        v = given.get(k)
        if isinstance(v, str) and v.strip():
            v = " ".join(v.split())
            v = v.replace(HOME, "~", 1) if v.startswith(HOME) else v
            return v if len(v) <= SHOWN else v[:SHOWN - 1] + "…"
    return ""


def permission_of(ask):
    """The state's `permission` for what a run waits to be allowed (not a question), or None. Allow sits beside a
    short Bash command alone; anything else has Review, the input whole first (permission.fields), as a window's."""
    if not isinstance(ask, dict) or ask.get("tool") == ASK or not SID.fullmatch(str(ask.get("id", ""))):
        return None
    tool, given = str(ask.get("tool") or "a tool"), ask.get("input") if isinstance(ask.get("input"), dict) else {}
    # too long to show (the row dropped it; the fresh ask, for an answer, has it whole): the same Deny alone either way
    big = bool(ask.get("big")) or len(json.dumps(given, ensure_ascii=False)) > MAX_INPUT
    cmd = given.get("command")
    quick = (tool == "Bash" and isinstance(cmd, str) and set(given) <= QUICK and "\n" not in cmd
             and len(cmd) <= SHOWN and not big)
    # session: what Allow for this session would let through for the rest of it (Tasks' ask names it, #4956, #4980),
    # only where Allow is offered; written as permission.visible shows it, so nothing in it hides
    kind = " ".join(permission.visible(str(ask.get("session") or ""))[0].split()) if not big else ""   # visible first: a U+2028 isn't a space
    kind = kind if len(kind) <= SHOWN else kind[:SHOWN - 1] + "…"
    return {"tool": tool, "what": _what(tool, given), "request": ask["id"], "allow": not big,
            "review": not big and not quick, **({"session": kind} if kind else {})}


def question_of(ask):
    """The state's `question` for a question with choices a run asks, or None"""
    if not isinstance(ask, dict) or ask.get("tool") != ASK or not SID.fullmatch(str(ask.get("id", ""))):
        return None
    out = []
    for x in ((ask.get("input") or {}).get("questions") or []):
        if isinstance(x, dict) and x.get("question"):
            out.append({"question": str(x["question"]), "header": str(x.get("header") or ""),
                        "multiSelect": x.get("multiSelect") is True,
                        "options": [{"label": str(o.get("label", "")), "description": str(o.get("description") or "")}
                                    for o in x.get("options") or [] if isinstance(o, dict) and o.get("label")]})
    return {"request": ask["id"], "questions": out} if out else None


def tile(row):
    """(state, name, project, permission, question) of a run's row: busy is working; an ask a permission request or a
    question; else waiting, its turn ended (idle)"""
    ask = row.get("ask")
    perm, question = permission_of(ask), question_of(ask)
    state = "permission" if perm else "working" if row.get("status") == "busy" else "waiting"
    n, title = int(row.get("task") or 0), str(row.get("title") or "")
    name = f"#{n} {title}" if n and title else str(row.get("name") or "")
    return state, name, str(row.get("list") or row.get("project") or "Tasks"), perm, question


def fresh_ask(run):
    """What the run asks now (`tasks runs --json`, by its session), for an answer to check it names this request"""
    try:
        got = _call([TASKS, "runs", "--json"], timeout=10) if TASKS else {}
    except (ValueError, OSError, subprocess.SubprocessError):
        return None
    return (got.get(run.sid) or {}).get("ask") if isinstance(got, dict) else None


def fields(ask, request):
    """Its input whole for Review (permission.fields), or None for another request"""
    if not ask or ask.get("id") != request or not isinstance(ask.get("input"), dict):
        return None
    return permission.fields(ask["input"])


def say(run, text):
    text = text.strip()
    if not text:
        raise ValueError("Nothing to say")
    _call(run.argv("say", "--", text))      # "--": words that begin with a dash aren't an option


def stop(run):
    _call(run.argv("stop"))


SESSION = "session"     # allow's third value: Allow for this session (Tasks' runs.SESSION, #4956)


def permit(run, allow, request, chosen=()):
    """Allow or Deny the request the page showed; allow SESSION: Allow for this session (the kind its ask's session
    names, which Tasks refuses for an ask without one). chosen: a question's answers, one per question in order. Tasks
    refuses it when the run asks another by now: it may have gone on since fresh_ask (#4777)"""
    if not SID.fullmatch(str(request or "")):
        raise ValueError("It no longer asks")
    extra = [f"--request={request}"] + [f"--answer={c}" for c in chosen]      # =: an answer that begins with a dash stays an answer
    word = SESSION if allow == SESSION else "allow" if allow else "deny"
    if run.task:
        _call([TASKS, "permit", "--json", *extra, str(run.task), word])
    else:
        _call([TASKS, "pm", "permit", "--json", *extra, run.project, word])


def task(n):
    """{number, title, done, waits} of task N (`tasks show`), for a Done button on its run's view or an Inbox
    message's. waits: what its Done asks about first (#4303), its run's files uncommitted or why it waits"""
    if not TASKS:
        raise ValueError("Tasks isn't installed")
    got = _call([TASKS, "show", "--json", str(_number(n))], timeout=10)
    waits = [str(w)[:300] for w in got.get("waits") or [] if isinstance(w, str)]
    return {"number": int(got.get("number") or 0), "title": str(got.get("title") or ""), "done": bool(got.get("done")),
            "waits": waits}


def mark(n, done, anyway=False):
    """Task N done (`tasks done`) or back among the open ones (`tasks undone`, the undo), as Tasks' own tick: its undo
    and signals are Tasks'. Already so is no error: another device or the window may have ticked it meanwhile.
    anyway: the page asked about what still waits (task()'s waits, #4303) and the user said yes"""
    if task(n)["done"] != done:
        _call([TASKS, "done" if done else "undone", "--json", *(["--anyway"] if done and anyway else []), str(_number(n))])


def _cut(lines):
    """A thread's lines as the page takes them: dicts only, each text at most LONG characters (yours keeps the marks of its
    files past them, transcript.cut). A line's "whole" is the desktop's, to change or send again (#6111): not sent"""
    lines = [{k: v for k, v in l.items() if k != "whole"} for l in lines or [] if isinstance(l, dict)]
    return [dict(l, text=transcript.cut(l["text"]) if l.get("role") == "user" else l["text"][:LONG])
            if len(l.get("text", "")) > LONG else l
            for l in lines]


def task_thread(n):
    """Task N's conversation for its page in the Tasks view (#4199): `tasks thread N`, {number, session, thread}"""
    if not TASKS:
        raise ValueError("Tasks isn't installed")
    got = _call([TASKS, "thread", "--json", str(_number(n))], timeout=30)
    got = got if isinstance(got, dict) else {}
    return {"number": int(got.get("number") or 0), "session": str(got.get("session") or ""),
            "thread": _cut(got.get("thread"))}


def task_say(n, text):
    """A message to task N's session from its page (#4199), as Tasks' own field: `tasks say N` (the next turn, kept
    while one runs; a task with no session gets one started with it; a done one is opened again)"""
    text = str(text or "").strip()
    if not text:
        raise ValueError("Nothing to say")
    if not TASKS:
        raise ValueError("Tasks isn't installed")
    got = _call([TASKS, "say", "--json", str(_number(n)), "--", text])
    return {"queued": bool(got.get("queued")), "reopened": bool(got.get("reopened"))}


def pm_thread(ref):
    """A project manager's conversation for its page in the Tasks view (#4982): `tasks pm show LIST`, as the desktop's
    PmPane reads it. {list, id, name, session, thread}: no session yet is an empty thread (a line written starts one)"""
    if not TASKS:
        raise ValueError("Tasks isn't installed")
    got = _call([TASKS, "pm", "show", "--json", _list(ref)], timeout=30)
    got = got if isinstance(got, dict) else {}
    return {"list": str(got.get("list") or ""), "id": str(got.get("id") or ""), "name": str(got.get("name") or ""),
            "session": str(got.get("session") or ""), "thread": _cut(got.get("thread"))}


def pm_say(ref, text):
    """A message to a project's manager from its page (#4982), as PmPane's field: `tasks pm say LIST` (kept while a
    turn runs, else a turn; the first one starts its session in the project's folder)"""
    text = str(text or "").strip()
    if not text:
        raise ValueError("Nothing to say")
    if not TASKS:
        raise ValueError("Tasks isn't installed")
    got = _call([TASKS, "pm", "say", "--json", _list(ref), "--", text], timeout=60)
    got = got if isinstance(got, dict) else {}
    return {"queued": bool(got.get("queued")), "session": str(got.get("session") or "")}


def task_act(n, what):
    """A task page's buttons that are the computer's (#4199), as the desktop page's: accept its plan (`tasks accept`),
    land its branch (`tasks land --ready`, Land's own call: it is Ready after) or Later (`tasks snooze`, the
    notification's: an hour on, or tomorrow for a day without a time). What the command answered"""
    argv = {"accept": ["accept", "--json"], "land": ["land", "--json", "--ready"], "later": ["snooze", "--json"]}.get(what)
    if not argv:
        raise ValueError("No such request")
    if not TASKS:
        raise ValueError("Tasks isn't installed")
    got = _call([TASKS, *argv, str(_number(n))], timeout=120 if what == "land" else 20)
    return got if isinstance(got, dict) else {}


def task_do(n):
    """An added card's Do task (#4484, Tasks' AddedCard): `tasks start`, a new session's first turn, only for an open
    task with no session yet, as the desktop's card offers it: a running one's would stop it"""
    if not TASKS:
        raise ValueError("Tasks isn't installed")
    got = _call([TASKS, "show", "--json", str(_number(n))], timeout=10)
    if got.get("done") or got.get("session"):
        raise ValueError(f"#{n} has a session already: open it" if got.get("session") else f"#{n} is done")
    got = _call([TASKS, "start", "--json", str(_number(n))], timeout=60)
    return {"number": int(got.get("number") or n)}


def undo_added(sids):
    """An added card's Undo (#4484): each task's own undo (`tasks restore`, the snapshot its add left), newest first as
    the page sends them, as the desktop's Undo takes them back. Stops at the first refused: what it says"""
    sids = [s for s in sids if isinstance(s, str)][:UNDO_MAX] if isinstance(sids, list) else []
    if not sids or not all(re.fullmatch(r"[0-9a-f]{1,64}", s) for s in sids):
        raise ValueError("Nothing to undo")
    if not TASKS:
        raise ValueError("Tasks isn't installed")
    for s in sids:
        _call([TASKS, "restore", "--json", s])
    return {"undone": len(sids)}


def _number(n):
    """A task's number, only digits: nothing else reaches the command line"""
    if not re.fullmatch(r"[0-9]{1,9}", str(n)) or int(n) <= 0:
        raise ValueError("No such task")
    return int(n)


def _list(ref):
    """A project's list id as the page has it (its folder's name): a word, dots and dashes, never an option"""
    ref = str(ref or "")
    if not re.fullmatch(r"[^\W_][\w.-]{0,79}", ref):
        raise ValueError("No such project")
    return ref


class Demo:
    """The demo's tasks: ticked here only, the computer's Tasks untouched"""

    def __init__(self, view=None):
        self.done = set()
        self.said = {}          # number: its thread, with what was said here
        self.view = view        # the demo's Tasks view (taskview_demo), which an added card's Do task and Undo change

    def task(self, n):
        return {"number": _number(n), "title": f"Demo task #{_number(n)}", "done": _number(n) in self.done, "waits": []}

    def mark(self, n, done, anyway=False):
        (self.done.add if done else self.done.discard)(_number(n))

    def task_thread(self, n):
        n = _number(n)
        lines = self.said.setdefault(n, [dict(l) for l in DEMO_THREADS.get(n, [])])
        return {"number": n, "session": f"demo-session-{n}" if n in DEMO_THREADS else "", "thread": lines}

    def task_act(self, n, what):
        n = _number(n)
        if self.view and what in ("land", "later", "accept"):
            self.view.act(n, what)
        if what == "land":
            return {"number": n, "landed": True, "base": "dev", "commits": ["demo"]}
        if what == "later":
            return {"number": n, "due_label": "In an hour"}
        if what == "accept":
            return {"number": n}
        raise ValueError("No such request")

    def task_do(self, n):
        if self.view:
            self.view.start(_number(n))
        return {"number": _number(n)}

    def undo_added(self, sids):
        # The demo's undos are the tasks' numbers (DEMO_THREADS' added cards): each such task goes from the demo's view
        for s in sids or []:
            if self.view and s in self.view.befores:
                self.view.restore(s)                    # an edit's (the Today view, #6026)
            elif self.view and re.fullmatch(r"[0-9]{1,9}", str(s)):
                self.view.forget(int(s))
        return {"undone": len(sids or [])}

    def pm_thread(self, ref):
        ref = _list(ref)
        lines = self.said.setdefault("pm:" + ref, [dict(l) for l in DEMO_PM])
        return {"list": ref.capitalize(), "id": ref, "name": f"{ref.capitalize()} PM", "session": "demo-pm", "thread": lines}

    def pm_say(self, ref, text):
        text = str(text or "").strip()
        if not text:
            raise ValueError("Nothing to say")
        self.pm_thread(ref)["thread"].append({"role": "user", "kind": "text", "text": text})
        return {"queued": False, "session": "demo-pm"}

    def task_say(self, n, text):
        text = str(text or "").strip()
        if not text:
            raise ValueError("Nothing to say")
        self.task_thread(n)["thread"].append({"role": "user", "kind": "text", "text": text})
        return {"queued": False, "reopened": False}


def _added(*tasks):
    """An added card's line as Tasks' added_card.card makes it (#4481), its undos the tasks' numbers (Demo.undo_added)"""
    items = [{"id": f"demo-{n}", "number": n, "title": t, "undo": str(n)} for n, t in tasks]
    text = (f"Task added: #{tasks[0][0]} {tasks[0][1]}" if len(tasks) == 1
            else f"{len(tasks)} tasks added: " + ", ".join(f"#{n}" for n, _ in tasks))
    return {"role": "assistant", "kind": "added", "text": text, "from": {"kind": "added", "tasks": items}}


# The demo's conversations (taskview_demo's tasks with a session), as `tasks thread --json` has them
# The demo's project manager (Demo.pm_thread), the same for each project
DEMO_PM = [
    {"role": "user", "kind": "text", "text": "Where do we stand with 0.7?"},
    {"role": "assistant", "kind": "text", "text": "- **Done:** #4101's release notes are drafted.\n- **Running:** #4102.\n"
                                                  "- **Waits for you:** nothing."},
]

DEMO_THREADS = {
    4101: [
        {"role": "user", "kind": "text", "text": "Do task #4101: Release notes for 0.7"},
        {"role": "assistant", "kind": "text", "text": "I'll gather the release lines from the task first."},
        {"role": "assistant", "kind": "tool", "text": "Bash: tasks show 3706", "status": "ok"},
        {"role": "assistant", "kind": "tool", "text": "Read: RELEASING.md", "status": "ok"},
        {"role": "assistant", "kind": "tool", "text": "Bash: tasks add --kind bug \"Deck: the queue skips…\"", "status": "ok"},
        {"role": "assistant", "kind": "tool", "text": "Bash: tasks add --kind idea \"Idea: Tasks on the watch\"", "status": "ok"},
        _added((4112, "Deck: the queue skips a song after a seek"), (4113, "Idea: Tasks on the watch")),
        {"role": "assistant", "kind": "text", "text": "Two things the notes brought up are tasks of their own now."},
        {"role": "assistant", "kind": "tool", "text": "Bash: tasks add --list home \"Pay the electricity bill\"", "status": "ok"},
        _added((4109, "Pay the electricity bill")),
        {"role": "assistant", "kind": "text", "text": "The notes are drafted in **docs/releases/0.7.0.md**:\n\n"
         "- Tasks in Companion, with the computer off\n- Mail's threads keep their order\n\n"
         "Do you want the picture from the last release reused, or a new one?"},
    ],
    4102: [
        {"role": "user", "kind": "text", "text": "Do task #4102: Mail: threads lose their order after a sync"},
        {"role": "assistant", "kind": "text", "text": "Reproducing it with a sync of the test account."},
        {"role": "assistant", "kind": "tool", "text": "Bash: mail sync --account test", "status": "ok"},
        {"role": "assistant", "kind": "tool", "text": "Grep: sort_key", "status": "running"},
    ],
    4111: [
        {"role": "user", "kind": "text", "text": "Do task #4111: Docs: the Tasks view in Companion"},
        {"role": "assistant", "kind": "tool", "text": "Edit: docs/companion.md", "status": "ok"},
        {"role": "assistant", "kind": "text", "text": "Done: docs/companion.md has the Tasks view's section, "
         "and the README links to it. Committed as `a1b2c3d`.\n\nThe website shows it once it is rebuilt:\n\n"
         "`tools/build.sh --ref dev --out site`\n\n- **What changed:** the Tasks view's section, its keys in "
         "`SHORTCUTS.md`.\n- **Not yet:** the pictures."},
    ],
}


def show(run):
    """The task (or the project, its PM beside it) in Tasks on the desktop: a run has no window to bring up"""
    if not TASKS:
        raise ValueError("Tasks isn't installed")
    argv = [TASKS, "task", str(run.task)] if run.task else [TASKS, "project", run.project]
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


# session id → (the transcript's mtime and size, the thread): the view asks every 2 s. The last THREADS_KEPT only:
# every run since the server started would stay in memory otherwise.
_threads = OrderedDict()
_threads_lock = threading.Lock()   # the server's threads share it


def thread(run):
    """Its conversation as the session's view takes it ([{role, kind, text, status?}]): `tasks thread N`, the whole
    transcript (#3917), or a PM's `tasks pm show`. Read again only when its transcript changed."""
    try:
        st = os.stat(run.transcript)
        key = (st.st_mtime_ns, st.st_size)
    except (OSError, TypeError):
        key = None
    with _threads_lock:
        kept = _threads.get(run.sid)
        if key and kept and kept[0] == key:
            _threads.move_to_end(run.sid)
            return kept[1]
    got = _call(run.argv("thread") if run.task else run.argv("show"), timeout=30)
    lines = _cut(got.get("thread") if isinstance(got, dict) else None)
    with _threads_lock:
        _threads[run.sid] = (key, lines)
        _threads.move_to_end(run.sid)
        while len(_threads) > THREADS_KEPT:
            _threads.popitem(last=False)
    return lines
