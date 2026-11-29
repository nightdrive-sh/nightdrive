#!/usr/bin/env python3
"""TasksNew's commands in cli.py's parser (tasksnew/PLAN.md): a task whole, its session started or written to, its
conversation, a project's folder, and the test import from the Dashboard.

    cli.py show [--json] ID                  the task, its note whole, and the tasks inside it
    cli.py start [--json] [--plan] ID        Do task (or Create plan): its session in a terminal, new or resumed
    cli.py say [--json] [--address A] ID TEXT    to its session: typed into its window (A), else resumed with it
    cli.py thread [--json] ID                its session's conversation
    cli.py folder [--json] LIST [PATH]       where a project's sessions run on this computer (--clear: none)
    cli.py import-dashboard [--json] [--list NAME] FILE    a Dashboard todo_list JSON, as a list of its own
"""

import json
from datetime import datetime

import dashboard_import
import numbering
import store
import work


def now():
    return datetime.now().replace(second=0, microsecond=0)


def cmd_show(a):
    import cli   # here: cli imports this file
    lst, _, task = store.find(a.id)
    out = cli.row(lst, task, now())
    out["tasks"] = [cli.row(l, t, now()) for l, _, t in store.load() if work.parent(t) == task.get("UID")]
    out["tasks"].sort(key=lambda r: (r["done"], r["order"], r["number"] or 0))
    out["folder"] = work.folder(lst)
    if a.json:
        return out
    head = f"#{out['number']} {out['title']}" if out["number"] else out["title"]
    inner = "\n".join(("[x] " if r["done"] else "[ ] ") + (f"#{r['number']} " if r["number"] else "") + r["title"]
                      for r in out["tasks"])
    return "\n\n".join(x for x in (head, out["note"], inner) if x)


def cmd_start(a):
    out = work.start(a.id, "plan" if a.plan else "do")
    return out if a.json else f"#{out['number']}: " + ("resumed" if out["resumed"] else "a new session") + f" in {out['dir']}"


def cmd_say(a):
    text = " ".join(a.text).strip()
    if not text:
        raise ValueError("Nothing to say.")
    out = work.say(a.id, text, a.address or "")
    return out if a.json else ("Typed in." if out["typed"] else "Resumed with it.")


def cmd_thread(a):
    _, _, task = store.find(a.id)
    lines = work.thread(task)
    if a.json:
        return {"number": numbering.number(task), "session": task.get(work.SESSION), "thread": lines}
    return "\n\n".join(("> " if l["role"] == "user" else "") + l["text"] for l in lines) or "No conversation yet."


def cmd_folder(a):
    lst = store.find_list(a.list)
    if a.path or a.clear:
        work.set_folder(lst, "" if a.clear else a.path)
    out = {"list": lst["name"], "folder": work.folder(lst)}
    return out if a.json else out["folder"] or f"{lst['name']} has no folder on this computer."


def cmd_import(a):
    with open(a.file, encoding="utf-8") as f:
        data = json.load(f)
    out = dashboard_import.run(data, a.list)
    return out if a.json else f"Imported {out['added']} tasks into {out['list']} ({out['skipped']} there already)."


def add_commands(command):
    """The commands in cli.py's parser: command(name, fn) gives a subparser with --json"""
    command("show", cmd_show).add_argument("id")
    c = command("start", cmd_start)
    c.add_argument("--plan", action="store_true")
    c.add_argument("id")
    c = command("say", cmd_say)
    c.add_argument("--address")
    c.add_argument("id")
    c.add_argument("text", nargs="+")
    command("thread", cmd_thread).add_argument("id")
    c = command("folder", cmd_folder)
    c.add_argument("--clear", action="store_true")
    c.add_argument("list")
    c.add_argument("path", nargs="?")
    c = command("import-dashboard", cmd_import)
    c.add_argument("--list", default="Dashboard")
    c.add_argument("file")
