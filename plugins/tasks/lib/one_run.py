"""One run per task (#4336): a start waits for any other start of the same task and refuses while its run is alive.

3.12.: #4335 got two Do-task sessions in its worktree 120 ms apart. The PM added it (tasks_add) and started it
(tasks_run); the notification "Claude added task #4335" has a Do task button (`tasks do 4335`), pressed at the same
moment. Both `tasks start`s read the task before either had saved a session to it, so each made a session of its own
(work.session_of), and both launched: two Claudes editing InnerList.qml, and the PM's tasks_message went to the one
saved last. Every start (the window's Do task and Create plan, `tasks do`/`start`, tasks_run, tasks_message's new turn,
Ask) now holds the task's lock from reading its session to launching the turn (runs.launch waits until the pid file
says it runs), so the second sees the first's session alive and refuses (`tasks do` then opens the task's page; the
window shows it; tasks_run says tasks_message writes to it) or, given a message, gives it to the live turn.

A project manager and an app's conversation start the same way (#4703): two runs that reported to their PM as they
ended each saw no turn running, the second wrote SID.json over, and one report was gone though both were told "turn".
"""

import contextlib
import fcntl
import os
import re
import time

import runs

STARTING_S = 10     # a spec this new with no pid yet and no end: a turn still starting (systemd-run before turn.py)

_held = {}          # key -> [fd, depth]: reentrant within a process (tasks_run's check, then work.start inside)


class AlreadyRunning(ValueError):
    """A start refused: the task's run is alive. A ValueError, so every caller shows its message as before"""


def _key(task):
    return task.get("UID") or "task"


def starting(task):
    """The task's start lock, held while its session is read or made and its turn launched"""
    return locked(_key(task))


def unless_starting(task):
    """The task's start lock if no one holds it, without waiting: `with unless_starting(t) as got:`, got false when
    another process is starting it. The worktrees' tidy (#4698) takes it so: a start may hold its own task's lock while
    it tidies the others', and two such waiting for each other would never end."""
    return locked(_key(task), wait=False)


@contextlib.contextmanager
def locked(name, wait=True):
    """A lock of this name, whoever holds it in whatever process: a task's start, a project manager's or an app's
    conversation's (pm.py, chat.py, #4703), the file their sessions are kept in. Yields True once held; with wait
    false, False at once when another process holds it."""
    key = re.sub(r"[^A-Za-z0-9@._-]", "_", name)
    if key in _held:
        _held[key][1] += 1
        try:
            yield True
        finally:
            _held[key][1] -= 1
        return
    d = runs.RUNS / "locks"
    d.mkdir(parents=True, exist_ok=True)
    fd = os.open(d / f"{key}.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            yield False
            return
        _held[key] = [fd, 1]
        yield True
    finally:
        _held.pop(key, None)
        os.close(fd)        # closing drops the flock


def alive(sid):
    """Whether session sid has a turn running here, or one launched a moment ago whose turn.py hasn't written its pid
    yet (launch waits 1.5 s for it; systemd-run under load may take longer)"""
    if not sid:
        return False
    if runs.running(sid):
        return True
    # Not held(): Claude kept between turns for a background command is the same session, which launch gives the
    # turn to (its queue), not a second one
    try:
        at = runs.files(sid)["spec"].stat().st_mtime
    except OSError:
        return False
    return time.time() - at < STARTING_S and not runs.held(sid) and not runs.ended_since(sid, int(at * 1000))


def refuse(n, sid, how="Do task"):
    """The error of a second start: what to do instead"""
    opener = runs.settings(sid).get("opener") or ""
    by = f" (started by {opener})" if opener else ""
    raise AlreadyRunning(f"#{n} is already running{by}: {how} would start a second session in its folder. "
                         f"Its turn goes on; a message to it (tasks_message, the task's field) reaches it.")
