#!/usr/bin/env python3
"""Quick tasks (#4486, #4488): small things to come back to that are no task of their own. A link, not a note: each
opens exactly the thing it came from (a mail's thread, a task, a command to run), and goes once it is dealt with.

Two kinds, one list:
- later: a notification the user put off with its Later (#4490). A VTODO in the quick tasks' folder (store.is_quick:
  a vdir like a list's, so undo, the Hub and the merge take it as one, but no list: no project in the sidebar, Today or
  Companion), with what opens it: X-NIGHTDRIVE-QUICK-APP {name, entry, icon, wmclass}, -OPEN an argv, -CMD a command to
  run, -CLEAR the signal that says it was dealt with {topic, match} (#4492), -ICON the Lucide name of what it came
  from (#4518: the card's own, kept as it is made; none for an app with only its own icon, app.icon). Done is STATUS:COMPLETED, so undo is a
  restore like a task's; done ones go after KEEP_DONE.
- step: an open step of the user's own on an open task (Yours to do, steps.py). Not copied: read from the task each
  time, so a step ticked in Tasks is gone here, and one ticked here (`tasks quick done step:UID:SID`) is ticked there.
  A task whose due is ahead keeps its steps out until then, as Needs you does (#4487): `until` says when.

`tasks quick list|add|done|run|open --json`; run opens its command in a terminal, and exit 0 clears it. Every change rewrites CACHE, which the sessions bar and Today read with a file
watch instead of running this (a list reads every task for the steps). cli.changed rewrites it when a task with steps
changes. Signals quick.added and quick.done (signals.json).
"""

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import ics
import quick_clear
import signal_emit
import steps
import store

FOLDER = "quick-tasks"          # its folder's name when made; the marker file is what makes it the quick tasks'
NAME = "Quick tasks"
APP = "X-NIGHTDRIVE-QUICK-APP"
OPEN = "X-NIGHTDRIVE-QUICK-OPEN"
CMD = "X-NIGHTDRIVE-QUICK-CMD"
CLEAR = "X-NIGHTDRIVE-QUICK-CLEAR"
ICON = "X-NIGHTDRIVE-QUICK-ICON"
CACHE = store.STATE / "quick.json"
KEEP_DONE = timedelta(days=7)   # a done one stays this long for its undo, then goes
TITLE_MAX = 200
BODY_MAX = 2000                 # a notification's text, not a note
ARGV_MAX = 20
# The terminal Run opens (hypr/scripts/terminal: the user's default); a test gives a stand-in
TERMINAL = os.environ.get("NIGHTDRIVE_QUICK_TERMINAL") or str(Path.home() / ".config/hypr/scripts/terminal")
FOCUS_APP = str(Path.home() / ".config/hypr/scripts/focus-app")   # as the notifications' menu opens a row's app
# Run's wrapper: the command as the user would type it ($1), then its quick task cleared on exit 0 only ($2: the id,
# $3 $4: this cli.py), the outcome said in the window, which stays (--hold) for the user to read and close
WRAP = ('sh -c "$1"; s=$?; echo; if [ "$s" -eq 0 ]; then "$3" "$4" quick done --by auto -- "$2" >/dev/null '
        '&& echo "Done: cleared from Quick tasks."; else echo "Exit $s: kept in Quick tasks."; fi; exit $s')
# Where a step's row opens: its task in Tasks, with Tasks' icon
TASKS_APP = {"name": "Tasks", "entry": "tasks", "icon": "nightdrive-tasks", "wmclass": ""}


def folder(make=False):
    """The quick tasks' folder as a list-like {id, name, path}, or None when there is none yet"""
    if store.DATA.is_dir():
        for d in sorted(store.DATA.iterdir()):
            if d.is_dir() and not d.name.startswith(".") and store.is_quick(d):
                return {"id": d.name, "name": NAME, "path": d}
    if not make:
        return None
    d = store.DATA / FOLDER
    while d.exists():           # a list of the user's with that name stays theirs
        d = d.with_name(d.name + "-1")
    store.write(d / "displayname", NAME + "\n")
    store.write(d / store.QUICK_MARK, "Quick tasks (Tasks' quick.py): not a list.\n")
    return {"id": d.name, "name": NAME, "path": d}


def _json(task, name, default):
    try:
        v = json.loads(task.get(name) or "null")
    except ValueError:
        return default
    return v if isinstance(v, type(default)) else default


def later_row(task):
    return {"id": task.get("UID"), "kind": "later", "title": task.get("SUMMARY"), "body": task.get("DESCRIPTION"),
            "icon": task.get(ICON) or "", "app": _json(task, APP, {}), "open": _json(task, OPEN, []), "cmd": task.get(CMD),
            "clear": _json(task, CLEAR, {}), "task": None, "until": "",
            "created": ics.as_text(task.time("CREATED")), "done": store.is_done(task)}


def step_id(task, i, s):
    return f"step:{task.get('UID')}:{s.get('id') or i + 1}"


def step_row(task, i, s, number):
    """Step i (s) as a row; until is its due while that is ahead (held, as in Needs you)"""
    due = task.time("DUE")
    now = datetime.now()
    ahead = due is not None and (due > now.date() if ics.is_date(due) else due > now)
    return {"id": step_id(task, i, s), "kind": "step", "title": s["text"], "body": "",
            "icon": s.get("icon", ""), "app": TASKS_APP,
            "open": ["tasks", "task", str(number)] if number else ["tasks", "open"], "cmd": s["cmd"], "clear": {},
            "task": {"id": task.get("UID"), "number": number or 0, "title": task.get("SUMMARY")},
            "until": ics.as_text(due) if ahead else "", "created": ics.as_text(task.time("CREATED")),
            "done": bool(s["done"])}


def step_rows(task, number):
    """A task's open steps as rows"""
    return [step_row(task, i, s, number) for i, s in enumerate(steps.of(task)) if not s["done"]]


def every(held=True):
    """Every open quick task, the newest first: the later ones, then the steps of open tasks (held ones too with
    held, for the cache, whose readers tell by `until` when one is due)"""
    import numbering    # here: numbering reads the store
    out = []
    q = folder()
    if q:
        # The newest first, by CREATED to the second (the row's created is to the minute)
        out = [later_row(t) for _, _, t in sorted(store.load(q), key=lambda x: x[2].get("CREATED"), reverse=True)
               if not store.is_done(t)]
    for _, _, task in store.load():
        if not store.is_done(task) and task.get(steps.STEPS):
            rows = step_rows(task, numbering.number(task))
            out += rows if held else [r for r in rows if not r["until"]]
    return out


@store.locked()
def write_cache(rows=None):
    """CACHE: {rows, at}, every open one with its until; the sessions bar and Today watch it (#4491, #4493)"""
    prune()
    rows = every() if rows is None else rows
    store.write(CACHE, json.dumps({"rows": rows, "at": ics.as_text(datetime.now().replace(microsecond=0))},
                                  ensure_ascii=False))


def prune():
    """Done ones older than KEEP_DONE go: their undo is long past"""
    q = folder()
    if not q:
        return
    old = datetime.now() - KEEP_DONE        # parse_time gives local naive times
    for _, path, task in store.load(q):
        t = task.time("COMPLETED")
        if t is not None and not ics.is_date(t) and t < old:
            path.unlink(missing_ok=True)


def find(qid):
    """(kind, list, path, task, step index) for a row's id: a later one's UID (or its start), or step:UID:K"""
    if qid.startswith("step:"):
        _, uid, k = (qid.split(":", 2) + ["", ""])[:3]
        lst, path, task = store.find(uid)
        i = steps.which(task, k)[0]
        return "step", lst, path, task, i
    q = folder()
    found = [(l, p, t) for l, p, t in store.load(q)
             if t.get("UID") == qid or (qid and t.get("UID").startswith(qid))] if q else []
    if len(found) != 1:
        raise store.NotFound(f"No quick task {qid!r}: tasks quick list gives the ids.")
    return ("later",) + found[0] + (None,)


def _argv(v, what):
    if v in (None, "", []):
        return []
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            raise ValueError(f"{what} is a JSON list of strings: [\"nightmail\", \"show\", \"ID\"].") from None
    if not (isinstance(v, list) and all(isinstance(x, str) for x in v) and len(v) <= ARGV_MAX):
        raise ValueError(f"{what} is a list of at most {ARGV_MAX} strings.")
    return v


def _clear(v):
    if v in (None, "", {}):
        return {}
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            raise ValueError('--clear is JSON: {"topic": "mail.sent", "match": {"thread": "…"}}.') from None
    ok = (isinstance(v, dict) and isinstance(v.get("topic"), str) and v["topic"]
          and isinstance(v.get("match", {}), dict) and all(isinstance(x, str) for x in v.get("match", {}).values()))
    if not ok:
        raise ValueError('--clear is {"topic": "…", "match": {"field": "value"}}.')
    return {"topic": v["topic"], "match": dict(v.get("match") or {})}


def _icon(v):
    """A Lucide name ("mail", "lucide:mail"), or "" for what isn't one: the notification is gone by now, so a wrong
    icon mustn't refuse its quick task"""
    v = str(v or "").removeprefix("lucide:")
    return v if re.fullmatch(r"[a-z0-9-]{1,60}", v) else ""


def add(title, body="", app=None, open_argv=None, cmd="", clear=None, icon=""):
    """A later one: (folder, path, task); nothing is written yet"""
    title = " ".join((title or "").split())
    if not title:
        raise ValueError("A quick task needs a title: what it is about.")
    app = {k: str((app or {}).get(k) or "")[:200] for k in ("name", "entry", "icon", "wmclass")}
    open_argv, clear = _argv(open_argv, "--open"), _clear(clear)
    cmd = (cmd or "").strip()
    if len(cmd) > steps.CMD_MAX:
        raise ValueError(f"A command is at most {steps.CMD_MAX} characters.")
    if not (open_argv or cmd or app["entry"] or app["wmclass"]):
        raise ValueError("A quick task opens something: give --open, --cmd, or the app's --entry or --wmclass.")
    task = ics.Task.new(title[:TITLE_MAX])
    task.set("DESCRIPTION", (body or "").strip()[:BODY_MAX])
    task.set(APP, json.dumps(app, ensure_ascii=False) if any(app.values()) else "")
    task.set(OPEN, json.dumps(open_argv, ensure_ascii=False) if open_argv else "")
    task.set(CMD, cmd)
    task.set(CLEAR, json.dumps(clear, ensure_ascii=False) if clear else "")
    task.set(ICON, _icon(icon))
    q = folder(make=True)
    return q, store.path_for(q, task), task


def signal(topic, r, how):
    d = {"id": r["id"], "kind": r["kind"], "title": (r["title"] or "")[:signal_emit.FIELD_MAX],
         "app": (r.get("app") or {}).get("name", ""), "by": how}
    if r.get("task"):
        d["number"] = r["task"]["number"]
    if r.get("undo"):
        d["undo"] = r["undo"]
    signal_emit.send(topic, d, key=r["id"])


# The command: tasks quick list|add|done


def cmd_quick(a):
    return {"list": q_list, "add": q_add, "done": q_done, "run": q_run, "open": q_open}[a.action](a)


def q_list(a):
    rows = every(held=a.all)
    write_cache()
    if a.json:
        return {"rows": rows}
    return "\n".join(f"{r['id'][:8] if r['kind'] == 'later' else r['id']}  {r['title']}"
                     + (f"  · #{r['task']['number']}" if r.get("task") else f"  · {r['app'].get('name', '')}")
                     for r in rows) or "No quick tasks."


def q_add(a):
    if a.stdin:
        import sys
        try:
            d = json.load(sys.stdin)
        except ValueError:
            raise ValueError("The quick task wasn't readable JSON.") from None
        if not isinstance(d, dict):
            raise ValueError("The quick task is a JSON object: {title, body, icon, app, open, cmd, clear}.")
    else:
        d = {"title": " ".join(a.words), "body": a.body, "open": a.open, "cmd": a.cmd, "clear": a.clear,
             "icon": a.glyph,
             "app": {"name": a.app, "entry": a.entry, "icon": a.icon, "wmclass": a.wmclass}}
    with store.locked():
        q, path, task = add(d.get("title"), d.get("body"), d.get("app"), d.get("open"), d.get("cmd"), d.get("clear"),
                            d.get("icon"))
        sid = store.snapshot([path])
        store.save(path, task)
        store.settle(sid)
    r = dict(later_row(task), undo=sid)
    if r["clear"]:
        r["armed"] = quick_clear.arm(r["id"], r["title"], r["clear"])      # clears itself when that comes (#4492)
    write_cache()
    signal("quick.added", r, signal_emit.by())
    return r if a.json else f"Quick task added: {r['title']}"


def q_done(a):
    if not a.words:
        raise ValueError("Which one: tasks quick done ID (tasks quick list gives the ids).")
    with store.locked():
        kind, lst, path, task, i = find(a.words[0])
        r = step_row(task, i, steps.of(task)[i], _number(task)) if kind == "step" else later_row(task)
        if r["done"]:
            # A second click, or Run's command succeeding on a step ticked meanwhile: what was asked is so, and Run's
            # wrapper takes exit 0 as cleared (#4695). Nothing changes, so no undo and no signal
            out = dict(r, already=True)
            return out if a.json else f"Done already: {r['title']}"
        sid = store.snapshot([path])
        if kind == "step":
            steps.tick(task, str(i + 1))
        else:
            task.set("STATUS", "COMPLETED")
            task.put(ics.Line("COMPLETED", {}, ics.stamp()))      # UTC, as inner_done's
            r = later_row(task)
        store.save(path, task)
        store.settle(sid)
    if kind != "step" and a.by != "auto":
        quick_clear.disarm(r["id"])     # cleared another way: its rule has nothing left to do
    r = dict(r, done=True, undo=sid)
    write_cache()
    signal("quick.done", r, a.by or signal_emit.by())
    return r if a.json else f"Done: {r['title']}"


def opener(r):
    """The argv that opens a row: its own (a deep link), else its app's window or its launch (focus-app)"""
    if r["open"]:
        return r["open"]
    app = r.get("app") or {}
    if app.get("name") or app.get("entry"):
        return [FOCUS_APP, app.get("name") or app.get("entry"), app.get("entry", ""), app.get("wmclass", "")]
    return []


def q_open(a):
    """Opens the thing (opening alone doesn't clear it: Jari, decision 4)"""
    if not a.words:
        raise ValueError("Which one: tasks quick open ID.")
    kind, _, _, task, i = find(a.words[0])
    # A ticked step opens its task too: the row may still be on a screen that hasn't reread the cache (#4695)
    r = later_row(task) if kind == "later" else step_row(task, i, steps.of(task)[i], _number(task))
    argv = opener(r)
    if not argv:
        raise ValueError("Nothing to open it with.")
    # run_env: a step opens with a bare `tasks`, a later one often with its app's command (nightmail), both in
    # ~/.local/bin, which the sessions bar's and Today's PATH (Quickshell's) may lack: the click did nothing (#4513)
    try:
        subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, cwd=str(Path.home()), env=run_env())
    except OSError as e:
        raise ValueError(f"Couldn't open it with {argv[0]}: {e.strerror}.") from e
    out = {"id": r["id"], "title": r["title"], "opened": argv}
    return out if a.json else f"Opened: {r['title']}"


def run_env():
    """Run's environment: ~/.local/bin and ~/bin first, as the user's login shell has them. Quickshell's, and so
    Tasks' and Today's, PATH may lack them, and a step's `nightdrive restart` then failed with 127 (#4510)"""
    home = Path.home()
    first = [str(home / ".local/bin"), str(home / "bin")]
    kept = [d for d in os.environ.get("PATH", "").split(":") if d and d not in first]
    return {**os.environ, "PATH": ":".join(first + kept)}


def q_run(a):
    """Its command in a terminal; exit 0 clears it (a step: ticked), anything else keeps it (#4492)"""
    if not a.words:
        raise ValueError("Which one: tasks quick run ID.")
    kind, _, _, task, i = find(a.words[0])
    if kind == "step":
        s = steps.of(task)[i]
        qid, cmd, title = step_id(task, i, s), s["cmd"], s["text"]
    else:
        qid, cmd, title = task.get("UID"), task.get(CMD), task.get("SUMMARY")
    if not cmd:
        raise ValueError("It has no command to run: its Open opens it.")
    argv = [TERMINAL, "--hold", "--", "sh", "-c", WRAP, "quick-run", cmd, qid, sys.executable,
            str(Path(__file__).resolve().parent / "cli.py")]
    subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, cwd=str(Path.home()), env=run_env())
    r = {"id": qid, "title": title, "cmd": cmd, "run": True}
    return r if a.json else f"Running: {cmd}"


def _number(task):
    import numbering
    return numbering.number(task)


def changed(task=None, sid=None):
    """cli.changed's and lists.out's word: a change to a task with steps, its done or trash, may change the list.
    Its snapshot (sid, settled) has every file the change touched, before and after: steps on any of them, before or
    after, rewrite it. The task alone missed the last step removed, the inner tasks of a done --with-inner, and the
    tasks of a list removed with them (#4695)"""
    if (task is not None and task.get(steps.STEPS)) or (sid and _had_steps(sid)):
        try:
            write_cache()
        except OSError:
            pass


def _had_steps(sid):
    try:
        files = json.loads((store.UNDO / f"{sid}.json").read_text(encoding="utf-8"))["files"]
    except (OSError, ValueError, KeyError, TypeError):
        return True         # can't tell: a rewrite too many costs a read, one too few leaves a stale row
    return any(steps.STEPS in (f.get(k) or "") for f in files if isinstance(f, dict) for k in ("before", "after"))


def follow(paths):
    """The rules of later ones changed some other way than by add and done here (an undo, a sync): an open one has its
    rule, one cleared or taken away has none"""
    q = folder()
    for p in paths:
        if q and p.parent == q["path"] and p.suffix == ".ics":
            try:
                task = ics.Task(p.read_text(encoding="utf-8")) if p.is_file() else None
            except (OSError, ValueError):
                task = None
            if task is None or store.is_done(task):
                quick_clear.disarm(p.stem)
            elif task.get(CLEAR) and not quick_clear.armed(task.get("UID")):
                quick_clear.arm(task.get("UID"), task.get("SUMMARY"), _json(task, CLEAR, {}))


def pulled(paths):
    """The Hub's sync fetched these (tasks_rule.after_pull). Each computer has a rule of its own for a later one, as a
    signal stays on the computer it happens on: a reply sent on any of them clears it on all"""
    follow(paths)
    write_cache()


def restored(paths):
    """cli's restore: an undo of a quick task's change, or of a task's with steps, changes the list too"""
    follow(paths)
    q = folder()
    if any((q and p.parent == q["path"]) or (p.is_file() and steps.STEPS in p.read_text(encoding="utf-8", errors="replace"))
           for p in paths):
        try:
            write_cache()
        except OSError:
            pass


def add_commands(command):
    c = command("quick", cmd_quick)
    c.add_argument("action", choices=("list", "add", "done", "run", "open"))
    c.add_argument("--all", action="store_true", help="list: the steps of tasks due later too (their until says when)")
    c.add_argument("--body", default="")
    c.add_argument("--app", default="", help="the app it came from, by name")
    c.add_argument("--entry", default="", help="its desktop entry (tasks, org.gnome.Nautilus)")
    c.add_argument("--icon", default="", help="its app's own icon, shown without --glyph")
    c.add_argument("--glyph", default="", help="the Lucide icon of what it came from (mail, alarm-clock): the row's icon")
    c.add_argument("--wmclass", default="")
    c.add_argument("--open", help='what opens it, a JSON argv: ["nightmail", "show", "ID"]')
    c.add_argument("--cmd", default="", help="a command to run, with Run")
    c.add_argument("--clear", help='the signal that says it was dealt with: {"topic": …, "match": {…}}')
    c.add_argument("--by", choices=("user", "claude", "auto"), help="done: who; auto for a rule's (#4492)")
    c.add_argument("--stdin", action="store_true", help="add: {title, body, icon, app, open, cmd, clear} as JSON")
    c.add_argument("words", nargs="*", help="add: the title; done: the id")
