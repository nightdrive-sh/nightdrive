#!/usr/bin/env python3
"""A project (list) pinned to the sidebar (#3908): with many projects the sidebar shows the pinned ones in an order of
the user's, and the rest folded under More.

    tasks list-pin LIST                              pin it (last among the pinned)
    tasks list-pin LIST --off                        unpin it
    tasks list-pin LIST --to up|down|top|bottom      move it among the pinned (--before LIST, --after LIST)

The place is a file `pinned` in the list's folder beside `icon` and `color` (look.py), its number among the pinned
(1, 2, …), so the Hub syncs it with the tasks. Two computers that pinned before they synced may give two lists one
number: the name decides between them, and the next move numbers them all again. A change is a snapshot, so ⌘Z and
`tasks restore` take it back.
"""

import store


def of(lst):
    """Its place among the pinned (1, 2, …), 0 when it isn't pinned"""
    f = lst["path"] / "pinned"
    try:
        n = int(f.read_text(encoding="utf-8").strip()) if f.is_file() else 0
    except (OSError, UnicodeDecodeError, ValueError):
        n = 0
    return max(n, 0)


def pinned(every=None):
    """The pinned lists in their order"""
    every = store.lists() if every is None else every
    return sorted((l for l in every if of(l)), key=lambda l: (of(l), l["name"].lower()))


def plan(lst, on=None, to=None, before=None, after=None, unarchiving=False):
    """{path: text or None (no file)} that pins, unpins or moves lst: every pinned list numbered again 1, 2, …
    unarchiving: the same change brings it back from the archive (look.py), so it may be pinned"""
    if on is not False and not unarchiving and (lst["path"] / "archived").is_file():
        # An archived project is out of the sidebar (archive.py, #3945)
        raise ValueError(f"{lst['name']} is archived: unarchive it first.")
    order = [l for l in pinned() if l["id"] != lst["id"]]
    here = next((i for i, l in enumerate(pinned()) if l["id"] == lst["id"]), None)
    if on is False:
        here = None
    elif on or to or before or after:
        if here is None:
            here = len(order)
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
                raise ValueError(f"{other['name']} isn't pinned.")
            here = at if before else at + 1
    if here is not None:
        order.insert(here, lst)
    files = {lst["path"] / "pinned": None}
    for i, l in enumerate(order):
        files[l["path"] / "pinned"] = f"{i + 1}\n"
    # Only what changes, so a sync carries no rewrite of a file that stays the same
    return {p: t for p, t in files.items() if (p.read_text(encoding="utf-8") if p.is_file() else None) != t}


def apply(files):
    for p, text in files.items():
        if text is not None:
            store.write(p, text)
        elif p.is_file():
            p.unlink()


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
    place = of(lst)
    if a.json:
        return {"id": lst["id"], "name": lst["name"], "pinned": place, "order": order, "undo": sid}
    return f"{lst['name']}: pinned, {place}. of {len(order)}." if place else f"{lst['name']}: not pinned."


def add_commands(command):
    """The command in cli.py's parser: command(name, fn) gives a subparser with --json"""
    c = command("list-pin", cmd_pin)
    c.add_argument("--off", action="store_true")
    c.add_argument("--to", choices=["up", "down", "top", "bottom"])
    c.add_argument("--before")
    c.add_argument("--after")
    c.add_argument("list")
