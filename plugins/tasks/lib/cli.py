#!/usr/bin/env python3
"""The `tasks` command's work (bin/tasks runs it): reading the tasks, and the changes Claude makes too (mcp.json).

    cli.py lists [--json]
    cli.py list [--json] [--list NAME] [--view open|today|upcoming|done|all] [--query TEXT] [--since WHEN]
                [--note-chars N] [--last-chars N] [--kind bug|feature|idea|none] [--brief]
    cli.py add [--json] [--list NAME] [--due WHEN] [--note TEXT] [--priority high|normal|low] [--waiting WHY]
               [--kind bug|feature|idea] [--repeat RULE] TITLE
    cli.py add --json --stdin       the same as JSON on stdin: {title, list, day, time, note, priority, kind, repeat}
    cli.py when [--json] [--day DAY] [--time TIME] [WHEN]     how a due reads: {due, label}
    cli.py edit [--json] [--title T] [--due WHEN | --no-due] [--note T] [--note-append T] [--list NAME] [--priority P]
                [--waiting WHY] [--kind bug|feature|idea|none] [--repeat RULE] [--step TEXT [--cmd CMD]] ID
    cli.py edit --json --stdin      the same as JSON: {id, and what changes of title, day, time, list, note, priority,
                                    kind, repeat}
    cli.py done [--json] [--with-inner] [--steps-done] ID           cli.py step [--json] (--tick|--untick|--remove K) ID
    cli.py undone [--json] ID       cli.py snooze [--json] [--until WHEN] ID
    cli.py accept [--json] ID       a plan Claude said is ready accepted: the task stays open as an effort (plan.py)
    cli.py trash [--json] ID        cli.py restore [--json] UNDO
    cli.py seen [--json] [--last TEXT] ID      its reply read: out of Needs you until the next turn (seen.py)
    cli.py move [--json] (--to up|down|top|bottom | --before ID | --after ID) ID  among those due when it is (order.py)
    cli.py move [--json] --inside --to up|down|top|bottom ID     among the tasks inside the same task (inside.py)
    cli.py list-new [--json] NAME   cli.py list-rename [--json] LIST NAME
    cli.py list-remove [--json] [--with-tasks] LIST       (lists.py)
    cli.py list-look [--json] [--icon NAME] [--color NAME] [--pinned yes|no] [--palette] [LIST]   (look.py)
    cli.py list-pin [--json] [--off] [--to up|down|top|bottom | --before LIST | --after LIST] LIST   (pin.py)
    cli.py list-archive [--json] [--off] LIST      out of the sidebar, Today and Upcoming (archive.py)
    cli.py show | start | say | run | message | thread | folder | land | try | worktrees   Tasks' (work_cli.py)
    cli.py pm ACTION LIST [TEXT]    a project's project manager (pm.py)
    cli.py chat ACTION KEY [TEXT]   another app's own Claude conversation: Story's (chat.py)
    cli.py ask (--question KEY | --text T) ID...   Ask's question, a read-only turn (ask.py)
    cli.py attach | attachments | detach    a task's files, kept beside it (attach.py)
    cli.py build [REPO] [--start]   a repo's Build button: the tasks landed since its last build (build.py)
    cli.py paste | unpaste          a picture pasted or dropped into a message field (paste.py)
    cli.py quick list|add|done      quick tasks: notifications put off with Later, and the steps of the user's own (quick.py)

A task is named by its UID (or the start of one) or by its number (#42 or 42, numbering.py). add and edit take
--parent ID: the task it goes in (work.py), after those already in it (inside.py); edit --note-file FILE (- for stdin) takes a long note, a plan.
--waiting WHY says why a task waits for the user ("" when it no longer does; set from another task's session, the
row's waiting_by names that task, whose thread has the question), --note-append adds to the end of the note,
list --since keeps the tasks done since then and --note-chars cuts the notes (track.py: what sessions track, #3878;
0: none), --last-chars the session's last lines. list --json --brief gives each task's short form, for a big list
(brief.py, #4717).
--kind is the task's type, bug, feature or idea (kind.py, #3898); list --kind keeps that type's ("none": the untyped).
--repeat makes it repeat (repeat.py, #4181): monthly:1, weekly:mon, yearly:12-24 ("" stops it); its Done adds the next.

Each change prints, with --json, the task as `list` gives it and `undo`: the id `restore` takes to put back what the
change changed (Claude's undo, config/mcp/undo.py). Errors go to stderr, written for a reader, with exit status 1.
"""

import argparse
import json
import sys
from datetime import datetime

import added
import archive
import ask
import attach
import brief
import build
import carry
import chat
import done_held
import given_mail
import ics
import inner_done
import inside
import kind
import landing
import lists
import look
import note_edit
import numbering
import pin
import plan
import order
import outside
import paste
import pm
import pm_news
import quick
import repeat
import seen
import signal_emit
import steps
import store
import track
import uncommitted
import waits_for
import when
import work
import work_cli

VIEWS = ("open", "today", "upcoming", "scheduled", "done", "all")   # scheduled: upcoming's name until #2023
DONE_MAX = 50   # the done view's newest: a list someone keeps for years would be long
PRIORITY = {"high": "1", "normal": "", "low": "9"}


def priority(task):
    p = task.get("PRIORITY", "0")
    n = int(p) if p.isdigit() else 0
    return "high" if 1 <= n <= 4 else "low" if n >= 6 else ""


is_done = store.is_done


def overdue(due, now):
    """Past its time, or a day before today: a task due today without a time isn't late until tomorrow"""
    if due is None:
        return False
    return due < now.date() if ics.is_date(due) else due < now


def row(lst, task, now, marks=None):
    """marks: seen.every(), read once for many rows; a task's own is read when none are given"""
    if marks is None:
        marks = seen.every()
    due = task.time("DUE")
    done = is_done(task)
    last, before = work.last_lines(task) if task.get(work.SESSION) else ("", "")
    return {"id": task.get("UID"), "title": task.get("SUMMARY") or "(no title)", "note": task.get("DESCRIPTION"),
            "list": lst["name"], "list_id": lst["id"], "due": ics.as_text(due), "due_label": when.label(due, now),
            "overdue": overdue(due, now) and not done,
            "priority": priority(task), "kind": kind.of(task), "done": done, "completed": ics.as_text(task.time("COMPLETED")),
            "created": ics.as_text(task.time("CREATED")), "order": order.key(task),
            "number": numbering.number(task), "parent": work.parent(task), "session": task.get(work.SESSION),
            "last": last, "last_before": before, "waiting": track.waiting(task),
            "waiting_at": track.waiting_at(task) if not done else "",
            "ready": bool(track.ready(task)) and not done, "ready_at": track.ready(task) if not done else "",
            "plan_ready": bool(plan.ready(task)) and not done, "plan_at": plan.ready(task) if not done else "",
            "accepted": bool(plan.accepted(task)),
            # A run in the project's own folder whose files wait for a commit (#4303): Uncommitted, not Ready
            "uncommitted": None if done else uncommitted.of(task, last),
            "waiting_by": track.waiting_by(task), "outside": outside.of(task), "seen": marks.get(task.get("UID")),
            "repeat": repeat.of(task), "repeat_label": repeat.label(repeat.of(task)), "steps": steps.of(task),
            # The tasks it waits for (#4369): all it names here, the open ones once mark() has seen them all
            "waits_for": [] if done else waits_for.of(task)}


def by_due(r):
    """The soonest due first, those without one last; the same due in the user's order (order.py, #3941), as the
    window's Status.byDue"""
    return (r["due"] is None, r["due"] or "", r["order"], r["created"] or "", r["id"])


def view(rows, name, now):
    today = now.date().isoformat()
    if name == "done":
        return sorted([r for r in rows if r["done"]], key=lambda r: r["completed"] or "", reverse=True)[:DONE_MAX]
    if name != "all":
        rows = [r for r in rows if not r["done"]]
    if name == "today":
        rows = [r for r in rows if r["due"] and r["due"][:10] <= today]
    elif name in ("upcoming", "scheduled"):
        rows = [r for r in rows if r["due"]]
    return sorted(rows, key=by_due)


def lists_json(every=None):
    """every: store.load() when the caller has read every list already (cmd_list, #3956)"""
    every = store.load() if every is None else every
    return [{"id": l["id"], "name": l["name"], **look.of(l), "pinned": pin.of(l), "place": pin.place(l),
             "archived": archive.of(l),
             "open": sum(1 for x, _, t in every if x["id"] == l["id"] and not is_done(t))} for l in store.lists()]


def cmd_lists(a):
    out = lists_json()
    if a.json:
        return out
    return "\n".join(f"{l['name']:<24} {l['open']} open" for l in out) or "No lists yet: tasks add makes the first."


def cmd_list(a):
    now = datetime.now().replace(second=0, microsecond=0)
    lst = store.find_list(a.list) if a.list else None
    marks = seen.every()
    loaded = store.load(lst)
    rows = [row(l, t, now, marks) for l, _, t in loaded]
    landing.mark_waiting(rows, {l["id"]: l for l, _, _ in loaded})     # Needs you's Land (#4066)
    waits_for.mark(rows, None if lst else loaded)
    words = (a.query or "").lower().split()
    rows = [r for r in rows if all(w in (r["title"] + "\n" + r["note"]).lower() for w in words)]
    if a.kind is not None:
        want = kind.check(a.kind)
        rows = [r for r in rows if r["kind"] == want]
    if not lst and a.view in ("today", "upcoming", "scheduled"):
        # An archived project's tasks are out of Today and Upcoming, as in the window (archive.py, #3945)
        gone = archive.ids()
        rows = [r for r in rows if r["list_id"] not in gone]
    rows = track.done_since(rows, track.since(a.since)) if a.since else view(rows, a.view, now)
    if a.note_chars is not None:
        for r in rows:
            r["note"] = track.cut(r["note"], max(0, a.note_chars))
    if a.last_chars is not None:
        for r in rows:
            r["last"], r["last_before"] = (track.cut(r[k], max(0, a.last_chars)) for k in ("last", "last_before"))
    if lst and a.view in ("open", "all") and not a.since:
        # One list's own, as the window shows it: by due, then in the user's order (order.py), the done ones after
        rows.sort(key=lambda r: (r["done"],) + by_due(r))
    if a.json and a.brief:
        return brief.answer(now, a.view, lst, lists_json(None if lst else loaded), rows, loaded, a.last_chars)
    if a.json:
        return {"now": now.strftime("%Y-%m-%dT%H:%M"), "view": a.view, "list": lst["name"] if lst else None,
                "lists": lists_json(None if lst else loaded), "count": len(rows), "tasks": rows}
    return "\n".join(text_row(r) for r in rows) or "No tasks."


def text_row(r):
    mark = ("[x]" if r["done"] else "[r]" if r.get("ready")     # r: ready, for the user's Done (#4054)
            else "[p]" if r.get("plan_ready") else "[ ]")          # p: its plan, for the user's Accept plan (#4121)
    due = f"  ({r['due_label']}" + (f", {r['repeat_label'][:1].lower() + r['repeat_label'][1:]}" if r.get("repeat") else "") + ")" if r["due"] else ""
    return f"{mark} {r['title']}{due}  · {r['list']}  {r['id'][:8]}"


def changed(lst, task, sid, a, verb, topic=None, **extra):
    """The change's answer; topic is the signal it sends (signal_emit.py), for the changes a rule may want. extra:
    fields of this change's own (done's outcome)"""
    store.settle(sid)
    r = dict(row(lst, task, datetime.now().replace(second=0, microsecond=0)), undo=sid, **extra)
    waits_for.mark([r])
    if topic:
        signal_emit.change(topic, r)
    if topic == "task.added":     # Claude's: a card in its run's thread, or one notification for many (#4481)
        added.told(r)
    quick.changed(task)           # its steps are quick tasks (#4488)
    return r if a.json else f"{verb}: {text_row(r)}" + (f"  {carry.words(r['carried'])}" if r.get("carried") else "")


def from_stdin(a):
    """The window's new task as JSON on stdin, so a title that starts with "--" is no option, and the day and the time
    come as the two fields they were typed in (when.at)"""
    try:
        d = json.load(sys.stdin)
    except ValueError:
        raise ValueError("The new task wasn't readable JSON.") from None
    a.title = [str(d.get("title") or "")]
    a.list, a.note = d.get("list") or None, d.get("note") or ""
    a.priority = d.get("priority") or "normal"
    if a.priority not in PRIORITY:
        raise ValueError(f"No priority {a.priority!r}: high, normal or low.")
    a.kind = d.get("kind") or ""
    a.repeat = d.get("repeat") or ""
    return when.at(d.get("day"), d.get("time"))


def cmd_add(a):
    due = from_stdin(a) if a.stdin else when.parse(a.due) if a.due else None
    title = " ".join(a.title).strip()
    if not title:
        raise ValueError("A task needs a title.")
    task = ics.Task.new(title)
    if due is not None:
        task.set_time("DUE", due)
    task.set("DESCRIPTION", a.note or "")
    task.set("PRIORITY", PRIORITY[a.priority])
    kind.set_kind(task, a.kind)
    repeat.set_rule(task, repeat.parse(a.repeat, due))
    held = None
    if a.parent:
        up_list, _, up = store.find(a.parent)
        work.set_parent(task, up.get("UID"))
        inside.put_last(task, up.get("UID"))
        a.list = a.list or up_list["id"]    # inside a task: in its list, unless one is named
        held = inner_done.hold(up.get("UID"), store.load())    # work left in it: out of Review (#4084)
    numbering.give(task)
    track.set_waiting(task, a.waiting)      # after its number: a session's own task keeps no waiting-by
    outside.note(task, numbering.number(task))
    lst = store.find_list(a.list, make=True)
    path = store.path_for(lst, task)
    sid = store.snapshot([path] + ([held[1]] if held else []), made=lst if lst.get("made") else None)
    store.save(path, task)
    if held:
        store.save(held[1], held[2])
    given_mail.note(given_mail.of_task(task), f"{title}\n{a.note or ''}")    # for a run on another computer (#4624)
    return changed(lst, task, sid, a, "Added", "task.added")


def cmd_when(a):
    """The window's reading of its day and time fields as they are typed (or a --due text): what the task will say"""
    due = when.at(a.day, a.time) if a.day is not None or a.time is not None else when.parse(" ".join(a.text))
    now = datetime.now()
    out = {"due": ics.as_text(due), "label": when.label(due, now) if due is not None else ""}
    return out if a.json else out["label"] or "No due"


def edit_stdin(a):
    """The window's edit as JSON: only the keys of what was changed, so a field left alone (a low priority, a due in
    another zone) stays exactly as the file has it"""
    try:
        d = json.load(sys.stdin)
    except ValueError:
        raise ValueError("The change wasn't readable JSON.") from None
    a.id = str(d.get("id") or "")
    a.title = d.get("title")
    a.note = d.get("note")
    a.note_base = d.get("note_base")    # the note it was started from (note_edit.py, #4765)
    a.list = d.get("list")
    a.priority = d.get("priority")
    a.waiting = d.get("waiting")    # "" when the user says it no longer waits
    a.kind = d.get("kind")          # "" for none
    a.repeat = d.get("repeat")      # "" stops it
    if "day" in d or "time" in d:
        a.due_value = when.at(d.get("day"), d.get("time"))
        a.due_set = True


def cmd_edit(a):
    a.due_set, a.note_base = False, None
    if a.stdin:
        edit_stdin(a)
    elif a.no_due or a.due:
        a.due_set, a.due_value = True, None if a.no_due else when.parse(a.due)
    if a.priority is not None and a.priority not in PRIORITY:
        raise ValueError(f"No priority {a.priority!r}: high, normal or low.")
    if a.kind is not None:
        a.kind = kind.check(a.kind)     # before anything is written: a wrong type changes nothing
    if a.note_file:
        a.note = sys.stdin.read() if a.note_file == "-" else open(a.note_file, encoding="utf-8").read()
    if a.title is None and a.note is None and a.list is None and a.priority is None and not a.due_set \
            and a.parent is None and a.waiting is None and a.note_append is None and a.kind is None and a.repeat is None \
            and a.step is None and a.waits_for is None:
        raise ValueError("Nothing to change: give --title, --due (or --no-due), --note, --note-append, --list, "
                         "--priority, --kind, --repeat, --parent, --waiting, --waits-for or --step.")
    if a.cmd is not None and a.step is None:
        raise ValueError("--cmd is a step's command: give the step with --step.")
    if a.note is not None and a.note_append is not None:
        raise ValueError("Give the whole note (--note) or what to add to it (--note-append), not both.")
    lst, path, task = store.find(a.id)
    before = f"{task.get('SUMMARY')}\n{task.get('DESCRIPTION')}"
    merged = False      # the note changed while it was being written, and both are in it
    if a.note is not None and a.note_base is not None:
        mine = note_edit.plain(a.note).strip()
        a.note, clash = note_edit.merge(a.note_base, mine, task.get("DESCRIPTION"))
        if clash:
            return {"clash": True, "note": note_edit.plain(task.get("DESCRIPTION")), "merged": a.note}
        merged = a.note != mine
    if a.parent is not None:
        up = store.find(a.parent)[2] if a.parent else None
        if up is not None and up.get("UID") == task.get("UID"):
            raise ValueError("A task can't go inside itself.")
        if up is not None and any(x[2].get("UID") == task.get("UID") for x in inner_done.ancestors(up, store.load())):
            raise ValueError("A task can't go inside a task inside it.")
        if up is not None and work.parent(task) != up.get("UID"):
            inside.put_last(task, up.get("UID"))     # after the tasks already in it, not by when it was made
        work.set_parent(task, up.get("UID") if up is not None else "")
    # An open task moved into one in Review is work left in it: out of Review (#4084)
    held = inner_done.hold(work.parent(task), store.load()) if a.parent and not is_done(task) else None
    if a.title is not None:
        if not a.title.strip():
            raise ValueError("A task needs a title.")
        task.set("SUMMARY", a.title.strip())
    if a.note is not None:
        task.set("DESCRIPTION", a.note.strip())
    if a.note_append is not None:
        track.append_note(task, a.note_append)
    if a.waiting is not None:
        track.set_waiting(task, a.waiting)
    if a.waits_for is not None:     # the tasks it waits for (#4369); empty: none
        waits_for.put(task, waits_for.parse(a.waits_for))
    if a.step is not None:      # one the user does themselves (#4205): their Done asks about it
        steps.add(task, a.step, a.cmd)
    # A session outside Tasks saying why the task waits or writing its note works on it (outside.py, #3994); a line
    # added to another task's note (a release line, a side note) doesn't, unless it names that task's own work (#4002)
    if a.waiting or a.note is not None or outside.its_work(a.note_append, numbering.number(task)):
        outside.note(task, numbering.number(task), own=task.get(work.SESSION))
    if a.priority is not None:
        task.set("PRIORITY", PRIORITY[a.priority])
    if a.kind is not None:
        kind.set_kind(task, a.kind)
    moved = []      # the tasks inside that go along to a later day (#4209)
    if a.due_set:
        moved = carry.set_due(task, a.due_value)
    if a.repeat is not None:     # after the due: a bare "monthly" takes its day from the new one
        repeat.set_rule(task, repeat.parse(a.repeat, task.time("DUE")))
    # Another list is another folder: the same file name there, the old one gone, both in the snapshot so the undo
    # puts it back where it was
    dest_list = store.find_list(a.list, make=True) if a.list is not None else lst
    dest = dest_list["path"] / path.name
    if dest != path and dest.exists():
        raise ValueError(f"{dest_list['name']} has a task with this file name already: nothing was changed.")
    sid = store.snapshot(([path] if dest == path else [path, dest]) + ([held[1]] if held else []) + [p for p, _ in moved],
                         made=dest_list if dest_list.get("made") else None)
    store.save(dest, task)
    for p, inner in ([held[1:]] if held else []) + moved:
        store.save(p, inner)
    if dest != path:
        path.unlink()
        attach.move(path, dest)     # its attachments go with it (#3894)
    if a.title is not None or a.note is not None or a.note_append is not None:
        given_mail.note(given_mail.of_task(task), "\n".join(x for x in (a.title, a.note, a.note_append) if x), before)
    return changed(dest_list, task, sid, a, "Changed", carried=len(moved), **({"merged": True} if merged else {}))


def cmd_done(a):
    """The user's Done marks it done; Claude's (its tool, a Claude session's shell) leaves it open and ready, in Needs
    you until the user has looked and marked it done (#4054). A task with open tasks inside waits for them
    (inner_done.py, #4084): Claude's done leaves it open and out of Needs you, the user's asks first (--with-inner marks
    them done too), and the last one's done puts the task they are in in Review. One done by the run of a task it is inside, with no
    session of its own, is done at once: the user checks the run's own task"""
    lst, path, task = store.find(a.id)
    if is_done(task):
        raise ValueError(f"{task.get('SUMMARY')!r} is done already.")
    every = store.load()
    left = inner_done.open_inside(task, every)
    n = numbering.number(task)
    claude = signal_emit.by() == "claude"
    if claude and left:
        # A plan split into tasks (#4121): Plan ready in Needs you for the user's Accept plan, unless they have
        # accepted it already; either way it goes to Review once the last task inside is done
        sid = store.snapshot([path])
        track.set_waiting(task, "", by=0)    # it waits for its tasks inside now, or for Accept plan
        track.set_ready(task, False)
        fresh = not plan.accepted(task)
        if fresh:
            plan.set_ready(task, True)
        outside.note(task, n, own=task.get(work.SESSION))
        store.save(path, task)
        waits = f"waits for its {inner_done.count(len(left))}"
        outcome = f"plan ready for the user's Accept plan; then it {waits}" if fresh else waits
        return changed(lst, task, sid, a, ("Plan ready, for the user to accept: then it" if fresh else "Not ready yet: it")
                       + f" {waits}, and goes to Review for the user's Done once the last of them is done",
                       outcome=outcome, open_inside=len(left), review=0)
    after = waits_for.parse(a.waits_for)
    if after and not claude:
        raise ValueError("--waits-for is Claude's done (or tasks edit's): the user's Done marks it done.")
    if claude and not inner_done.by_its_run(task, every):
        sid = store.snapshot([path])
        track.set_ready(task, True)
        waits_for.put(task, after, every)       # Ready once those are done (#4369)
        outside.note(task, n, own=task.get(work.SESSION))
        store.save(path, task)
        held = waits_for.open_of(task, waits_for.open_numbers(every))
        said = waits_for.words(held) + ", then in Review" if held else "in Review"
        return changed(lst, task, sid, a, said[0].upper() + said[1:] + ", for the user to check and mark done",
                       "task.ready", outcome=said[0].lower() + said[1:], open_inside=0, review=0)
    # Steps of the user's own not ticked (#4205): their Done asks first, as the window's does, and yes ticks them
    todo = steps.open_steps(task)
    if todo and not a.steps_done and not steps.ask(n, todo):
        raise ValueError(f"#{n} has {steps.count(len(todo))} not ticked ({todo[0]['text']}"
                         f"{' …' if len(todo) > 1 else ''}): `tasks done --steps-done {n}` ticks them and marks it done.")
    if left and not a.with_inner and not inner_done.ask(n, left):
        raise ValueError(f"#{n} has {inner_done.count(len(left))}, which a done task would leave open: "
                         f"`tasks done --with-inner {n}` marks them done too.")
    # Something still waits for the user (#4303): its run's files uncommitted in the project's own folder, or the
    # task's waiting set. Done asks first, as the window's does (it gives --anyway once the user said yes)
    held = [] if a.anyway else done_held.waits_still(task)
    if held and not done_held.ask_anyway(n, held):
        raise ValueError(f"#{n} still waits: {'; '.join(held)}. `tasks done --anyway {n}` marks it done all the same.")
    closed = [(lst, path, task)] + left
    above = inner_done.up(task, every)
    up = inner_done.review(task, every, {x[2].get("UID") for x in closed})
    nexts = repeat.follow(closed)    # a repeating task's next time (#4181), in the snapshot so Undo takes it away
    waited = {numbering.number(x[2]): waits_for.of(x[2]) for x in every}       # release clears it: for the PM's line
    freed = waits_for.release([numbering.number(x[2]) for x in closed], every)    # Ready again (#4369)
    sid = store.snapshot([x[1] for x in closed] + ([up[1]] if up else []) + [p for _, p, _ in nexts + freed])
    outside.note(task, n, own=task.get(work.SESSION))
    if todo:
        steps.tick(task)
    for _, p, t in closed:
        inner_done.close(t)
        store.save(p, t)
    for x in ([up] if up else []) + freed:
        store.save(x[1], x[2])
    repeat.save(nexts, lambda l, t: signal_emit.change("task.added", row(l, t, datetime.now())))
    # The rest of the change's signals (changed() sends the task's own): a rule may follow any of them
    for l, _, t in left + ([up] if up else []) + freed:
        signal_emit.change("task.done" if is_done(t) else "task.ready", row(l, t, datetime.now()))
    for _, _, t in closed:
        if numbering.number(t):      # its worktree goes once its branch has landed (#3905)
            work.tidy(only=numbering.number(t))
    if not claude:
        pm_news.user_done(closed, freed, waited)
    outcome = ("done, with its " + inner_done.count(len(left)) if left
               else f"done, as a piece of #{numbering.number(above[2])}'s run" if claude else "done")
    outcome += repeat.said(nexts)
    return changed(lst, task, sid, a, outcome[0].upper() + outcome[1:], "task.done", outcome=outcome,
                   open_inside=0, closed_inside=len(left), review=numbering.number(up[2]) if up else 0, **repeat.reply(nexts))


def cmd_undone(a):
    """Back among the open ones, as before it was ticked: the window's Space in Done; a ready one (#4054) is no longer"""
    lst, path, task = store.find(a.id)
    if not is_done(task) and not track.ready(task) and not plan.ready(task):
        raise ValueError(f"{task.get('SUMMARY')!r} isn't done.")
    above = inner_done.reopen_up(task, store.load())    # the done ones it is inside reopen too (#4403)
    sid = store.snapshot([path] + [p for _, p, _ in above])
    store.reopen(task)
    track.set_ready(task, False)
    plan.set_ready(task, False)
    store.save(path, task)
    for _, p, t in above:
        store.save(p, t)
    if signal_emit.by() != "claude":
        pm_news.add(lst, pm_news.undone(numbering.number(task)))
    return changed(lst, task, sid, a, inner_done.reopened_words(above),
                   reopened=[numbering.number(t) for _, _, t in above])


def cmd_snooze(a):
    lst, path, task = store.find(a.id)
    now = datetime.now()
    due = when.parse(a.until, now) if a.until else when.later(task.time("DUE"), now)
    moved = carry.set_due(task, due)     # the tasks inside go along (#4209)
    sid = store.snapshot([path] + [p for p, _ in moved])
    for p, inner in [(path, task)] + moved:
        store.save(p, inner)
    return changed(lst, task, sid, a, "Moved", "task.snoozed", carried=len(moved))


def cmd_seen(a):
    """Its reply read (seen.py): the window's page as it opens; --last is the session's last line the reader saw,
    the task's own last line when not given"""
    lst, _, task = store.find(a.id)
    last = a.last if a.last is not None else (work.last_line(task) if task.get(work.SESSION) else "")
    seen.mark(task.get("UID"), last)
    r = row(lst, task, datetime.now().replace(second=0, microsecond=0))
    return r if a.json else f"Read: {text_row(r)}"


def cmd_trash(a):
    lst, path, task = store.find(a.id)
    sid = store.snapshot([path])
    store.trash(path)
    return changed(lst, task, sid, a, "Moved to the trash", "task.trashed")


def cmd_restore(a):
    paths = store.restore(a.undo)
    quick.restored(paths)
    out = {"restored": [str(p.relative_to(store.DATA)) for p in paths]}
    return out if a.json else "Put back as it was."


def parser():
    p = argparse.ArgumentParser(prog="tasks")
    sub = p.add_subparsers(dest="cmd", required=True)

    def command(name, fn):
        c = sub.add_parser(name)
        c.add_argument("--json", action="store_true")
        c.set_defaults(fn=fn)
        return c

    command("lists", cmd_lists)
    c = command("list", cmd_list)
    c.add_argument("--list")
    c.add_argument("--view", choices=VIEWS, default="open")
    c.add_argument("--query")
    c.add_argument("--since", help="the tasks done since then: YYYY-MM-DD or YYYY-MM-DDTHH:MM, the newest first")
    c.add_argument("--note-chars", type=int, help="each note cut to this many characters (0: none)")
    c.add_argument("--last-chars", type=int, help="the session's last lines (last, last_before) cut so")
    c.add_argument("--brief", action="store_true", help="with --json, each task's short form, for a big list (#4717)")
    c.add_argument("--kind", help="only this type's: bug, feature, idea, or none for the untyped")
    c = command("add", cmd_add)
    c.add_argument("--list")
    c.add_argument("--due")
    c.add_argument("--note")
    c.add_argument("--priority", choices=tuple(PRIORITY), default="normal")
    c.add_argument("--parent")
    c.add_argument("--waiting", default="")
    c.add_argument("--kind", default="", help="its type: bug, feature or idea")
    c.add_argument("--repeat", default="", help=repeat.HELP)
    c.add_argument("--stdin", action="store_true")
    c.add_argument("title", nargs="*")
    c = command("when", cmd_when)
    c.add_argument("--day")
    c.add_argument("--time")
    c.add_argument("text", nargs="*")
    c = command("edit", cmd_edit)
    c.add_argument("--title")
    c.add_argument("--due")
    c.add_argument("--no-due", action="store_true")
    c.add_argument("--note")
    c.add_argument("--list")
    c.add_argument("--priority", choices=tuple(PRIORITY))
    c.add_argument("--parent", help="the task it goes in; empty: out of any")
    c.add_argument("--note-file")
    c.add_argument("--note-append")
    c.add_argument("--waiting", help="why it waits for the user; empty: it no longer does")
    c.add_argument("--kind", help="its type: bug, feature or idea; none (or empty) takes it away")
    c.add_argument("--repeat", help=repeat.HELP + "; empty: it no longer repeats")
    c.add_argument("--step", help="a step the user does themselves (#4205), added to its list")
    c.add_argument("--waits-for", nargs="*", help="the tasks (numbers) it waits for before Ready (#4369); none: clears it")
    c.add_argument("--cmd", help="the step's command to run, shown as a block to copy")
    c.add_argument("--stdin", action="store_true")
    c.add_argument("id", nargs="?", default="")
    c = command("done", cmd_done)
    c.add_argument("--with-inner", action="store_true", help="the open tasks inside it done too (the user's Done)")
    c.add_argument("--steps-done", action="store_true", help="its steps of the user's own ticked too (#4205)")
    c.add_argument("--anyway", action="store_true",
                   help="done though its run's files are uncommitted or it waits (#4303): the user said yes")
    c.add_argument("--waits-for", nargs="*", default=[], help="Claude's done: Ready only once these tasks are done (#4369)")
    c.add_argument("id")
    command("undone", cmd_undone).add_argument("id")
    c = command("snooze", cmd_snooze)
    c.add_argument("--until")
    c.add_argument("id")
    c = command("seen", cmd_seen)
    c.add_argument("--last")
    c.add_argument("id")
    command("trash", cmd_trash).add_argument("id")
    command("restore", cmd_restore).add_argument("undo")
    order.add_commands(command)
    lists.add_commands(command)
    look.add_commands(command)
    pin.add_commands(command)
    plan.add_commands(command)
    archive.add_commands(command)
    work_cli.add_commands(command)
    pm.add_commands(command)
    chat.add_commands(command)
    ask.add_commands(command)
    attach.add_commands(command)
    paste.add_commands(command)
    steps.add_commands(command)
    note_edit.add_commands(command)
    quick.add_commands(command)
    build.add_commands(command)
    return p


def main(argv):
    a = parser().parse_args(argv)
    try:
        out = a.fn(a)
    except (ValueError, store.NotFound) as e:
        sys.exit(str(e))
    if a.json and isinstance(out, brief.Compact):
        print(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    else:
        print(json.dumps(out, ensure_ascii=False, indent=1) if a.json else out)


if __name__ == "__main__":
    main(sys.argv[1:])
