"""Every change of the layout, so it can be taken back (#5069): the window's ⌘Z and ⇧⌘Z, `nighthome layout back`, and
the Undo of what Claude changed all read this one list.

    ~/.local/state/nightdrive/home/versions.json     {versions: [a version, oldest first]}, the last KEEP
    {id, at, by: "hand" | "claude", what, pages: {page id: [before, after]}, order: [[ids before], [ids after]],
     done, undone}

A version holds only the pages it changed, whole, as they were and as they became (null: no such page). Taking one back
puts those pages back and leaves the rest, and only while they are still as it left them: a page changed since, here, by
Claude or on another machine (a sync), refuses, so an older undo never takes newer work along.

done and undone are stamps from one growing count, 0 for neither: ⌘Z takes back what was done last, ⇧⌘Z does again what
was taken back last, until a new change (a new change's id is a stamp too). An id starts from the clock, so one Claude's
change log still names doesn't come to mean another change when this file is lost. The list stays on this machine.
"""
import contextlib
import fcntl
import hashlib
import json
import os
import time

import layout
from guard import state_dir
from layout import Refused

KEEP = 50
made = []        # the ids of this process's changes: what cli.py tells the window, and Claude's undo


def path():
    return os.path.join(state_dir(), "versions.json")


@contextlib.contextmanager
def locked():
    """One change at a time, its version with it. Taken before the settings' own lock, always in that order. A folder
    that can't be written stops the change before it is made: it couldn't be taken back"""
    try:
        os.makedirs(state_dir(), exist_ok=True)
        f = open(os.path.join(state_dir(), "versions.lock"), "a")
    except OSError as e:
        raise Refused(f"the change couldn't be kept for undo, so it wasn't made: {e}")
    with f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def sound(v):
    return (isinstance(v, dict) and all(isinstance(v.get(k), int) for k in ("id", "done", "undone")) and isinstance(v.get("what"), str)
            and isinstance(v.get("pages"), dict) and all(isinstance(p, list) and len(p) == 2 for p in v["pages"].values())
            and isinstance(v.get("order"), list) and len(v["order"]) == 2 and all(isinstance(o, list) for o in v["order"]))


def versions():
    try:
        with open(path()) as f:
            got = json.load(f)["versions"]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    return [v for v in got if sound(v)] if isinstance(got, list) else []


def write(all_):
    tmp = f"{path()}.{os.getpid()}"
    with open(tmp, "w") as f:
        json.dump({"versions": all_[-KEEP:]}, f, ensure_ascii=False)
    os.replace(tmp, path())


def stamp(all_):
    return max([int(time.time()), *(max(v["id"], v["done"], v["undone"]) + 1 for v in all_)])


def rev(rooms):
    """What a layout is known by: the same pages give the same one, whatever happened in between"""
    return hashlib.sha1(json.dumps(rooms, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]


def difference(before, after):
    """(pages, order) a change made; no pages and an order that is the same twice: nothing"""
    was, now = ({r["id"]: r for r in rooms} for rooms in (before, after))
    pages = {rid: [was.get(rid), now.get(rid)] for rid in [*was, *(r for r in now if r not in was)] if was.get(rid) != now.get(rid)}
    return pages, [list(was), list(now)]


def some(names):
    return ", ".join(names) if len(names) <= 3 else f"{len(names)} groups"


def words(pages, order):
    """A change in a line, for the window's note and Claude's notification"""
    added = [b["name"] for a, b in pages.values() if not a]
    gone = [a["name"] for a, b in pages.values() if not b]
    both = [(a, b) for a, b in pages.values() if a and b]
    renamed = [f"{a['name']} is now {b['name']}" for a, b in both if a["name"] != b["name"]]
    changed = [b["name"] for a, b in both if a["name"] == b["name"]]
    stay = [[i for i in o if i in order[0] and i in order[1]] for o in order]
    if len(renamed) > 3:
        renamed = [f"{len(renamed)} groups renamed"]
    parts = [*renamed, *([some(changed) + " changed"] if changed else []), *([some(added) + " added"] if added else []),
             *([some(gone) + " removed"] if gone else []), *(["groups in another order"] if stay[0] != stay[1] else [])]
    text = " · ".join(parts)
    return text[:1].upper() + text[1:]


def record(before, after):
    """Keeps a change just made (under locked()); its id, or None when nothing changed or it couldn't be kept"""
    pages, order = difference(before, after)
    if not pages and order[0] == order[1]:
        return None
    all_ = versions()
    vid = stamp(all_)
    try:
        write([*all_, {"id": vid, "at": int(time.time()), "by": "claude" if os.environ.get("NIGHTDRIVE_MCP") == "1" else "hand",
                       "what": words(pages, order), "pages": pages, "order": order, "done": vid, "undone": 0}])
    except OSError:
        return None         # the change is made all the same; whoever asked for it gets no id to take it back by
    made.append(vid)
    return vid


def reordered(rooms, start, end):
    """rooms put from the order `start` into `end`. One that came back (in end, not in start) goes after the one before it
    there; a page neither knows stays where it is. Refused when the pages are no longer in the order `start` had them"""
    by_id = {r["id"]: r for r in rooms}
    both = [i for i in end if i in start and i in by_id]
    then = [i for i in start if i in both]
    now = [r["id"] for r in rooms]
    if then != both:        # the change moved pages: it can be taken back only from where it put them
        if [i for i in now if i in both] != then:
            raise Refused("the groups have been moved since: not undone")
        turn = iter(both)
        now = [next(turn) if i in both else i for i in now]
    for at, i in enumerate(end):
        if i in start or i not in by_id:
            continue
        now.remove(i)
        before = next((b for b in reversed(end[:at]) if b in now), None)
        now.insert(now.index(before) + 1 if before else 0, i)
    return [by_id[i] for i in now]


def swapped(rooms, pages, order, word):
    """rooms with each of pages ({id: [from, to]}) as `to`, when it is as `from` now"""
    now = {r["id"]: r for r in rooms}
    for rid, (start, end) in pages.items():
        if now.get(rid) != start:
            name = (now.get(rid) or start or end)["name"]
            raise Refused(f"{name} has changed since: not {word}")
        if end:
            now[rid] = end
        else:
            del now[rid]
    return reordered(list(now.values()), *order)


def turn(vid, undo):
    """Takes a version back (undo) or makes it again; without an id the last one. (rooms, the version)"""
    word = "undone" if undo else "done again"
    with locked():
        all_ = versions()
        if vid is not None:
            v = next((v for v in all_ if v["id"] == vid), None)
            if not v:
                raise Refused(f"no change {vid} in the last {KEEP}")
            if undo and v["undone"] and os.environ.get("NIGHTDRIVE_MCP") == "1":
                # Claude's change, taken back with ⌘Z in the window already: its notification's Undo has what it wants, and
                # goes on to the others it stands for (config/mcp/batch.py stops at one that fails)
                return layout.stored() or [], v
            if bool(v["undone"]) == undo:
                raise Refused(f"{v['what']}: undone already" if undo else f"{v['what']}: it isn't undone")
        elif undo:
            v = max((v for v in all_ if not v["undone"]), key=lambda v: v["done"], default=None)
        else:       # only what was taken back after the newest change: that one took their place
            newest = max((v["id"] for v in all_), default=0)
            v = max((v for v in all_ if v["undone"] > newest), key=lambda v: v["undone"], default=None)
        if not v:
            raise Refused("nothing to undo" if undo else "nothing to do again")
        way = 1 if undo else -1
        pages = {rid: p[::-way] for rid, p in v["pages"].items()}
        # The log is a file of the user's: what comes from it is cleaned as a layout is
        for p in pages.values():
            p[1] = (layout.clean([p[1]]) or [None])[0]
        rooms = layout.put(lambda now: swapped(now, pages, v["order"][::-way], word))
        s = stamp(all_)
        v.update(undone=s) if undo else v.update(undone=0, done=s)
        with contextlib.suppress(OSError):
            write(all_)
    return rooms, v


def listed():
    """The versions for `nighthome layout versions`, newest first"""
    return [{"id": v["id"], "at": v.get("at"), "by": v.get("by"), "what": v["what"], "undone": bool(v["undone"]),
             "rooms": list(v["pages"])} for v in reversed(versions())]
