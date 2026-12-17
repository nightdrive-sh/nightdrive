#!/usr/bin/env python3
"""A project's (list's) place in the sidebar: pinned (#3908), or among the rest, which fold under More when there are
many (#4817). Both groups have an order of the user's.

    tasks list-pin LIST                              pin it (last among the pinned)
    tasks list-pin LIST --to up|down|top|bottom      move it among the pinned (--before LIST, --after LIST)
    tasks list-pin LIST --off                        unpin it
    tasks list-pin LIST --off --to …                 move it among those not pinned (--before, --after), unpinned first

The place is a file in the list's folder beside `icon` and `color` (look.py), so the Hub syncs it with the tasks: `pinned`,
its number among the pinned (1, 2, …), or `place`, its number among the rest. One not pinned may have neither: it comes
after those placed, by name, so nothing moves before the user moves it. Two computers that pinned before they synced may
give two lists one number: the name decides between them, and the next move numbers them all again. A change is a
snapshot, so ⌘Z and `tasks restore` take it back.
"""

import store


def number(lst, name):
    f = lst["path"] / name
    try:
        n = int(f.read_text(encoding="utf-8").strip()) if f.is_file() else 0
    except (OSError, UnicodeDecodeError, ValueError):
        n = 0
    return max(n, 0)


def of(lst):
    """Its place among the pinned (1, 2, …), 0 when it isn't pinned"""
    return number(lst, "pinned")


def place(lst):
    """Its place among those not pinned (1, 2, …), 0 when it has none of its own (by name, after those that have)"""
    return 0 if of(lst) else number(lst, "place")


def pinned(every=None):
    """The pinned lists in their order"""
    every = store.lists() if every is None else every
    return sorted((l for l in every if of(l)), key=lambda l: (of(l), l["name"].lower()))


def rest(every=None):
    """Those not pinned (nor archived) in their order, as the sidebar has them (Status.js ordered)"""
    every = store.lists() if every is None else every
    return sorted((l for l in every if not of(l) and not (l["path"] / "archived").is_file()),
                  key=lambda l: (not place(l), place(l), l["name"].lower()))


def spot(lst, group, to, before, after, why):
    """Where lst goes among the others of its group (the pinned or the rest): their order without it, and the index it
    goes to. why: what is said of a before or after that isn't in the group"""
    order = [l for l in group if l["id"] != lst["id"]]
    here = next((i for i, l in enumerate(group) if l["id"] == lst["id"]), len(order))
    if to == "up":
        here = max(0, here - 1)
    elif to == "down":
        here = min(len(order), here + 1)
    elif to == "top":
        here = 0
    elif to == "bottom":
        here = len(order)
    elif before or after:
        other = store.find_list(before or after)
        at = next((i for i, l in enumerate(order) if l["id"] == other["id"]), None)
        if at is None:
            raise ValueError(f"{other['name']} {'is the one to move' if other['id'] == lst['id'] else why}.")
        here = at if before else at + 1
    return order, here


def plan(lst, on=None, to=None, before=None, after=None, unarchiving=False):
    """{path: text or None (no file)} that pins (on), unpins (on False) or moves lst in its group: every pinned list
    numbered again 1, 2, …, and of the rest those down to the last one placed
    unarchiving: the same change brings it back from the archive (look.py), so it may be pinned"""
    archived = (lst["path"] / "archived").is_file()
    move = bool(to or before or after)
    if archived and not unarchiving and (on is not False or move):
        # An archived project is out of the sidebar (archive.py, #3945)
        raise ValueError(f"{lst['name']} is archived: unarchive it first.")
    files = {}
    order = [l for l in pinned() if l["id"] != lst["id"]]
    if on is not False and (on or move or of(lst)):
        order, here = spot(lst, pinned(), to, before, after, "isn't pinned")
        order.insert(here, lst)
        files[lst["path"] / "place"] = None     # a place under More is given up by a pin
    else:
        files[lst["path"] / "pinned"] = None
        if move:
            files.update(placed(lst, to, before, after))
        elif of(lst):
            files[lst["path"] / "place"] = None     # one left from before the pin (a sync's) says nothing now
    for i, l in enumerate(order):
        files[l["path"] / "pinned"] = f"{i + 1}\n"
    # Only what changes, so a sync carries no rewrite of a file that stays the same
    return {p: t for p, t in files.items() if (p.read_text(encoding="utf-8") if p.is_file() else None) != t}


def placed(lst, to, before, after):
    """The `place` files that put lst there among the rest. Those after both it and the last one placed get none: they
    stay by name, and so does a new project among them"""
    group = rest()
    order, here = spot(lst, group, to, before, after, "is pinned or archived")
    last = max([i for i, l in enumerate(order) if place(l)], default=-1)
    order.insert(here, lst)
    if [l["id"] for l in order] == [l["id"] for l in group]:
        return {}       # where it was already
    upto = max(here, last + 1 if here <= last else last)
    return {l["path"] / "place": f"{i + 1}\n" for i, l in enumerate(order[:upto + 1])}


def apply(files):
    for p, text in files.items():
        if text is not None:
            store.write(p, text)
        elif p.is_file():
            p.unlink()


@store.locked()
def cmd_pin(a):
    lst = store.find_list(a.list)
    if a.to and (a.before or a.after) or a.before and a.after:
        raise ValueError("One of --to, --before and --after.")
    files = plan(lst, on=False if a.off else True, to=a.to, before=a.before, after=a.after)
    sid = store.snapshot(list(files)) if files else ""
    apply(files)
    if sid:
        store.settle(sid, names=True)
    order = [l["id"] for l in pinned()]
    others = [l["id"] for l in rest()]
    if a.json:
        # order: the pinned; rest: those not pinned, in the sidebar's order
        return {"id": lst["id"], "name": lst["name"], "pinned": of(lst), "place": place(lst), "order": order,
                "rest": others, "undo": sid}
    if of(lst):
        return f"{lst['name']}: pinned, {of(lst)}. of {len(order)}."
    return f"{lst['name']}: not pinned" + (f", {others.index(lst['id']) + 1}. of {len(others)}." if place(lst) else ".")


def add_commands(command):
    """The command in cli.py's parser: command(name, fn) gives a subparser with --json"""
    c = command("list-pin", cmd_pin)
    c.add_argument("--off", action="store_true")
    c.add_argument("--to", choices=["up", "down", "top", "bottom"])
    c.add_argument("--before")
    c.add_argument("--after")
    c.add_argument("list")
