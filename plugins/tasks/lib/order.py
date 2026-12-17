#!/usr/bin/env python3
"""A list's tasks in the user's own order (#3507): X-APPLE-SORT-ORDER, an integer per VTODO, lowest first.

That property, not one of our own, because the CalDAV clients a sync (#2024) would meet read and write it: Nextcloud
Tasks, tasks.org (DAVx5), Apple's CalDAV Reminders. A task without one sorts by when it was made, as Nextcloud reads
it: the seconds from 2001-01-01 (Apple's epoch) to its CREATED, so a new task comes last and nothing needs writing
until the user moves one.

A move writes the moved task alone, with a value between its new neighbours'. A task is one file, and Hub merges a
file field by field (merge.py), so two computers that each moved a different task both keep their move; renumbering
the whole list on every move would have made every file a conflict. Only when the neighbours leave no integer between
them is the list renumbered, STEP apart.

A task with a due goes by it (#3941): the order only says which comes first among those due at the same time, the
same day without a time or the same day and time (group()), and a move never changes the due. In Today those may be
of several lists: their values are numbers of one scale (seconds from 2001 by default), so they sort together.

Among those, priority comes first (#4871, the user 9.12.): high, then normal, then low (rank()), each in the user's
order. A task the user moved by hand stays where it was put, whatever its priority: a move writes PLACED, the tier it
was dropped in, when that isn't its priority's, and it sorts in that tier from then on. A change of its priority takes
PLACED away (cli.py edit), and it goes among its priority's again. The values themselves stay one scale per tier, so a
move still writes the moved task alone, renumbering only its tier when there is no room.
"""

from datetime import datetime, timezone

import ics

FIELD = "X-APPLE-SORT-ORDER"
PLACED = "X-NIGHTDRIVE-PLACED"     # the tier a move put it in, when not its priority's (#4871): high, normal or low
TIERS = ("high", "normal", "low")
EPOCH = datetime(2001, 1, 1)
STEP = 1024     # the gap a renumbered list, and a move to either end, leaves: many moves between two before the next


def key(task):
    """The task's place: its own value, else the seconds from 2001 to its CREATED (0 without one)"""
    v = task.get(FIELD).strip()
    if v.lstrip("-").isdigit():
        return int(v)
    made = task.time("CREATED")
    if made is None:
        return 0
    if not isinstance(made, datetime):
        made = datetime.combine(made, datetime.min.time())
    # In UTC, as Nextcloud counts: computers in two zones then agree on the tasks no one has moved yet
    utc = made.astimezone(timezone.utc).replace(tzinfo=None)
    return int((utc - EPOCH).total_seconds())


def priority_tier(task):
    """high, normal or low, as iCalendar's PRIORITY reads (1-4 high, 6-9 low, 0 or 5 or none normal)"""
    p = task.get("PRIORITY", "0").strip()
    n = int(p) if p.isdigit() else 0
    return "high" if 1 <= n <= 4 else "low" if n >= 6 else "normal"


def tier(task):
    """The tier it sorts in: where the user put it by hand, else its priority's"""
    placed = task.get(PLACED).strip().lower()
    return placed if placed in TIERS else priority_tier(task)


def rank(task):
    """0 high, 1 normal, 2 low: the rows' `rank`, which comes before the order among those due together"""
    return TIERS.index(tier(task))


def unplace(task):
    """Back among its priority's (a change of priority, #4871)"""
    task.remove(PLACED)


def sort_key(task):
    """Ties (two made in the same second, or values copied from another app) by CREATED, then the UID, so every
    computer shows the same order"""
    return rank(task), key(task), ics.as_text(task.time("CREATED")) or "", task.get("UID")


def due(task):
    """The due as its text ("" without one): the tasks a move goes among share it"""
    return ics.as_text(task.time("DUE")) or ""


def group(tasks, task):
    """The open tasks given that move among each other with `task`: those due at the same time as it, or with no due"""
    d = due(task)
    return [t for t in tasks if due(t) == d]


def ordered(tasks):
    return sorted(tasks, key=sort_key)


def place(others, at):
    """{task: new value} that puts a task at index `at` among `others` (the list without it, in order): one entry when
    there is room between the neighbours, the whole list renumbered when there isn't"""
    before = others[at - 1] if at > 0 else None
    after = others[at] if at < len(others) else None
    if before is None and after is None:
        return {None: 0}
    if before is None:
        return {None: key(after) - STEP}
    if after is None:
        return {None: key(before) + STEP}
    lo, hi = key(before), key(after)
    if hi - lo >= 2:
        return {None: (lo + hi) // 2}
    # No room: every task STEP apart from the first's value, the moved one (None) at `at`
    rows = others[:at] + [None] + others[at:]
    base = key(others[0])
    out = {}
    for i, t in enumerate(rows):
        v = base + i * STEP
        if t is None or key(t) != v:
            out[t] = v
    return out


def target(rows, moving, up=False, down=False, top=False, bottom=False, before=None, after=None):
    """The index among the others (rows without the moved task) it goes to, or None when it would stay where it is.
    before/after: another task of the list, by UID"""
    uids = [t.get("UID") for t in rows]
    i = uids.index(moving)
    others = [u for u in uids if u != moving]
    if up:
        at = i - 1
    elif down:
        at = i + 1
    elif top:
        at = 0
    elif bottom:
        at = len(others)
    else:
        near = before or after
        if near not in others:
            raise ValueError(f"No other open task with the id {near!r} in this list.")
        at = others.index(near) + (1 if after else 0)
    if at < 0 or at > len(others) or at == i:
        return None
    return at


def dropped_tier(task, others, at):
    """The tier a task put at index `at` among `others` (in order) goes in: its own when it fits between its new
    neighbours' (the end of the high ones and the top of the normal ones are one gap; the top of the list fits a high
    one), else the one before it, or after it at the top"""
    before = others[at - 1] if at > 0 else None
    after = others[at] if at < len(others) else None
    own = TIERS.index(priority_tier(task))
    if (before is None or rank(before) <= own) and (after is None or own <= rank(after)):
        return TIERS[own]
    return tier(before if before is not None else after)


def placed(task, others, at):
    """{task: new value} as place(), among the tasks of the tier it was dropped in alone, and that tier written on
    it (PLACED) when it isn't its priority's"""
    t = dropped_tier(task, others, at)
    same = [o for o in others if tier(o) == t]
    before = sum(1 for o in others[:at] if tier(o) == t)
    if t == priority_tier(task):
        unplace(task)
    else:
        task.set(PLACED, t)
    return place(same, before)


def write(task, value):
    task.put(ics.Line(FIELD, {}, str(value)))


def cmd_move(a):
    """Another place in its list's order, among the tasks due at the same time as it (group): only the moved
    task's file is written, unless there is no room (py). Before or after a task of another list with the same
    due (Today shows them together), it goes among every list's. Next to a task inside the same task as it, or with
    --inside, it goes among those alone, whatever their dues (inside.py)"""
    import cli          # cli imports this module: its change answer is read when the command runs
    import inside
    import store
    with store.locked():
        lst, task, sid = moved(a, inside, store)
    if sid is None:
        return cli.changed(lst, task, store.snapshot([]), a, "Stays")
    return cli.changed(lst, task, sid, a, "Moved")


def moved(a, inside, store):
    """(its list, the task, the undo's id, None when it stays where it is)"""
    lst, path, task = store.find(a.id)
    if store.is_done(task):
        raise ValueError(f"{task.get('SUMMARY')!r} is done: only open tasks have a place in the list.")
    near = store.find(a.before or a.after) if (a.before or a.after) else None
    among = inside.group(task, near and near[2], a.inside)
    if among:
        loaded, rows = among
    else:
        if near and due(near[2]) != due(task):
            raise ValueError(f"{task.get('SUMMARY')!r} moves only among the tasks due when it is: "
                             "a move never changes the due (tasks edit --due does).")
        scope = None if near and due(task) and near[0]["id"] != lst["id"] else lst
        loaded = store.load(scope)
        rows = ordered(group([t for _, _, t in loaded if not store.is_done(t)], task))
    uid = task.get("UID")
    at = target(rows, uid, **{a.to: True} if a.to else {},
                      before=a.before and near[2].get("UID"), after=a.after and near[2].get("UID"))
    if at is None:
        return lst, task, None
    others = [t for t in rows if t.get("UID") != uid]
    # Inside a task the order is a plan's steps' alone (inside.py); in a list priority goes first (#4871)
    values = place(others, at) if among else placed(task, others, at)
    files = {t.get("UID"): p for _, p, t in loaded}
    writes = [(path if t is None else files[t.get("UID")], task if t is None else t, v) for t, v in values.items()]
    sid = store.snapshot([p for p, _, _ in writes])
    for p, t, v in writes:
        write(t, v)
        store.save(p, t)
    store.settle(sid)
    return lst, task, sid


def add_commands(command):
    c = command("move", cmd_move)
    where = c.add_mutually_exclusive_group(required=True)
    where.add_argument("--to", choices=("up", "down", "top", "bottom"))
    where.add_argument("--before")
    where.add_argument("--after")
    c.add_argument("--inside", action="store_true", help="among the tasks inside the same task, whatever their dues")
    c.add_argument("id")
