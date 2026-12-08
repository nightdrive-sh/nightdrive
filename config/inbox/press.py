"""A message's button pressed (#3178): `nightdrive inbox press ID N`, which the window runs on a click, so what a button
does is decided here once and not again in QML. N is the button's place among the message's actions (0 the first), or
`session` / `task` for its sender's own session and task, which the window offers without a button, or `make` / `made`
for Make a task and the task made with it (#3955).

    open      the file or folder in its default app (xdg-open)
    url       the address in the browser (xdg-open)
    run       the argv in its folder, in the background, its output in a log; only with --yes, which the window passes
              after the user has seen the whole command and its folder on its card and confirmed it
    session   the session's terminal brought forward, or the session resumed in one (`nightdrive sessions resume`)
    task      the task opened in Nightdrive Tasks when it has that number (`tasks task N`: tracking is there, #3878);
              else the Dashboard task, at the address in ~/.config/nightdrive/inbox.json's task_url ("…/tasks/{n}");
              without one, "#N" is copied, to paste where tasks are kept
    try       its run's change tried, as its page's Try (task_buttons.py; --target: one of several, #3971)
    land      its run's branch landed, as tasks_land; only with --yes, which the window passes after the user has
              seen its commits on a card. Landed already: nothing happens, and the answer says so
    make      Tasks' New task with the message's title, its text for the note and its pictures to attach
              (`tasks new --inbox ID`): the project is picked there, and Tasks gives the message the task's number
              (`made`), archiving it too when asked
    made      the task made from it opened, as task does

The window also passes --seen, the button as it showed it: one that is another by now is refused (check_seen).

Each starts its program apart from this one (a session of its own), so the window doesn't wait for it, nor does
closing the window end it.
"""
import json
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import query
import task_buttons
from store import InboxError

REPO = Path(__file__).resolve().parent.parent.parent
HISTORY = REPO / "config/topbar/scripts/claude-history"
# Buttons that act on the computer the message was left on: its files, its programs, its sessions, its task runs'
# worktrees. On another computer (the Hub brings every one's messages, #3513) they only say where they work; a task's
# number and an address work anywhere, Tasks syncs too.
LOCAL = ("open", "run", "session", "try", "land")
SHOWN = ("line", "state")      # what cli.full adds to a button for the window, not the message's own


def settings():
    conf = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "nightdrive" / "inbox.json"
    try:
        data = json.loads(conf.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def log_dir():
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    return state / "nightdrive" / "inbox-runs"


def spawn(argv, cwd=None, log=None):
    """Started on its own, not waited for. False when there is no such program."""
    # A path (./run.sh) is taken from cwd, as exec does after Popen's chdir, not from where the window runs (#4798)
    if not (os.path.isfile(os.path.join(cwd or "", argv[0])) if "/" in argv[0] else shutil.which(argv[0])):
        return False
    out = open(log, "ab") if log else subprocess.DEVNULL
    try:
        subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT if log else out,
                         start_new_session=True)
    except OSError as e:        # there, but not a program: no x bit, no #! line
        raise InboxError(f"{argv[0]} can't be run: {e.strerror}")
    finally:
        if log:
            out.close()
    return True


def in_tasks(n):
    """Nightdrive Tasks has a task #n: the `tasks` command is installed and finds it"""
    cmd = task_buttons.command()
    if not cmd:
        return False
    try:
        return subprocess.run([cmd, "show", "--json", str(n)], stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def target(msg, which):
    """The action button N stands for, or the sender's own session or task as one."""
    sender = msg.get("from") or {}
    if which == "session":
        if sender.get("kind") != "claude" or not sender.get("session"):
            raise InboxError("this message isn't from a Claude session")
        return {"kind": "session", "label": "Session", "session": sender["session"]}
    if which == "make":
        return {"kind": "make", "label": "Make a task"}
    if which == "made":
        if not msg.get("made"):
            raise InboxError("no task has been made from this message")
        return {"kind": "task", "label": f"#{msg['made']}", "task": msg["made"]}
    if which == "task":
        if not msg.get("task"):
            raise InboxError("this message names no task")
        return {"kind": "task", "label": f"#{msg['task']}", "task": msg["task"]}
    actions = msg.get("actions") or []
    if not str(which).isdigit() or int(which) >= len(actions):
        raise InboxError(f"no button {which}: the message has {len(actions)}")
    return actions[int(which)]


def check_seen(action, seen):
    """Refuses a button that isn't the one the user saw (--seen: it as show gave it). An update taken back and made
    again puts another in its place while a card is open, and its command must not run on that card's yes (#4798)."""
    try:
        was = json.loads(seen)
    except ValueError:
        was = None
    if not isinstance(was, dict):
        raise InboxError("--seen takes the button as JSON, as show --json gives it")
    # show adds to it (line, state): what is kept is what counts. A field it has since lost (repo) counts too
    if {k: v for k, v in was.items() if k not in SHOWN} != {k: v for k, v in action.items() if k not in SHOWN}:
        raise InboxError(f"the {was.get('label') or 'pressed'} button has changed since you saw it: nothing was done")


def press(msg, which, yes=False, pick="", seen=""):
    """Does what the button says; returns what happened, for --json."""
    action = target(msg, which)
    if seen:
        check_seen(action, seen)
    kind = action["kind"]
    away = query.elsewhere(msg)
    if away and kind in LOCAL:
        raise InboxError(f"left on {away}: its {action['label']} button works there")
    out = {"id": msg["id"], "kind": kind, "label": action["label"]}
    if kind in ("open", "url"):
        what = action["path"] if kind == "open" else action["url"]
        if kind == "open" and not os.path.exists(what):
            raise InboxError(f"{what} isn't there any more")
        if not spawn(["xdg-open", what]):
            raise InboxError("xdg-open isn't installed")
        return {**out, "opened": what}
    if kind == "run":
        if not yes:
            raise InboxError("a run button runs only with --yes, once its command and folder have been seen")
        if not os.path.isdir(action["dir"]):
            raise InboxError(f"the folder {action['dir']} isn't there any more")
        logs = log_dir()
        logs.mkdir(parents=True, exist_ok=True)
        log = logs / f"{msg['id']}-{datetime.now().strftime('%H%M%S')}.log"
        if not spawn(action["argv"], cwd=action["dir"], log=log):
            raise InboxError(f"{action['argv'][0]}: no such command")
        return {**out, "ran": action["argv"], "dir": action["dir"], "log": str(log)}
    if kind == "try":
        return task_buttons.try_it(out, action["task"], pick, action.get("repo") or "")
    if kind == "land":
        return task_buttons.land(out, action["task"], yes, action.get("repo") or "")
    if kind == "make":
        cmd = task_buttons.command()
        if not cmd or not spawn([cmd, "new", "--inbox", msg["id"]]):
            raise InboxError("Nightdrive Tasks isn't installed")
        return {**out, "opened": "Tasks' New task"}
    if kind == "session":
        if not spawn([str(HISTORY), "resume", action["session"]]):
            raise InboxError("the sessions' command is missing")
        return {**out, "session": action["session"]}
    if in_tasks(action["task"]) and spawn([task_buttons.command(), "task", str(action["task"])]):
        return {**out, "opened": f"tasks task {action['task']}"}
    url = str(settings().get("task_url") or "")
    if "{n}" in url:
        spawn(["xdg-open", url.replace("{n}", str(action["task"]))])
        return {**out, "opened": url.replace("{n}", str(action["task"]))}
    text = f"#{action['task']}"
    if not spawn(["wl-copy", text]):
        raise InboxError("no task_url in ~/.config/nightdrive/inbox.json, and wl-copy isn't there to copy the number")
    return {**out, "copied": text}
