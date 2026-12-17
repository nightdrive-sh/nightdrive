#!/usr/bin/env python3
"""A Claude action (#5012): an instruction ("publish to staging and check the page") that a session carries out.

Its session is a task's: running the action makes a task in the project, named as the action with the instruction as
its note, and starts its run, so all a run has is there: its page and conversation, Needs you when it asks or is done,
the sessions bar, Companion. While that task is open, running the action again goes on in it (one task an action, not
one a press); once it is done, the next run makes a new one.

It works in the action's folder or the project's checkout itself, never a worktree: a deploy publishes what is there.
"""

import action_gate
import action_store
import handoff
import numbering
import one_run
import remote
import runs
import store
import track
import work

FIRST = """This is the project's action "{name}", run now from Tasks' Actions: do what it says above, in {where}, which
is the project's own folder and no worktree. Deal with what goes wrong on the way where you can. It isn't development
work: change and commit nothing unless the instruction says so. Then say in a line or two how it went."""
AGAIN = """Run the action "{name}" again, now:

{instruction}"""


def task_of(state):
    """(list, path, task) of the action's last run, None without one or once it is trashed"""
    try:
        return store.find(state["task"]) if state.get("task") else None
    except (store.NotFound, ValueError):
        return None


def status(state, loaded):
    """What a Claude action's row has of its run: {running, last, number, session, asks}"""
    task = next((t for _, _, t in loaded if t.get("UID") == state.get("task")), None) if state.get("task") else None
    if task is None:
        return {"number": 0, "session": "", "asks": False}
    sid = task.get(work.SESSION)
    out = {"number": numbering.number(task) or 0, "session": sid, "asks": bool(sid and runs.state(sid)["ask"])}
    if sid and one_run.alive(sid):
        return dict(out, running={"at": state.get("at", "")})
    # How it went is the session's to say, on its task: here only that it has ended
    return dict(out, last={"at": state.get("at", ""), "ok": None, "done": store.is_done(task)})


def make(action, lst):
    """The run's task, its number"""
    import cli      # here: cli imports this file's importers
    a = cli.parser().parse_args(["add", "--json", "--list", lst["id"], "--", action["name"]])
    a.note = action["instruction"]
    return cli.cmd_add(a)


def start(action, lst, where):
    import action_state     # here: it imports this file
    import build
    with one_run.locked(f"action-{action['id']}"):       # two presses at once make one task
        state = action_state.of(action["id"])
        # Its session, though the task is marked done or trashed meanwhile: its turn goes on all the same
        if one_run.alive(state.get("session", "")):
            raise ValueError(f"{action['name']} is already running: #{state.get('number', '')}.")
        found = task_of(state)
        if found and not store.is_done(found[2]):
            n, uid = again(action, where, found)
        else:
            n, uid = anew(action, lst, where, state)
        action_state.save(action["id"], dict(state, task=uid, number=n, session=store.find(uid)[2].get(work.SESSION),
                                             at=build.now()))


def anew(action, lst, where, state):
    import action_state
    import build
    r = make(action, lst)
    # Before its start, which a timeout may cut off (tasks_action_run's): the next run then goes on in this task, and
    # no second one is started beside a session that may be at work
    action_state.save(action["id"], {**{k: v for k, v in state.items() if k != "session"}, "task": r["id"],
                                     "number": r["number"], "at": build.now()})
    try:
        go(r["number"], action, where, None, False, where)
    except BaseException as e:
        if not unclear(e) and unmake(r["id"]):
            action_state.save(action["id"], state)
        raise
    return r["number"], r["id"]


def unclear(e):
    """A start whose link to the host broke (remote.Unclear): Claude may work there, so its task stays (#5024)"""
    return getattr(e, "unclear", False)


def unmake(uid):
    """No run, no task: the one just made to the trash (the start has touched it, so its undo wouldn't). Whether it went"""
    try:
        with store.locked():
            _, path, task = store.find(uid)
            if not one_run.alive(task.get(work.SESSION)):
                store.trash(path)
                return True
    except (store.NotFound, ValueError, OSError):
        pass        # the start's own error is the one to tell
    return False


def again(action, where, found):
    n, sid, uid = numbering.number(found[2]), found[2].get(work.SESSION), found[2].get("UID")
    if one_run.alive(sid):
        raise ValueError(f"{action['name']} is already running: #{n}.")
    if sid and work.transcript(sid):
        kept = runs.settings(sid).get("dir", "")
        if kept and kept != where:      # Claude Code finds the conversation only there
            raise ValueError(f"{action['name']} ran in {kept} last, on #{n}: mark that done, and the next run is in "
                             f"{where}.")
        go(n, action, where, AGAIN.format(name=action["name"], instruction=action["instruction"]), True, "")
    else:       # its session never said anything: it begins from the note, which may be an older instruction
        with store.locked():
            _, path, task = store.find(uid)
            if action["instruction"] not in task.get("DESCRIPTION"):
                track.append_note(task, action["instruction"])
                store.save(path, task)
        go(n, action, where, None, False, where)
    return n, uid


def asks_first(uid):
    """Whether a task is the run of an action that asks before it runs: a message from another session, or a start,
    would run it again"""
    import action_state
    return any(isinstance(st, dict) and st.get("task") == uid and (action_store.by_id(aid) or {}).get("confirm")
               for aid, st in action_state.states().items())


def guard(ref):
    """A Claude session's shell starting or writing to such a task (action_gate.py)"""
    if action_gate.claude_shell() and asks_first(store.find(ref)[2].get("UID")):
        raise ValueError("That is an action's run, which asks the user first: use the tasks_action_run or tasks_message "
                         "tool, which does.")


def go(n, action, where, text, begun, given):
    """begun: its session goes on as it was, on its own model and effort"""
    model, effort = ("", "") if begun else (handoff.MODEL, handoff.EFFORT)
    extra = "" if begun else FIRST.format(name=action["name"], where=remote.said(where))
    work.start(str(n), "do", text, model, effort, given, handoff.opener(handoff.caller()), extra=extra)
