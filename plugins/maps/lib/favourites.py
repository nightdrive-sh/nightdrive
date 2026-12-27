#!/usr/bin/env python3
"""Maps' favourites (#5932): the places you saved, and with them your Places that have a centre (`nightdrive places`), as one
list. The window reads and changes them through this; `maps favourites` (bin/maps) shows them in a terminal.

  favourites [list] [--json]    all of them, in the user's own order (favorder.py), by name until one is moved
  favourites save               saves the place given as JSON (a place of cli.py's, with note), or changes the one whose key
                                it has: {key, name …}. → {saved, all}. With was, the values the change was made on, what
                                came by sync since stays too; with whole, all of it, one removed since is saved again
  favourites remove KEY         → {removed, all}; save of removed as it is brings it back
  favourites move KEY [AFTER]   to its place right after another, or to the first. → {all}
  favourites place KEY          makes a Place of it, or gives the Place of its name its centre. → {name, previous, all}
  favourites unplace NAME PREVIOUS    that undone → {all}
  favourites address home|work  gives it the address in the JSON {lat, lng, address, move} (homework.py). → {undo, all}
  favourites noaddress home|work      takes it away. → {undo, all}
  favourites back               either undone, undo given as JSON → {all}
  favourites watch              the list as a line of JSON, now and after each change, by the Hub's sync too; and the saved routes
                                (routestore.py), which are in the same folder, as {routes}

A favourite is favstore.py's file with saved: true, and place: the name of the Place it is as well, "" for none. A Place that
isn't a favourite has saved: false and the key place:NAME; it is changed in Settings › Network › Locations. Home and Work come
first, with which: "home" or "work" ("" for the others) and words, the names the search finds them by. order, once the user has
moved one: its number among the others.
"""
import json
import math
import os
import select
import subprocess
import sys
from pathlib import Path

import favorder
import favstore as store
import routestore

REPO = Path(__file__).resolve().parents[3]
SCRIPTS = REPO / "config/hypr/scripts"
sys.path.append(str(SCRIPTS))
sys.path.append(str(REPO / "config/quickshell/kit"))
import places  # noqa: E402
import folderwatch  # noqa: E402
import homework  # noqa: E402
import osmplace  # noqa: E402

NEAR = 200          # m between a favourite and the Place of its name, for them to be one: a centre set from the phone is a
#                     few houses off
AT = 20             # m, for a Place given by its address: moved a few houses on, it isn't the favourite left at the old one
QUIET = 0.15        # s without an event before a change is told: a sync writes many
VIEWS = ("saved", "place", "details", "radius", "which", "words", "order")     # the list's own, not the file's
USUAL = {"school": "school", "koulu": "school", "gym": "dumbbell"}


Refused = homework.Refused


def metres(a, b):
    """Between two points, near enough for short ways"""
    dlng = (a["lng"] - b["lng"] + 180) % 360 - 180
    return math.hypot((a["lat"] - b["lat"]) * 111320, dlng * 111320 * math.cos(math.radians(a["lat"])))


def spots():
    """The Places with a centre, as places of the map"""
    rows, out = places.load(), []
    first = {w: homework.find(rows, w) for w in homework.NAMES}
    for r in rows:
        c = r.get("centre")
        if not c:
            continue
        kind, address = homework.which_of(r["name"]), places.address_of(c)
        which = kind if kind and first[kind] is r else ""
        out.append({"key": "place:" + r["name"], "name": r["name"], "kind": "", "id": "", "lat": c["lat"], "lng": c["lon"], "radius": c["radius"],
                    "glyph": homework.GLYPHS.get(kind) or USUAL.get(r["name"].strip().casefold(), "map-pinned"),
                    "address": [address] if address else [], "full": [address] if address else [], "brief": address, "cc": "", "zoom": 16,
                    "box": None, "note": "", "saved": False, "place": r["name"], "which": which, "words": homework.NAMES[which] if which else ()})
    return out


def every():
    out, theirs = [], spots()
    for f in store.every():
        same = next((p for p in theirs if (places.same(p["name"], f["name"]) or p["which"] and p["which"] == homework.which_of(f["name"])) and metres(p, f) <= (AT if p["brief"] else max(NEAR, p["radius"]))), None)
        if same:
            theirs.remove(same)
        out.append({**f, "kind": osmplace.OLD_KINDS.get(f.get("kind"), f.get("kind") or ""), "saved": True, "place": same["name"] if same else "",
                    "which": same["which"] if same else "", "words": same["words"] if same else ()})
    for p in out + theirs:
        if p["which"]:      # Home and Work as a heading has them; the Place keeps its own name, which rules and reminders go by
            p["name"] = p["name"][:1].upper() + p["name"][1:]
    found = sorted(out + theirs, key=lambda p: (["home", "work", ""].index(p["which"]), p["name"].casefold(), p["key"]))
    keys = favorder.read()
    return found if keys is None else [p for p in found if p["which"]] + favorder.arrange([p for p in found if not p["which"]], keys)


def move(key, after=""):
    with store.locked():
        rows = [p for p in every() if not p["which"]]
        if key == after or not all(any(p["key"] == k for p in rows) for k in (key, after) if k):
            raise Refused("This favourite can't be moved there any more.")
        favorder.move(rows, key, after)


def save(given):
    if not isinstance(given, dict):
        raise Refused("save takes a place as JSON.")
    was, whole = ({k: v for k, v in (given.get(n) or {}).items() if k not in VIEWS} for n in ("was", "whole"))
    given = {k: v for k, v in given.items() if k not in (*VIEWS, "was", "whole")}
    try:
        key = given.get("key") or store.key_of(given)
        with store.locked():
            old = store.read(key)
            if not old:
                given = {**whole, **given}
            if not old and "lat" not in given:
                raise Refused("This favourite has been removed.")
            at = store.now()
            base = {**old, **was} if old and given.get("key") else None
            doc = {"created": at, "note": "", **(old or {}), **was, **given, "key": key, "updated": at}
            if isinstance(doc.get("name"), str):
                doc["name"] = " ".join(doc["name"].split())
            if len(doc.get("note") or "") > store.MAX_TEXT:
                raise Refused("The note is too long: at most %d characters." % store.MAX_TEXT)
            if not store.valid(doc):
                raise Refused("A favourite needs a name (at most %d characters) and a place on the map." % store.MAX_NAME)
            if old:
                doc = store.merge(base, doc, old)
            if not doc:
                raise Refused("The note was also edited on another computer, and together they are too long.")
            store.write(doc)
    except (AttributeError, KeyError, TypeError, ValueError) as e:
        raise Refused("This place can't be saved.") from e
    return doc


def remove(key, updated=None):
    """updated: only while it is as it was then (the undo of a save)"""
    try:
        with store.locked():
            old = store.read(key)
            if old and updated and old["updated"] != updated:
                raise Refused(f"{old['name']} has been changed since. You can still remove it in Maps.")
            store.file(key).unlink(missing_ok=True)
    except ValueError as e:
        raise Refused(str(e)) from e
    return old


def run_places(*args):
    """The `places` command: it also tells the phone's part of a new circle, which its file alone wouldn't"""
    p = subprocess.run([sys.executable, "-I", str(SCRIPTS / "places"), *args], capture_output=True, text=True, timeout=30)
    if p.returncode:
        raise Refused(p.stderr.strip() or "Something went wrong.")
    return json.loads(p.stdout)


def make_place(key):
    try:
        f = store.read(key)
    except ValueError as e:
        raise Refused(str(e)) from e
    if not f:
        raise Refused("This favourite has been removed.")
    there = places.find(places.load(), f["name"])
    if there and there.get("centre"):
        raise Refused(f"Reminders already use another location called {there['name']}. Rename this one first.")
    before = run_places("show", f["name"])
    run_places("centre", f["name"], str(f["lat"]), str(f["lng"]), "--json")
    return before


def keep(line, name="favourites.json"):
    """The list as it is, for the window's first frame the next time (Favourites.qml): in a file of the user's alone, as the
    favourites themselves are. Without it the window only waits for the list."""
    path = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "maps" / name
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists() or path.read_text(encoding="utf-8") != line:
            store.put(path, line)
    except (OSError, ValueError) as e:
        print(f"favourites: {path} isn't written: {e}", file=sys.stderr)


def watch():
    folderwatch.end_with_parent()
    trees = [folderwatch.Tree(store.root()), folderwatch.Tree(Path(places.path()).parent)]
    there = [t.setup() for t in trees]
    said = {}
    while True:
        for name, tell in (("favourites.json", every), ("routes.json", lambda: {"routes": routestore.every()})):
            line = json.dumps(tell(), ensure_ascii=False)
            if line != said.get(name):
                print(line, flush=True)
                said[name] = line
                keep(line, name)
        wait = None
        while True:
            ready = select.select([t.fd for t in trees], [], [], wait)[0]
            if not ready:
                break
            for i, t in enumerate(trees):
                if t.fd in ready:
                    events = t.events(0)
                    if not there[i] or not os.path.isdir(t.root) or any(mask & (folderwatch.ISDIR | folderwatch.IGNORED) for _, _, mask in events):
                        there[i] = t.setup()
            wait = QUIET


def told(p):
    what = ", ".join(w for w in (p.get("kind"), p.get("brief")) if w)
    return f"{p['name']}{f'  ({what})' if what else ''}  {p['lat']:.5f},{p['lng']:.5f}"


def main(argv):
    as_json = "--json" in argv
    do, *rest = [a for a in argv if a != "--json"] or ["list"]
    try:
        if do == "list" and not rest:
            found = every()
            if as_json:
                print(json.dumps(found, ensure_ascii=False))
            else:
                print("\n".join(told(p) for p in found) or "No favourites yet. Save a place in Maps to add one.")
            return 0
        if do == "watch" and not rest:
            watch()
        elif do == "save" and not rest:
            try:
                given = json.load(sys.stdin)
            except ValueError as e:
                raise Refused("save takes a place as JSON.") from e
            out = {"saved": save(given)}
        elif do == "remove" and len(rest) == 1:
            out = {"removed": remove(rest[0])}
        elif do == "move" and len(rest) in (1, 2):
            move(*rest)
            out = {}
        elif do == "place" and len(rest) == 1:
            out = make_place(rest[0])
        elif do == "unplace" and len(rest) == 2:
            run_places("put", *rest, "--json")
            out = {}
        elif do == "address" and len(rest) == 1:
            out = {"undo": homework.give(run_places, rest[0], json.load(sys.stdin))}
        elif do == "noaddress" and len(rest) == 1:
            out = {"undo": homework.take(run_places, rest[0])}
        elif do == "back" and not rest:
            homework.back(run_places, json.load(sys.stdin))
            out = {}
        else:
            print("usage: maps favourites [--json]", file=sys.stderr)
            return 2
    except Refused as e:
        print(e, file=sys.stderr)
        return 1
    except (OSError, subprocess.TimeoutExpired) as e:       # didn't work this time, so the caller may try again (Companion does)
        print("Your Locations didn't answer. Try again." if isinstance(e, subprocess.TimeoutExpired) else e, file=sys.stderr)
        return 3
    print(json.dumps({**out, "all": every()}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (KeyboardInterrupt, BrokenPipeError):
        sys.exit(130)
