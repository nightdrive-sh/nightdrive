#!/usr/bin/env python3
"""What the user has to do themselves before a task is done (#4205): a command to run (the Hub's update, a restart), a
build to send (TestFlight). A session said them only in its report, and the user's Done in Needs you (after Land) went
past them unseen.

- Kept in the VTODO as X-NIGHTDRIVE-STEPS, a JSON list of {text, cmd, done, id, icon}: cmd the command to run ("" when
  there is none), done when the user ticked it (an ics.stamp(), "" while open), icon the Lucide name of its sort, set
  when it is added (icon_for, #4518) and shown by Quick tasks; a step from before has none.
- A session adds one with `tasks edit ID --step TEXT [--cmd CMD]` (its tool: tasks_edit's step and step_command), not
  only in its report. The row shows how many are open, the page each with its command as a block to copy and a tick.
- The user's Done doesn't stop at them but asks first ("1 step not ticked: … Done?"): yes ticks them and marks the
  task done in the same press (`tasks done --steps-done`). A terminal's Done asks y/N; one that can't ask is refused
  and says how. Claude's done is untouched: it leaves the task in Review, where the steps show.
- `tasks step ID --tick K|all`, `--untick K`, `--remove K|all` (K counted from 1, or a step's id) for the rest.
- Each step has an id ("s" and 7 hex, #4488), so Quick tasks (quick.py) can name one that stays the same when another
  is removed before it. A step written before ids has none, and is named by its place (1, 2 …) until it is written again.
"""

import json
import re
import textwrap
import uuid

import ics

STEPS = "X-NIGHTDRIVE-STEPS"
TEXT_MAX = 255      # a line on the page and in the question, not a note
CMD_MAX = 2000      # a command, maybe a long one, but not a script
# What a worktree run's first prompt says of them (prompts.WORKTREE): its report alone went unseen
PROMPT = ("A step the user must take themselves once it lands (a command to run, a restart, a build to send) goes on the "
          "task with tasks_edit step (and step_command), not only in your reply: the task shows it, and the user's Done "
          "asks about it.")


def of(task):
    """The task's steps as [{text, cmd, done}], [] when it has none or the field isn't readable"""
    try:
        v = json.loads(task.get(STEPS) or "[]")
    except ValueError:
        return []
    if not isinstance(v, list):
        return []
    return [{"text": str(s.get("text") or ""), "cmd": str(s.get("cmd") or ""), "done": str(s.get("done") or ""),
             **{k: str(s[k]) for k in ("id", "icon") if s.get(k)}}
            for s in v if isinstance(s, dict) and s.get("text")]


def new_id():
    # A letter first, so an id is never read as a step's place
    return "s" + uuid.uuid4().hex[:7]


def icon_for(text, cmd=""):
    """A new step's Lucide icon by its sort: a command to run, a build to send to TestFlight, a build, else a step"""
    if cmd:
        return "terminal"
    if re.search(r"testflight|app store", text, re.I):
        return "upload"
    return "package" if re.search(r"\bbuild", text, re.I) else "list-checks"


def open_steps(task):
    return [s for s in of(task) if not s["done"]]


def put(task, steps):
    # One written before ids gets its id now, and keeps it from here on
    steps = [s if s.get("id") else {**s, "id": new_id()} for s in steps]
    task.set(STEPS, json.dumps(steps, ensure_ascii=False) if steps else "")


def add(task, text, cmd=""):
    text = " ".join((text or "").split())
    # The indent its lines share goes first (one copied from under a list): strip alone takes the first line's only (#6216)
    cmd = textwrap.dedent(cmd or "").strip()
    if not text:
        raise ValueError("A step needs its words: what the user does.")
    if len(text) > TEXT_MAX:
        raise ValueError(f"A step is at most {TEXT_MAX} characters; the command goes in --cmd.")
    if len(cmd) > CMD_MAX:
        raise ValueError(f"A step's command is at most {CMD_MAX} characters.")
    put(task, of(task) + [{"text": text, "cmd": cmd, "done": "", "id": new_id(),
                          "icon": icon_for(text, cmd)}])


def which(task, k):
    """The indexes K names: a number from 1, a step's id, or all"""
    every = of(task)
    n = len(every)
    if not n:
        raise ValueError("The task has no steps of yours.")
    if str(k).strip().lower() == "all":
        return list(range(n))
    k = str(k).strip()
    by_id = [i for i, s in enumerate(every) if s.get("id") == k]
    if by_id:
        return by_id
    if not k.isdigit() or not 1 <= int(k) <= n:
        raise ValueError(f"No step {k!r}: 1 to {n}, a step's id, or all.")
    return [int(k) - 1]


def tick(task, k="all", on=True):
    steps = of(task)
    for i in which(task, k):
        steps[i]["done"] = (steps[i]["done"] or ics.stamp()) if on else ""
    put(task, steps)


def remove(task, k):
    drop = set(which(task, k))
    put(task, [s for i, s in enumerate(of(task)) if i not in drop])


def count(n):
    return "1 step of yours" if n == 1 else f"{n} steps of yours"


def ask(n, left):
    """The user's Done in a terminal with steps not ticked: whether they are done (y), else nothing is done"""
    import sys
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        return False
    names = "\n".join(f"  {s['text']}" + (f"\n      {s['cmd']}" if s["cmd"] else "") for s in left)
    sys.stderr.write(f"#{n} has {count(len(left))} not ticked:\n{names}\nDone them all? [y/N] ")
    try:
        return input().strip().lower() in ("y", "yes")
    except EOFError:
        return False


def cmd_step(a):
    import cli          # cli imports this module: its change answer is read when the command runs
    import store
    if sum(x is not None for x in (a.tick, a.untick, a.remove)) != 1:
        raise ValueError("Give one of --tick K, --untick K or --remove K (K: a step's number from 1, or all).")
    with store.locked():
        lst, path, task = store.find(a.id)
        sid = store.snapshot([path])
        if a.remove is not None:
            remove(task, a.remove)
            verb = "Step removed"
        else:
            tick(task, a.tick if a.tick is not None else a.untick, on=a.tick is not None)
            verb = "Ticked" if a.tick is not None else "Unticked"
        store.save(path, task)
        store.settle(sid)
    return cli.changed(lst, task, sid, a, verb)


def add_commands(command):
    c = command("step", cmd_step)
    c.add_argument("--tick", help="a step done: its number from 1, or all")
    c.add_argument("--untick", help="a step open again")
    c.add_argument("--remove", help="a step taken away, or all")
    c.add_argument("id")
