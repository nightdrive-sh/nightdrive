"""`nighthome layout …` and `nighthome devices --by-area` (#5069): the pages as a whole, for Claude's tools
(mcp.json), scripts and a terminal. JSON out, always.

  layout show                   {rev, rooms, types, chips, limits}: the pages, the kinds of block and what each takes, and what a chip does. suggested:
                                true while none are saved: what the window would begin with
  layout set                    a change on stdin (layout_change.py), all or nothing: {rev, version, summary, ids, shown:
                                where the changed pages' sections land at three widths (shown.py)}
  layout check                  the same without changing anything: {ok, summary, shown}
  layout versions               the last changes, newest first: [{id, at, by, what, undone, rooms}]
  layout back [ID]              takes a change back, the last one without an ID, and prints the rooms as `rooms` does
  layout again [ID]             makes one taken back again
  devices --by-area [--search TEXT]     what a page can have, by area, without states; sensors by search alone
"""
import json
import sys

import blocks
import chips
import claude
import history
import layout
import layout_change
import layout_chat
import rows
import sections
import shown
from layout import Refused

USAGE = "layout show | set | check | versions | back [ID] | again [ID]"


def say(what):
    print(json.dumps(what, ensure_ascii=False))


def types():
    return {t: {"takes": spec["domains"], **({"entities": "a list, or left out: the page's own lights"} if spec.get("many") else {}),
                "looks": spec["looks"], **({"flags": spec["flags"]} if spec.get("flags") else {})} for t, spec in blocks.TYPES.items()}


def show(things):
    rooms = layout.stored()
    first = {}
    if rooms is None:
        rooms, first = things.suggestion(), {"suggested": True}
    page = layout_chat.showing(rooms)
    say({"rev": history.rev(rooms), **first, **({"showing": page} if page else {}), "rooms": [claude.page(r, things) for r in rooms], "types": types(),
         "chips": {"takes": chips.DOMAINS},
         "limits": {"pages": layout.MAX_ROOMS, "sections": sections.MAX_SECTIONS, "columns": rows.MAX_COLUMNS, "share": rows.MAX_SHARE, "blocks": sections.MAX_BLOCKS, "chips": chips.MAX_CHIPS}})


def given():
    try:
        return json.loads(sys.stdin.read())
    except ValueError as e:
        raise Refused(f"not JSON: {e}")


def landing(before, after):
    pages = shown.changed(before, after)
    return {"shown": pages} if pages else {}


def put(things, only_check):
    asked = given()
    saved = layout.stored()
    start = things.suggestion() if saved is None else saved     # asked outside the settings' lock: it may take seconds
    things.read()
    if only_check:
        rooms, _ = layout_change.changed(start, asked, things)
        say({"ok": True, "summary": history.words(*history.difference(start, rooms)), **landing(start, rooms)})
        return
    ids, at = {}, {}

    def change(rooms):
        at["before"] = rooms
        rooms, new = layout_change.changed(rooms, asked, things)
        ids.update(new)
        return rooms
    rooms = layout.edit(change, base=start)
    told(at["before"], rooms)
    # No version, no undo: Claude's answer then says so by itself (config/mcp/undo.py)
    say({"rev": history.rev(rooms), **({"version": history.made[-1]} if history.made else {}),
         "summary": history.words(*history.difference(at["before"], rooms)), **({"ids": ids} if ids else {}), **landing(at["before"], rooms)})


def told(before, after):
    """The pages the change made, a card each in Home's conversation when it is that conversation's tool (#5471); one
    changed or moved is none, as a print changed in Forge is none. Only a card: nothing here fails the change"""
    had = {r["id"] for r in before}
    new = [(r["id"], r.get("name") or "") for r in after if r["id"] not in had]
    if new:
        try:
            layout_chat.claude_chat.added_here(layout_chat.KEY, new)
        except Exception:       # noqa: BLE001
            pass


def number(text):
    if not text.isdecimal():
        raise Refused(f"not a change's id: {text}")
    return int(text)


def main(args, show_rooms, things=None):
    """show_rooms: cli.py's, which the window reads"""
    what, rest = (args[0], args[1:]) if args else ("", [])
    things = things or claude.Things()
    if what == "show" and not rest:
        show(things)
    elif what in ("set", "check") and not rest:
        put(things, what == "check")
    elif what == "versions" and not rest:
        say(history.listed())
    elif what in ("back", "again") and len(rest) < 2:
        rooms, v = history.turn(number(rest[0]) if rest else None, what == "back")
        show_rooms(rooms, turned={"id": v["id"], "what": v["what"], "rooms": list(v["pages"])})
    else:
        raise Refused(USAGE)


def devices(args, things=None):
    if args[:1] != ["--by-area"] or len(args) not in (1, 3) or args[1:2] not in ([], ["--search"]):
        raise Refused("devices [--by-area [--search TEXT]]")
    say(claude.devices(things or claude.Things(), args[2] if len(args) == 3 else ""))
