"""nighthome's own commands (bin/nighthome passes them here): the rooms, the lights, and switching them (#5064).

  rooms                         the rooms as JSON {rooms: [...], suggested: bool}: the saved ones, or until there are
                                any Home Assistant's areas with their lights (suggested: true, not saved yet)
  rooms keep                    the same, the suggestion saved as the rooms (new: true): the window's first start.
                                Without Home Assistant's areas it saves nothing and exits 4: no rooms aren't a choice
  lights                        every light Home Assistant has, as JSON [{id, name, area, state, on, bright, dimmable}]
  on|off ID…                    turns lights on or off, all in one call
  bright PCT ID…                sets their brightness, 0–100 (0 turns them off)
  room add NAME                 a new room at the end; prints the rooms and {added: ID}
  room rename ROOM NAME | room remove ROOM | room move ROOM INDEX
  light add ROOM ID [INDEX]     a light into a room (at INDEX: an undo puts one back in its place)
  light remove ROOM ID | light rename ROOM ID [NAME] | light move ROOM ID INDEX
  watch ID…                     the lights live, a JSON line each (watch.py)

ROOM is a room's id. Every edit prints the rooms as saved after it, as `rooms` does; a refused one says why on stderr
and exits 1, a Home Assistant that isn't there exits 4.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))     # -I leaves the script's folder out
import ha  # noqa: E402
import layout  # noqa: E402


def show(rooms, **more):
    print(json.dumps({"rooms": rooms, "suggested": False, **more}, ensure_ascii=False))


def rooms_now(keep=False):
    saved = layout.stored()
    if saved is not None:
        show(saved)
        return
    rooms = layout.suggest(ha.lights(ha.connect(), need_areas=keep))
    if keep:
        saved, kept = layout.keep(rooms)
        show(saved, new=kept)
    else:
        print(json.dumps({"rooms": rooms, "suggested": True}, ensure_ascii=False))


def number(text, what):
    try:
        return int(text)
    except ValueError:
        raise layout.Refused(f"{what} must be a number: {text}")


def lights_of(ids):
    bad = [i for i in ids if not layout.LIGHT.match(i)]
    if bad or not ids:
        raise layout.Refused("not a light: " + " ".join(bad) if bad else "which lights?")
    return ids


def room(args):
    what, rest = (args[0], args[1:]) if args else ("", [])
    if what == "add" and len(rest) == 1:
        rooms, rid = layout.add_room(rest[0])
        show(rooms, added=rid)
    elif what == "rename" and len(rest) == 2:
        show(layout.rename_room(*rest))
    elif what == "remove" and len(rest) == 1:
        show(layout.remove_room(rest[0]))
    elif what == "move" and len(rest) == 2:
        show(layout.move_room(rest[0], number(rest[1], "INDEX")))
    else:
        raise layout.Refused("room add NAME | rename ROOM NAME | remove ROOM | move ROOM INDEX")


def light(args):
    what, rest = (args[0], args[1:]) if args else ("", [])
    if what == "add" and len(rest) in (2, 3):
        show(layout.add_light(rest[0], rest[1], number(rest[2], "INDEX") if len(rest) == 3 else None))
    elif what == "remove" and len(rest) == 2:
        show(layout.remove_light(*rest))
    elif what == "rename" and len(rest) in (2, 3):
        show(layout.rename_light(rest[0], rest[1], rest[2] if len(rest) == 3 else ""))
    elif what == "move" and len(rest) == 3:
        show(layout.move_light(rest[0], rest[1], number(rest[2], "INDEX")))
    else:
        raise layout.Refused("light add ROOM ID [INDEX] | remove ROOM ID | rename ROOM ID [NAME] | move ROOM ID INDEX")


def main(args):
    cmd, rest = (args[0], args[1:]) if args else ("", [])
    try:
        if cmd == "rooms":
            rooms_now(keep=rest == ["keep"])
        elif cmd == "lights":
            print(json.dumps(ha.lights(ha.connect()), ensure_ascii=False))
        elif cmd in ("on", "off"):
            ha.switch(ha.connect(), lights_of(rest), cmd == "on")
        elif cmd == "bright" and rest:
            ha.switch(ha.connect(), lights_of(rest[1:]), True, number(rest[0], "PCT"))
        elif cmd == "room":
            room(rest)
        elif cmd == "light":
            light(rest)
        elif cmd == "watch":
            import watch
            watch.main(rest)
        else:
            print(__doc__.split("\n\n", 1)[1].rstrip(), file=sys.stderr)
            return 2
    except layout.Refused as e:
        print(f"nighthome: {e}", file=sys.stderr)
        return 1
    except ha.Unreachable as e:
        print(str(e), file=sys.stderr)
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
