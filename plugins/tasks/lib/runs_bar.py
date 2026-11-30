#!/usr/bin/env python3
"""Tasks' runs for the sessions bar (#3869): `tasks runs --sessions --json`, in the shape of claude-sessions'
rows (config/topbar/scripts/claude-sessions), which adds them to the sessions it finds by their terminal windows. A
run has no window: its address is empty and `task` is its task's number, so the bar opens the task in Tasks
instead of focusing a window (Claude.qml). A run another session started (tasks_run) has its name as openerName,
so the bar groups it beside that session. A project manager's run (pm.py) has task 0 and its project's name as
`project`: the bar opens the project in Tasks, where its conversation is.

Listed: a turn running (busy, or waiting when it asks Allow or Deny), and a turn that ended in the last RECENT hours
on a task still open (idle: your turn, as a terminal session waiting at its prompt). Older ones are left to the window.
"""

import json
import time

import numbering
import pm
import runs
import store
import work

RECENT = 8 * 3600       # s a finished turn stays in the bar, on a task still open


def row(sid, st, spec, task, project=""):
    ask = st.get("ask")
    status = "waiting" if ask else "busy" if st["running"] else "idle"
    started = int(runs.files(sid)["spec"].stat().st_mtime)
    since = int((ask or {}).get("at", 0) / 1000) or int(st.get("at", 0) / 1000) or started
    return {"address": "", "pid": runs.pid_of(sid), "dir": spec.get("dir", ""), "started": started, "id": sid,
            "name": spec.get("name", ""), "status": status,
            "waitingFor": ("input needed" if ask.get("tool") == "AskUserQuestion"   # a question, as claude-sessions'
                           else f"permission: {ask.get('tool', '')}") if ask else "",
            "since": since, "pm": False, "openerPid": 0, "openerName": spec.get("opener", ""),
            "account": "", "accountDefault": True,
            "transcript": work.transcript(sid),
            "last": (work.last_line(task) if task is not None else pm.last_line(pm.lines(sid)))[:300],
            "task": (numbering.number(task) or 0) if task is not None else 0, "project": project}


def sessions():
    tasks = {t.get(work.SESSION): t for _, _, t in store.load() if t.get(work.SESSION)}
    names = {l["id"]: l["name"] for l in store.lists()}
    pms = {sid: names[lid] for lid, sid in pm.every().items() if lid in names}
    out, now = [], time.time()
    for sid, st in runs.every().items():
        task = tasks.get(sid)
        if task is None and sid not in pms:
            continue
        done = task is not None and (task.get("STATUS") or "").upper() == "COMPLETED"
        recent = st["at"] and now - st["at"] / 1000 < RECENT
        if not (st["running"] or (recent and not done)):
            continue
        try:
            spec = json.loads(runs.files(sid)["spec"].read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append(row(sid, st, spec, task, pms.get(sid, "")))
    return out
