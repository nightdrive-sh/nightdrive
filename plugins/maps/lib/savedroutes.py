#!/usr/bin/env python3
"""Maps' saved routes (#6083): the ones the user put away with a name, for the day they go. The window saves and opens them;
`maps routes` (bin/maps) lists them in a terminal. The files are routestore.py's.

  savedroutes [list] [--json]   all of them, by name
  savedroutes save              saves the route given as JSON: { name, places, mode … }, or with a key changes that one ({ key, name }
                                alone renames it). One removed since is saved again when all of it is given. → {saved, all}
  savedroutes remove KEY        → {removed, all}; save of removed as it is brings it back

The window hears of changes, the Hub's too, from `favourites watch`, which looks at the same folder.
"""
import json
import sys

import favstore as store
import routestore as routes

MODES = {"car": "by car", "bike": "by bike", "foot": "on foot"}


class Refused(Exception):
    """Said to the user as it is"""


def save(given):
    if not isinstance(given, dict):
        raise Refused("save takes a route as JSON.")
    try:
        with store.locked():
            key = given.get("key") or routes.new_key()
            old = routes.read(key)
            if not old and "places" not in given:
                raise Refused("This route has been removed.")
            at = store.now()
            doc = {"pick": None, "start": None, "winter": None, "way": None, "enough": None, "created": at, **(old or {}), **given, "key": key, "updated": at}
            if isinstance(doc.get("name"), str):
                doc["name"] = " ".join(doc["name"].split())
            if not routes.valid(doc):
                raise Refused("A saved route needs a name (at most %d characters), a start and a destination." % store.MAX_NAME)
            routes.write(doc)
    except (TypeError, ValueError) as e:
        raise Refused("This route can't be saved.") from e
    return doc


def remove(key):
    try:
        with store.locked():
            old = routes.read(key)
            routes.file(key).unlink(missing_ok=True)
    except ValueError as e:
        raise Refused(str(e)) from e
    return old


def told(d):
    stops = len(d["places"]) - 2
    return f"{d['name']}  ({MODES[d['mode']]}{f', {stops} stop' + ('s' if stops > 1 else '') if stops else ''})"


def main(argv):
    as_json = "--json" in argv
    do, *rest = [a for a in argv if a != "--json"] or ["list"]
    try:
        if do == "list" and not rest:
            found = routes.every()
            print(json.dumps(found, ensure_ascii=False) if as_json
                  else "\n".join(told(d) for d in found) or "No saved routes yet. Save one in Maps with f while it is open.")
            return 0
        if do == "save" and not rest:
            try:
                given = json.load(sys.stdin)
            except ValueError as e:
                raise Refused("save takes a route as JSON.") from e
            out = {"saved": save(given)}
        elif do == "remove" and len(rest) == 1:
            out = {"removed": remove(rest[0])}
        else:
            print("usage: maps routes [--json]\n       maps routes open NAME", file=sys.stderr)
            return 2
    except Refused as e:
        print(e, file=sys.stderr)
        return 1
    except OSError as e:
        print(e, file=sys.stderr)
        return 3
    print(json.dumps({**out, "all": routes.every()}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (KeyboardInterrupt, BrokenPipeError):
        sys.exit(130)
