"""nighthome's own commands (bin/nighthome passes them here): the rooms, what is on them, and using it (#5064, #5068).

  rooms                         the rooms as JSON {rooms: [...], suggested: bool, types: the kinds of block and looks: what their looks are called (blocks.py),
                                chips: the domains a chip takes (chips.py), palette: the colours an icon can have (colours.py), trusted: the scripts that don't ask (guard.py)}: the saved ones, or until there are any
                                Home Assistant's areas with their lights (suggested: true, not saved yet)
  rooms keep                    the same, the suggestion saved as the rooms (new: true): the window's first start.
                                Without Home Assistant's areas it saves nothing and exits 4: no rooms aren't a choice
  lights                        every light Home Assistant has, as JSON [{id, name, area, state, on, bright, dimmable}]
  devices                       everything a page can show, as JSON [{id, name, area, domain, type, detail, on}]; type
                                "chip": an alarm panel, which only a chip shows
                                --by-area [--search TEXT]: grouped, without states (layout_cli.py)
  history ID…                   sensors' last 24 hours, as JSON {id: [value or null, …]} (curves.py)
  days ID…                      counting sensors' last 7 days from Home Assistant's statistics, as JSON (days.py)
  on|off ID…                    turns lights on or off, all in one call
  bright PCT ID…                sets their brightness, 0–100 (0 turns them off)
  do ENTITY ACTION [VALUE] [--yes [--trust]]
                                anything else (act.py): on, off, run, set N, open, close, stop, lock, unlock; a light's
                                colour RRGGBB, warmth KELVIN. What opens or unlocks prints its question and exits 5
                                with nothing done, until --yes; --trust: this script needn't ask again
  trust [SCRIPT on|off]         the scripts that run without asking though they can't be read, as JSON
  room add NAME                 a new room at the end; prints the rooms and {added: ID}
  room rename ROOM NAME | room remove ROOM | room move ROOM INDEX [HEADING]
  room glyph ROOM [ICON [COLOUR]] | room colour ROOM [COLOUR] | room group ROOM [HEADING]
                                COLOUR: the icon's, a name of the palette (colours.py); none without it
  light add ROOM ID [INDEX]     a light into a room
  light remove ROOM ID | light rename ROOM ID [NAME] | light move ROOM ID INDEX
  section … | block … | chip …  a page's sections, what is in them, and the row under its title (edits.py)
  layout show | set | check     the pages as a whole, as JSON, for Claude and scripts (layout_cli.py)
  layout versions | back [ID] | again [ID]      the last changes; takes one back, or makes it again (history.py)
  chat can | show | say …       the conversation with Claude beside the pages (layout_chat.py)
  watch ID…                     their states live, a JSON line each (watch.py)

ROOM is a room's id. Every edit prints the rooms as saved after it, as `rooms` does, with the id of what it changed
(version); a refused one says why on stderr
and exits 1, a Home Assistant that isn't there exits 4.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))     # -I leaves the script's folder out
import blocks  # noqa: E402
import chips  # noqa: E402
import colours  # noqa: E402
import edits  # noqa: E402
import guard  # noqa: E402
import ha  # noqa: E402
import history  # noqa: E402
import layout  # noqa: E402


def show(rooms, **more):
    # An edit has its rooms with the keys as it wrote them, the settings file sorted. The window tells a change by the
    # text, so the same rooms must read the same: its reread after its own edit built the page anew and let go of the
    # block dragged meanwhile (#5686)
    rooms = json.loads(json.dumps(rooms, sort_keys=True))
    print(json.dumps({"rooms": rooms, "suggested": False, "types": blocks.TYPES, "looks": blocks.LOOKS, "chips": chips.DOMAINS, "palette": colours.PALETTE,
                      "trusted": guard.trusted(), **more},
                     ensure_ascii=False))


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
        show(rooms, suggested=True)


def lights_of(ids):
    bad = [i for i in ids if not layout.LIGHT.match(i)]
    if bad or not ids:
        raise layout.Refused("not a light: " + " ".join(bad) if bad else "which lights?")
    return ids


def trust(args):
    if args:
        if len(args) != 2 or args[1] not in ("on", "off") or not args[0].startswith("script.") or not blocks.ENTITY.match(args[0]):
            raise layout.Refused("trust SCRIPT on|off")
        guard.set_trusted(args[0], args[1] == "on")
    print(json.dumps(guard.trusted()))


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
            ha.switch(ha.connect(), lights_of(rest[1:]), True, edits.number(rest[0], "PCT"))
        elif cmd == "devices" and rest:
            import layout_cli
            layout_cli.devices(rest)
        elif cmd == "devices":
            print(json.dumps(ha.devices(ha.connect()), ensure_ascii=False))
        elif cmd == "history":
            import curves
            if any(not blocks.entity_ok(i, "sensor") for i in rest):
                raise layout.Refused("history takes sensors")
            print(json.dumps(curves.last_day(ha.connect(), rest)))
        elif cmd == "days":
            import days
            if any(not blocks.entity_ok(i, "sensor") for i in rest):
                raise layout.Refused("days takes sensors")
            print(json.dumps(days.last_days(rest)))
        elif cmd == "do":
            import act
            return act.main(rest)
        elif cmd == "trust":
            trust(rest)
        elif cmd in edits.WORDS:
            rooms, added = edits.WORDS[cmd](rest)
            show(rooms, **({"added": added} if added else {}), **({"version": history.made[-1]} if history.made else {}))
        elif cmd == "layout":
            import layout_cli
            layout_cli.main(rest, show)
        elif cmd == "chat":
            import layout_chat
            layout_chat.main(rest)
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
