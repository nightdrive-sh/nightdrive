#!/usr/bin/env python3
"""A project's Build button (#4393): one command (a TestFlight build) run for a repo, taking in every task landed there
since the last build.

Jari 3.12.: the Mac's iOS build (Companion, Ferry, later Dashboard) was a step on each task ("send a TestFlight build"),
sent again and again for tasks that landed one after another. So a repo can have a build of its own, which collects
them: the tasks landed in it since the last good build (landing.py's record, by time: a landing before the build's
start was in its tree), and one press builds them all. A personal thing, not every user's: no config, no button.

A build is one of the project's actions (action_store.py, #5012), of kind build: name is the button's word ("TestFlight"),
command is run with bash in the checkout, log is the file its output goes to ("" for the state folder's
builds/<repo>.log). How it stands:

    builds.json (~/.local/state/nightdrive/tasks): {checkout: {last, failed, running, since}}
        last: the last good build {at, commit, number, tasks}; failed: the last failure after it {at, code, tail};
        running: {at, pid, commit, tasks} while one runs; since: where counting begins before any build (--mark-built)
    builds/.<repo>-<hash>.lock (the state folder): its runner holds it while it runs (#4699): a pid alone was
        another process's after a restart, and the button said "already running" for a build long dead

The press starts build_run.py in a unit of its own (background.py), so the build goes on when Tasks closes.
"""

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import action_store
import background
import file_lock
import landing
import numbering
import signal_emit
import store

STATE = store.STATE / "builds.json"
LOGS = store.STATE / "builds"
NAME_MAX = 30           # the button's word
START_GRACE = 60        # seconds a started build may take to write its pid before it counts as gone


# The config

def configs():
    """{checkout: {name, command, log, confirm}} of the builds set"""
    return action_store.builds()


def repo_name(checkout):
    return Path(checkout).name


def find(ref):
    """The checkout a build is set for, by its repo's name or its path"""
    every = configs()
    full = os.path.realpath(os.path.expanduser(ref)) if ref else ""
    for top in every:
        if ref == repo_name(top) or full == os.path.realpath(top):
            return top
    names = ", ".join(repo_name(t) for t in every) or "none yet (tasks build REPO --set --name NAME --cmd CMD)"
    raise ValueError(f"No build for {ref!r}. Builds: {names}.")


def set_config(path, name, command, log=""):
    """A repo's build set (made or changed): path is the repo's checkout, or a folder in it"""
    import worktree
    top = worktree.toplevel(os.path.expanduser(path)) if os.path.isdir(os.path.expanduser(path)) else ""
    if not top:
        raise ValueError(f"{path} isn't a git checkout here.")
    name, command = " ".join((name or "").split()), (command or "").strip()
    if not name or len(name) > NAME_MAX:
        raise ValueError(f"A build needs a name, at most {NAME_MAX} characters (--name TestFlight).")
    if not command:
        raise ValueError("A build needs its command (--cmd 'tools/mac.sh ./build.sh'), run in the checkout.")
    action_store.put_build(top, name, command, os.path.expanduser(log) if log else "")
    return top


def remove_config(top):
    action_store.remove(configs()[top])


def log_path(top, cfg=None):
    cfg = cfg if cfg is not None else configs().get(top, {})
    return Path(cfg.get("log") or LOGS / f"{repo_name(top)}.log")


# The state

def states():
    try:
        got = json.loads(STATE.read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


@store.locked()
def save_state(top, state):
    every = store.read_json(STATE)      # one that can't be read isn't written over (#4699)
    every[top] = state
    store.write(STATE, json.dumps(every, ensure_ascii=False, indent=1) + "\n")


def now():
    """UTC with its offset (#4709): a local time without one compared as text put a landing in the hour that repeats
    when the clocks go back before the build that came after it"""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def instant(text):
    """A stamp as a moment to compare: one written before #4709 has no offset and is local time. None for "" or one
    that can't be read"""
    try:
        t = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.astimezone()


def shown(text):
    """A stamp in local time for the text: YYYY-MM-DD HH:MM"""
    t = instant(text)
    return t.astimezone().strftime("%Y-%m-%d %H:%M") if t else text


def lock_path(top):
    """The lock build_run.py holds while top's build runs, named for its path: two repos may share a name"""
    key = hashlib.sha1(os.path.realpath(top).encode()).hexdigest()[:8]
    return LOGS / f".{repo_name(top)}-{key}.lock"


def alive(running, top):
    """Whether the build recorded as running still is"""
    return live(running, lock_path(top))


def live(running, lock):
    """Whether what is recorded as running (a build, an action: action_state.py) still is: its runner holds its lock,
    or it was started a moment ago and its runner hasn't taken it yet (its pid 0 until then)"""
    if not running:
        return False
    if not running.get("pid"):
        try:
            return datetime.now(timezone.utc) - instant(running["at"]) < timedelta(seconds=START_GRACE)
        except (KeyError, TypeError):
            return False
    return file_lock.held_elsewhere(lock)


# What is new since the last build

def since(state):
    """When the last good build began (what landed before it was in its tree), or --mark-built's, "" for neither"""
    return (state.get("last") or {}).get("at") or state.get("since") or ""


def landings(top, after=""):
    """[(number, at)] of the tasks landed in checkout top after `after` (ISO, "" for all) and not taken back, each
    task once at its last landing, the oldest first. Compared as moments, not text (instant())"""
    real = os.path.realpath(top)
    after, got, when = instant(after), {}, {}
    for n, rows in landing.every().items():
        for r in rows:
            if r.get("unlanded") or r.get("intent") or os.path.realpath(r.get("checkout", "")) != real:
                continue
            at = instant(r.get("at", ""))
            if at and (after is None or at > after) and (int(n) not in when or at > when[int(n)]):
                got[int(n)], when[int(n)] = r["at"], at
    return sorted(got.items(), key=lambda x: when[x[0]])


def lists_of(top, by_number):
    """The lists whose tasks land in checkout top (any landing there, ever), and those whose folder is in it: where
    its button shows"""
    import folders
    real = os.path.realpath(top)
    ids = []
    for n, _ in landings(top):
        lst = by_number.get(n, (None,))[0]
        if lst and lst["id"] not in ids:
            ids.append(lst["id"])
    for lid, path in folders.folders().items():
        full = os.path.realpath(os.path.expanduser(path)) if path and ":" not in path else ""
        if full and (full == real or full.startswith(real + os.sep)) and lid not in ids:
            ids.append(lid)
    return ids


def status(top, cfg=None, loaded=None):
    """A build's state as the button and `tasks build --json` give it"""
    cfg = cfg if cfg is not None else configs()[top]
    loaded = store.load() if loaded is None else loaded
    landing.settled()       # a Land that died after its merge counts too (#4699)
    by_number = {numbering.number(t): (lst, t) for lst, _, t in loaded}
    state = states().get(top, {})
    running = state.get("running") if alive(state.get("running"), top) else None
    last, failed = state.get("last"), state.get("failed")
    new = [{"number": n, "title": by_number[n][1].get("SUMMARY") if n in by_number else "", "landed": at}
           for n, at in landings(top, since(state))]
    return {"repo": repo_name(top), "checkout": top, "name": cfg["name"], "command": cfg["command"],
            "log": str(log_path(top, cfg)), "lists": lists_of(top, by_number), "new": new,
            "running": running, "last": last, "failed": failed if failed and not running else None}


def every_status():
    every = configs()
    if not every:
        return []
    loaded = store.load()
    return [status(top, cfg, loaded) for top, cfg in every.items()]


def prompt_line():
    """What a run's first prompt says of the builds (prompts.py): no step to send one, the button collects them.
    "" without any (another user's runs hear nothing of it)"""
    names = [f"{repo_name(t)} ({c['name']})" for t, c in configs().items()]
    if not names:
        return ""
    return ("\n\nA build button in Tasks collects the tasks landed in " + ", ".join(names) + " since its last build: "
            "for those repos don't add a step to send a build (a TestFlight build); say it comes in the next build.")


# Starting one

def start(top):
    """The build started in the background: its runner (build_run.py) in a unit of its own. Refuses one already
    running. Returns its status"""
    import worktree
    cfg = configs().get(top)
    if not cfg:
        raise ValueError(f"No build for {top}.")
    commit = worktree.git(top, "rev-parse", "HEAD", check=False).stdout.strip()
    landing.settled()       # git outside the lock (#4699)
    with store.locked():        # two presses at once: the second finds the first's
        state = states().get(top, {})
        if alive(state.get("running"), top):
            raise ValueError(f"{cfg['name']} is already running for {repo_name(top)}.")
        tasks = [n for n, _ in landings(top, since(state))]
        state["running"] = {"at": now(), "pid": 0, "commit": commit, "tasks": tasks, "by": signal_emit.by()}
        save_state(top, state)
    background.start(background.script("build_run.py", top))
    return status(top, cfg)


# The command

def text(s):
    head = f"{s['name']} · {s['repo']}"
    if s["running"]:
        head += f": running since {shown(s['running']['at'])[11:]}"
    new = ", ".join(f"#{t['number']}" for t in s["new"])
    lines = [head, f"  new since the last build: {new or 'nothing'}"]
    if s["last"]:
        n = s["last"].get("number")
        lines.append(f"  last build: {shown(s['last']['at'])}" + (f", number {n}" if n else "")
                     + f", {s['last']['commit'][:9]}")
    if s["failed"]:
        lines.append(f"  failed {shown(s['failed']['at'])} (exit {s['failed']['code']}): {s['log']}")
    return "\n".join(lines)


def cmd_build(a):
    if a.set:
        known = configs()
        try:
            was = known[find(a.repo)] if a.repo else {}   # a build's own name changes it, keeping what isn't given
        except ValueError:
            was = {}
        top = set_config(find(a.repo) if was else a.repo or ".", a.name or was.get("name"), a.cmd or was.get("command"),
                         a.log if a.log is not None else was.get("log", ""))
        out = status(top)
    elif not a.repo:
        every = every_status()
        if a.json:
            return {"builds": every}
        return "\n\n".join(text(s) for s in every) or "No builds: tasks build REPO --set --name NAME --cmd CMD."
    else:
        top = find(a.repo)
        import action_gate      # here: only a start and a removal ask
        if a.remove:
            action_gate.keep(configs()[top], None)
            remove_config(top)
            return {"removed": repo_name(top)} if a.json else f"No build for {repo_name(top)} any more."
        if a.mark_built:
            with store.locked():
                state = states().get(top, {})
                state["since"] = now()
                state.pop("last", None)
                state.pop("failed", None)
                save_state(top, state)
        if a.start:
            action_gate.ask(configs()[top], a.yes, a.json)
        out = start(top) if a.start else status(top)
    return out if a.json else text(out)


def add_commands(command):
    c = command("build", cmd_build)
    c.add_argument("--start", action="store_true", help="run the build now, in the background")
    c.add_argument("--yes", action="store_true", help="with --start: one that asks before it runs, without asking")
    c.add_argument("--set", action="store_true", help="give the repo (a path) a build: --name, --cmd, --log")
    c.add_argument("--name", help="the button's word: TestFlight")
    c.add_argument("--cmd", help="the command, run with bash in the checkout")
    c.add_argument("--log", help="the file its output goes to (default: the state folder's builds/REPO.log)")
    c.add_argument("--remove", action="store_true", help="the repo's build taken away")
    c.add_argument("--mark-built", action="store_true", help="count from now, as if a build had just been made")
    c.add_argument("repo", nargs="?", default="")
