#!/usr/bin/env python3
"""Tasks' runs for the sessions bar (#3869): `tasks runs --sessions --json`, in the shape of claude-sessions'
rows (config/topbar/scripts/claude-sessions), which adds them to the sessions it finds by their terminal windows. A
run has no window: its address is empty and `task` is its task's number, so the bar opens the task in Tasks
instead of focusing a window (Claude.qml). A run another session started (tasks_run) has its name as openerName,
so the bar groups it beside that session. A project manager's run (pm.py) has task 0 and its project's name as
`project`: the bar opens the project in Tasks, where its conversation is.

pmName (#3981): the name of the project manager of the task's project, when it has one, so the bar groups every
session of a project's task beside its PM (SessionGroups.js), also one nobody opened (Do task, a terminal, a resumed
session); a run's own opener goes first. A PM's run has neither: a task reporting to it (tasks_pm_message) used to
be kept as its opener, and the bar then put the PM under that task. `tasks runs --sessions --pms --json` adds the
same names for the windows' sessions, by session id and by task number (claude-sessions: a terminal's NIGHTDRIVE_TASK
or its worktree), as {rows, pms, looks}.

projectIcon and projectColor (#3979): a PM's run carries its project's own icon and colour (look.py, as Tasks' project
heading draws them), so its chip in the bar shows the project's rocket rather than the bar's generic icons; "" for a
project without them, and for every task's run. looks gives the same by session id for a PM shown in a terminal.

Listed: a turn running (busy, or waiting when it asks Allow or Deny), and a turn that ended in the last RECENT hours
on a task still open (idle: your turn, as a terminal session waiting at its prompt). Older ones are left to the window.
An idle run whose task's due is ahead (snoozed or put off to a later day, #3950, or a time later today, #4514) is left
out too: it waits for then, not for you, until its due comes or you write to it (a turn runs). One that asks stays;
one whose task waits for you or is Ready is held till its due, as Needs you holds it (Status.js held, #4487).
So is one whose plan you have accepted (plan.py, #4121): the effort waits for its tasks inside, not for you.
One whose Claude waits for an agent or a command it left in the background is busy, not idle (#6345): it goes on by
itself as that ends, so its chip doesn't call you, nor session.status say waiting (background_work.goes_on).

A task inside another whose run is running (busy or asking) hides that other's idle row, at any depth (#4499): its
finished turn's ✓ beside the run still going on inside it read as if the whole were done. The running row carries
the nearest hidden one's number and title (parentTask, parentTitle), which its chip names; once nothing inside runs,
the row is back as it was. Only the bar's and Companion's rows: Tasks' Needs you and its count read the tasks.

Companion shows them as tiles of their own (config/companion/lib/taskruns.py, #3919), so a row also has `title` (the
task's whole title: the name is cut), `list` (its list's name) and `ask` (what the turn waits to be allowed or asks
with choices, runs.asking's {id, tool, input, at}; its input dropped, `big`, past MAX_ASK characters), which the bar
leaves alone.

Its account (#3944) is the one it was started on (runs.settings' config, kept before Claude Code has written anything),
named as claude-sessions names a window's, so the bar files it under that account's Claude menu.
"""

import json
import time
from datetime import datetime

import account
import background_work
import heads
import look
import plan
import numbering
import pm
import runs
import store
import track
import work

DEPTH = 20              # levels looked up from a running task: a loop of parents must not hang the bar
RECENT = 8 * 3600       # s a finished turn stays in the bar, on a task still open
MAX_ASK = 200_000       # characters of an ask's input carried in a row: the bar reads every row often (claude-notify's limit)


def shown_ask(ask):
    """The ask as a row carries it: its input only while not too long to read (Companion then offers Deny alone)"""
    if not ask:
        return None
    if len(json.dumps(ask.get("input") or {}, ensure_ascii=False)) <= MAX_ASK:
        return ask
    return {k: v for k, v in ask.items() if k != "input"} | {"input": {}, "big": True}


def account_of(sid):
    """(name, default?) of the account the run is on: claude-sessions' account and accountDefault"""
    conf = runs.settings(sid).get("config", "")
    if not conf or account.norm(conf) == account.norm(account.DEFAULT_DIR):
        return "", True
    return account.name_of(conf), False


def row(sid, st, spec, task, project="", list_name="", pm_name="", project_look=None):
    ask = st.get("ask")
    last = (work.last_line(task) if task is not None else pm.last_line(pm.lines(sid)))[:300]
    goes_on = background_work.goes_on(st, task, last, task is not None and bool(plan.ready(task)))
    status = "waiting" if ask else "busy" if st["running"] or goes_on else "idle"
    started = int(runs.files(sid)["spec"].stat().st_mtime)
    acc, acc_default = account_of(sid)
    since = int((ask or {}).get("at", 0) / 1000) or int(st.get("at", 0) / 1000) or started
    return {"address": "", "pid": runs.pid_of(sid), "dir": spec.get("dir", ""), "started": started, "id": sid,
            "name": spec.get("name", ""), "status": status,
            "waitingFor": ("input needed" if ask.get("tool") == "AskUserQuestion"   # a question, as claude-sessions'
                           else f"permission: {ask.get('tool', '')}") if ask else "",
            "since": since, "pm": False, "openerPid": 0, "openerName": spec.get("opener", "") if task is not None else "", "pmName": pm_name,
            "account": acc, "accountDefault": acc_default,
            "transcript": work.transcript(sid),
            "last": last,
            # Busy, but no turn runs: what it waits for, so no one takes it for a turn that is stuck (#6345)
            "background": background_work.words(st["background"]) if goes_on and not st["running"] else "",
            "task": (numbering.number(task) or 0) if task is not None else 0, "project": project,
            "title": (task.get("SUMMARY") or "") if task is not None else "", "list": list_name or project,
            "ask": shown_ask(ask),
            "projectIcon": (project_look or {}).get("icon", ""), "projectColor": (project_look or {}).get("color", "")}


def put_off(task, st, now=None):
    """Whether an idle run waits for its task's due ahead rather than for the user (#3950): a later day, or a time
    later today (#4514). One that waits for the user too (waiting, Ready) is held as Needs you holds it (Status.js
    held, #4487): Forge's run at rest showed all day for a print at home at 18. A turn running or asking shows."""
    if task is None or st["running"] or st.get("ask"):
        return False
    at = task.time("DUE")
    if at is None:
        return False
    now = now or datetime.now()
    return at > now if isinstance(at, datetime) else at > now.date()


def accepted(task, st):
    """Whether an idle run is a plan the user has accepted (#4121): an effort that waits for its tasks inside now, not
    for the user, so its finished turn is no longer theirs to look at"""
    if task is None or st["running"] or st.get("ask") or track.waiting(task):
        return False
    return bool(plan.accepted(task)) and not plan.ready(task)


def pm_names(heads, lists, every):
    """{session id or "#N": its project's PM's name} for every task with a session (sid) or a number (#N) in a
    project that has a PM; heads: heads.heads()' (list, path, session, number)"""
    led = {l["id"]: pm.name(l) for l in lists if l["id"] in every}
    out = {}
    for lst, _, sid, n in heads:
        name = led.get((lst or {}).get("id"))
        if not name:
            continue
        if sid:
            out[sid] = name
        if n:
            out[f"#{n}"] = name
    return out


def hide_parents(shown, lists):
    """shown: [(row, task)] of the rows with a task. The rows to show: an idle row whose task has a running one inside
    it (any depth) left out, and that running one's row given the nearest such parent's number and title (#4499). A
    parent with no row of its own is looked up by its file's name (store.file_for) to go on upward."""
    by_uid = {t.get("UID"): (r, t) for r, t in shown if t.get("UID")}

    def task_of(uid):
        if uid in by_uid:
            return by_uid[uid][1]
        for lst in lists:
            t = heads.task(store.file_for(lst, uid))
            if t is not None:
                return t
        return None

    hidden = set()
    for r, t in shown:
        if r["status"] == "idle":
            continue
        uid, seen = work.parent(t), {t.get("UID")}
        for _ in range(DEPTH):
            if not uid or uid in seen:
                break
            seen.add(uid)
            above = by_uid.get(uid)
            if above and above[0]["status"] == "idle":
                hidden.add(uid)
                if "parentTask" not in r:
                    r["parentTask"], r["parentTitle"] = above[0]["task"], above[0]["title"]
            parent = task_of(uid)
            uid = work.parent(parent) if parent is not None else ""
    return [r for r, t in shown if t.get("UID") not in hidden]


def sessions(with_pms=False):
    """The rows; with_pms: {rows, pms} with pm_names, read from the same load"""
    # Each task's session and number from heads' cache, and only the tasks shown parsed whole (#4003): a full
    # store.load() took ~0.09 s of every poll
    every_head = heads.heads()
    lists, every = store.lists(), pm.every()
    tasks = {sid: (lst, path) for lst, path, sid, _ in every_head if sid}
    names = {l["id"]: l["name"] for l in lists}
    pms = {sid: names[lid] for lid, sid in every.items() if lid in names}
    # Each PM's project's own icon and colour, by its session id, for its chip (#3979)
    by_id = {l["id"]: l for l in lists}
    looks = {sid: look.of(by_id[lid]) for lid, sid in every.items() if lid in by_id}
    led = pm_names(every_head, lists, every)
    out, shown, now = [], [], time.time()
    for sid, st in runs.every().items():
        lst, path = tasks.get(sid, (None, None))
        if path is None and sid not in pms:
            continue
        recent = st["at"] and now - st["at"] / 1000 < RECENT
        if not (st["running"] or recent):
            continue
        task = heads.task(path) if path is not None else None
        if path is not None and task is None:
            continue    # gone since heads() looked
        done = task is not None and (task.get("STATUS") or "").upper() == "COMPLETED"
        if not (st["running"] or not done) or put_off(task, st) or accepted(task, st):
            continue
        try:
            spec = json.loads(runs.files(sid)["spec"].read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        r = row(sid, st, spec, task, pms.get(sid, ""), (lst or {}).get("name", ""),
                led.get(sid, "") if task is not None else "", looks.get(sid) if task is None else None)
        out.append(r)
        if task is not None:
            shown.append((r, task))
    hidden = {id(r) for r, _ in shown} - {id(r) for r in hide_parents(shown, lists)}
    out = [r for r in out if id(r) not in hidden]
    return {"rows": out, "pms": led, "looks": looks} if with_pms else out
