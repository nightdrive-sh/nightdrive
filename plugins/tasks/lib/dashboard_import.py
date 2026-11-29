#!/usr/bin/env python3
"""The Dashboard's tasks, imported to try TasksNew with real work (tasksnew/PLAN.md › The test import). The input is
the JSON the Dashboard's todo_list gives ({"tasks": [...]}): the compact rows (id, title, status, deadline, parent),
or whole tasks (description, items, stage_note too), or both mixed. Nothing goes back to the Dashboard.

- Each task keeps its Dashboard number (numbering.py), so "#3743" means the same task in both. A number already in
  Tasks is skipped, so the same file can be imported again after a fuller one, or after a first try.
- Items (the Dashboard's steps in a task) become checkboxes at the end of the note, which the window ticks.
- A link to another task ([#3174](task:3174)) becomes plain #3174, which TasksNew shows as a number.
- A parent becomes RELATED-TO (work.py), once every task of the file has its UID.
- Everything goes into one list ("Dashboard" by default), so `tasks list-remove Dashboard --with-tasks` takes it away.
"""

import re
from datetime import datetime

import ics
import numbering
import store
import work

TASK_LINK = re.compile(r"\[#(\d+)\]\(task:\d+\)")


def note(t):
    text = TASK_LINK.sub(r"#\1", str(t.get("description") or "")).strip()
    items = t.get("items") or []
    if items:
        boxes = "\n".join(("- [x] " if i.get("done") else "- [ ] ") + str(i.get("text") or "").strip() for i in items)
        text = (text + "\n\n" if text else "") + boxes
    return text


def due(t):
    day = t.get("deadline")
    if not day:
        return None
    try:
        when = datetime.strptime(day[:10], "%Y-%m-%d")
    except ValueError:
        return None
    hm = t.get("deadline_time") or t.get("deadlineTime")
    if hm and re.fullmatch(r"\d{1,2}:\d{2}(:\d{2})?", hm):
        h, m = hm.split(":")[:2]
        return when.replace(hour=int(h), minute=int(m))
    return when.date()


def build(t):
    task = ics.Task.new(str(t.get("title") or "(no title)").strip())
    task.put(ics.Line(numbering.NUMBER, {}, str(int(t["id"]))))
    task.set("DESCRIPTION", note(t))
    task.set_time("DUE", due(t))
    if t.get("status") == "done":
        task.set("STATUS", "COMPLETED")
        done_at = t.get("completed_at") or t.get("completedAt") or ""
        stamp = re.sub(r"[-:]|\.\d+", "", done_at)[:15] + "Z" if re.match(r"\d{4}-\d\d-\d\dT", done_at) else ics.stamp()
        task.put(ics.Line("COMPLETED", {}, stamp))
        task.put(ics.Line("PERCENT-COMPLETE", {}, "100"))
    return task


def run(data, list_name="Dashboard"):
    rows = data.get("tasks") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ValueError("Not a Dashboard todo_list JSON: no list of tasks in it.")
    # A file may have the same task twice (a compact row and the whole task): the fuller one counts
    by_id = {}
    for t in rows:
        if isinstance(t, dict) and str(t.get("id", "")).isdigit():
            old = by_id.get(int(t["id"]), {})
            by_id[int(t["id"])] = {**old, **{k: v for k, v in t.items() if v not in (None, "", [])}}
    have = {numbering.number(task): task.get("UID") for _, _, task in store.load()}
    lst = store.find_list(list_name, make=True)
    made, uids = [], {}
    for n, t in sorted(by_id.items()):
        if n in have:
            uids[n] = have[n]
            continue
        task = build(t)
        uids[n] = task.get("UID")
        made.append((n, t, task))
    for n, t, task in made:
        up = t.get("parent")
        if str(up or "").isdigit() and int(up) in uids:
            work.set_parent(task, uids[int(up)])
        store.save(store.path_for(lst, task), task)
    return {"list": lst["name"], "added": len(made), "skipped": len(by_id) - len(made)}
