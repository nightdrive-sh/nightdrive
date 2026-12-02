"""A finished run's Try and Land buttons (#3971): what its task's page offers, from its Inbox message. Both go through
Nightdrive Tasks' own commands, so Inbox decides nothing about worktrees or branches:

    state     `tasks land --state`: ready (commits to land), landed (in its checkout's branch already) or nothing;
              cli.py's show gives it to each try and land button, so the window shows a landed one as done
    try       `tasks try`: the only thing there is to try opened (an app's second window, a terminal, the sandbox),
              or, with several, their list for the window to ask which (then again with its target)
    land      `tasks land`, the same as Claude's tasks_land (rebased onto the checkout's branch and fast-forwarded,
              never pushed, recorded for `tasks unland`); only with --yes, which the window passes after the user
              has seen its commits and where they go on its card (without it: those, as they are now, to show).
              A branch landed already does nothing.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

from store import InboxError

LAND_TIMEOUT = 150      # s: tasks_land's own is 120, and a rebase of a long branch takes a while
TIMEOUT = 20


def command():
    """The tasks command: on PATH, else where link.sh puts it, as the window may start without ~/.local/bin in PATH"""
    local = Path.home() / ".local/bin/tasks"
    return shutil.which("tasks") or (str(local) if os.access(local, os.X_OK) else None)


def tasks(*args, timeout=TIMEOUT):
    """`tasks ARGS --json`'s answer; its own words when it fails"""
    cmd = command()
    if not cmd:
        raise InboxError("Nightdrive Tasks isn't installed")
    try:
        p = subprocess.run([cmd, *args], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=timeout)
    except subprocess.TimeoutExpired:
        raise InboxError(f"tasks {args[0]} took longer than {timeout} s")
    except OSError as e:
        raise InboxError(f"tasks: {e}")
    if p.returncode:
        raise InboxError((p.stderr.strip().splitlines() or [f"tasks {args[0]} failed"])[-1].removeprefix("tasks: "))
    try:
        return json.loads(p.stdout)
    except ValueError:
        raise InboxError(f"tasks {args[0]} answered something that isn't JSON")


def repo_args(repo):
    """--repo for a button that names one (#4212: a task with worktrees in two repos)"""
    return ["--repo", repo] if repo else []


def state(n, repo=""):
    """Where task n's branch stands (repo's, when named); state "error" with the reason when Tasks can't say"""
    try:
        return tasks("land", "--state", "--json", *repo_args(repo), "--", str(n))
    except InboxError as e:
        return {"number": n, "state": "error", "reason": str(e)}


def opened(out, n, target, repo=""):
    """tried: what opened (Inbox, Terminal, Sandbox); open: it was open already, and came forward"""
    r = tasks("try", "--json", *repo_args(repo), "--", str(n), target)
    return {**out, "task": n, "tried": r["label"], "target": target, "open": not r["opened"]}


def try_it(out, n, target="", repo=""):
    if target:
        return opened(out, n, target, repo)
    targets = tasks("try", "--list", "--json", *repo_args(repo), "--", str(n))["targets"]
    ready = [t for t in targets if t["ready"]]
    if not targets:
        raise InboxError(f"#{n} has nothing to try: its worktree changes nothing or only documentation" +
                         (", it has landed" if state(n, repo).get("state") == "landed" else ""))
    if len(ready) == 1 and len(targets) == 1:
        return opened(out, n, ready[0]["id"], repo)
    return {**out, "choose": targets}    # the window asks which, and presses again with its target


def land(out, n, yes=False, repo=""):
    st = state(n, repo)
    if st["state"] == "error":
        raise InboxError(st["reason"])
    if st["state"] == "landed":
        return {**out, "task": n, "landed": False, "already": True, "base": st.get("base"), "heads": st.get("landed")}
    if st["state"] != "ready":
        raise InboxError(f"#{n} has nothing to land: its branch has no commits {st.get('base') or 'its base'} lacks")
    if not yes:     # what lands, as it is now: the window's card shows it, and only its yes passes --yes
        return {**out, "task": n, "ask": True, **{k: st.get(k) for k in ("commits", "base", "checkout", "title")}}
    done = tasks("land", "--json", "--ready", *repo_args(repo), "--", str(n), timeout=LAND_TIMEOUT)   # Ready, as Tasks' Land (#4066)
    return {**out, **{k: done.get(k) for k in ("landed", "commits", "base", "head", "checkout", "removed", "reason", "repo")},
            "task": n}
