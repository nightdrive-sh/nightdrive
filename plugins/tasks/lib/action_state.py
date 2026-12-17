#!/usr/bin/env python3
"""How a project's actions stand (action_store.py keeps them, #5012): which are a project's, whether one runs, how its last
run went, and a run started.

    actions.json (~/.local/state/nightdrive/tasks): {id: {running, last, task}}
        running: {at, pid, by} while a command's run goes on; last: how the last one ended {at, ended, code, tail,
        lost: no connection to the computer it runs on};
        task: a Claude action's task (its UID), whose session does it (action_claude.py)
    actions/ID.log, actions/.ID.lock: the last run's output, and the lock its runner holds (as a build's, #4699)

A build's state is build.py's own, as its count of new tasks hangs on it.
"""

import json
import os

import action_claude
import action_log
import action_store
import background
import build
import folders
import numbering
import private
import remote
import signal_emit
import store
import work

STATE = store.STATE / "actions.json"
LOGS = store.STATE / "actions"
# The desktop's terminal; a test puts a fake one here
TERMINAL = os.environ.get("NIGHTDRIVE_TASKS_ACTION_TERMINAL") or str(work.REPO / "config/hypr/scripts/terminal")


# The state

def states():
    return action_store.peek(STATE)


def of(aid):
    got = states().get(aid)
    return got if isinstance(got, dict) else {}


@store.locked()
def save(aid, state):
    every = store.read_json(STATE)
    if state:
        every[aid] = state
    else:
        every.pop(aid, None)
    store.write(STATE, json.dumps(every, ensure_ascii=False, indent=1) + "\n")


def lock_path(aid):
    return LOGS / f".{aid}.lock"


def log_path(aid):
    return LOGS / f"{aid}.log"


def alive(aid, state):
    return build.live(state.get("running"), lock_path(aid))


def forget(action):
    """A removed action's log and state. A build's stay: set again, it goes on counting"""
    if action["kind"] != action_store.BUILD:
        save(action["id"], None)
        log_path(action["id"]).unlink(missing_ok=True)


# Which are a project's

def of_project(lst, loaded=None):
    """The project's own, and the builds its tasks land in, in the menu's order"""
    every = action_store.load()
    by_number = None
    out = []
    for a in every:
        if a["kind"] == action_store.BUILD:
            if by_number is None:
                by_number = {numbering.number(t): (l, t) for l, _, t in (store.load() if loaded is None else loaded)}
            if lst["id"] in build.lists_of(a["checkout"], by_number):
                out.append(a)
        elif a["list"] == lst["id"]:
            out.append(a)
    return out


def find(lst, ref):
    """A project's action by its name (in any case) or its id"""
    mine = of_project(lst)
    for match in (lambda a: a["id"] == ref, lambda a: a["name"] == ref, lambda a: a["name"].lower() == ref.lower()):
        got = [a for a in mine if match(a)]
        if len(got) > 1:
            raise ValueError(f"{lst['name']} has {len(got)} actions called {ref!r}: give its id "
                             f"({', '.join(a['id'] for a in got)}).")
        if got:
            return got[0]
    names = ", ".join(a["name"] for a in mine) or f"none yet (tasks action {lst['name']!r} --add NAME --cmd CMD)"
    raise ValueError(f"No action {ref!r} in {lst['name']}. Its actions: {names}.")


def folder(action, lst):
    """Where it runs: its own folder, else its project's; "" without either"""
    if action["kind"] == action_store.BUILD:
        return action["checkout"]
    return action["dir"] or folders.folder(lst)


# A row, as the menu and `tasks action --json` have it

def row(action, lst, loaded):
    aid, st = action["id"], of(action["id"])
    out = {k: action[k] for k in ("id", "name", "kind", "command", "instruction", "group", "icon", "confirm", "terminal",
                                  "show_result")}
    out.update(project=lst["name"] if lst else "", list_id=lst["id"] if lst else "",
               own_dir=action["dir"], dir=folder(action, lst) if lst or action["kind"] == action_store.BUILD else action["dir"],
               log="", running=None, last=None)
    if action["kind"] == action_store.BUILD:
        s = build.status(action["checkout"], action, loaded)
        bad, good = s["failed"], s["last"]
        out.update(repo=s["repo"], checkout=s["checkout"], log=s["log"], running=s["running"], new=s["new"],
                   lists=s["lists"])
        out["last"] = {**bad, "ok": False} if bad else {**good, "code": 0, "ok": True} if good else None
    elif action["kind"] == action_store.CLAUDE:
        out.update(action_claude.status(st, loaded))
    else:
        running = st.get("running")
        going = alive(aid, st)
        out["running"] = running if going else None
        last = st.get("last")
        if running and not going:       # its runner was killed, or the computer went down: no end was written
            last = {"at": running.get("at", ""), "ended": "", "code": None, "tail": "", "lost": True}
        out["last"] = {**last, "ok": last.get("code") == 0} if last else None
        out["log"] = "" if action["terminal"] else str(log_path(aid))
    out["printed"] = action_log.printed(out["log"], action["command"])     # its output is something to open (#5050)
    return out


# A run

def start(action, lst):
    """Its run started; ValueError when it can't be. Asking first is the caller's (action_gate.py)"""
    if action["kind"] == action_store.BUILD:
        build.start(action["checkout"])
        return
    where = folder(action, lst)
    if not where:
        raise ValueError(f"{lst['name']} has no folder on this computer: tasks folder {lst['name']!r} PATH sets one, "
                         f"or give the action its own (--dir).")
    if action["kind"] == action_store.CLAUDE:
        action_claude.start(action, lst, where)
        return
    there = remote.parse(where)     # run over ssh (action_ssh.py), which says so itself when it isn't there
    if not there and not os.path.isdir(where):
        raise ValueError(f"No such folder: {where}")
    private.folder(LOGS)        # a deploy's output may hold what only its user should read
    with store.locked():        # two starts at once: the second finds the first's
        st = of(action["id"])
        if alive(action["id"], st):
            raise ValueError(f"{action['name']} is already running.")
        st["running"] = {"at": build.now(), "pid": 0, "by": signal_emit.by()}
        save(action["id"], st)
    run = background.script("action_run.py", action["id"], where)
    if action["terminal"]:
        run = [TERMINAL, "--dir", os.path.expanduser("~") if there else where, "--class", "floating-tui", "--wait", "--", *run]
    background.start(run)
