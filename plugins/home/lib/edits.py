"""The edits of the pages from the command line (#5064, #5068): each takes its words and gives the rooms as saved after
it, and the id of what it added, or None. cli.py prints them.

  room, light                   as cli.py lists them
  room back ROOM BEFORE AFTER   the room as it was (JSON), if it is still as AFTER says: the window's undo
  section add ROOM TITLE | rename ROOM SECTION [TITLE] | remove ROOM SECTION | move ROOM SECTION INDEX
  section view ROOM SECTION rows|cards | closed ROOM SECTION on|off       closed: until it is opened in the window
  block add ROOM SECTION TYPE [ENTITY…]
  block rename ROOM BLOCK [NAME] | glyph ROOM BLOCK [ICON] | graph ROOM BLOCK on|off
  block light ROOM BLOCK add|remove LIGHT       in a group of lights
  block move ROOM BLOCK SECTION INDEX | remove ROOM BLOCK

ROOM, SECTION and BLOCK are ids; SECTION "" is the page's last. On a page that shows just its lights a BLOCK is the
light's id, and the first edit of its sections or blocks writes those out (sections.py).
"""
import json

import layout
import sections


def number(text, what):
    try:
        return int(text)
    except ValueError:
        raise layout.Refused(f"{what} must be a number: {text}")


def onoff(text):
    if text not in ("on", "off"):
        raise layout.Refused(f"on or off, not {text}")
    return text == "on"


def given(text):
    try:
        return json.loads(text)
    except ValueError:
        raise layout.Refused("not JSON")


def room(args):
    what, rest = (args[0], args[1:]) if args else ("", [])
    if what == "add" and len(rest) == 1:
        return layout.add_room(rest[0])
    if what == "rename" and len(rest) == 2:
        return layout.rename_room(*rest), None
    if what == "remove" and len(rest) == 1:
        return layout.remove_room(rest[0]), None
    if what == "move" and len(rest) == 2:
        return layout.move_room(rest[0], number(rest[1], "INDEX")), None
    if what == "glyph" and len(rest) in (1, 2):
        return layout.set_glyph(rest[0], rest[1] if len(rest) == 2 else ""), None
    if what == "group" and len(rest) in (1, 2):
        return layout.set_group(rest[0], rest[1] if len(rest) == 2 else ""), None
    if what == "back" and len(rest) == 3:
        return layout.put_back(rest[0], given(rest[1]), given(rest[2])), None
    raise layout.Refused("room add NAME | rename ROOM NAME | remove ROOM | move ROOM INDEX | glyph ROOM [ICON] | "
                         "group ROOM [HEADING]")


def light(args):
    what, rest = (args[0], args[1:]) if args else ("", [])
    if what == "add" and len(rest) in (2, 3):
        return layout.add_light(rest[0], rest[1], number(rest[2], "INDEX") if len(rest) == 3 else None), None
    if what == "remove" and len(rest) == 2:
        return layout.remove_light(*rest), None
    if what == "rename" and len(rest) in (2, 3):
        return layout.rename_light(rest[0], rest[1], rest[2] if len(rest) == 3 else ""), None
    if what == "move" and len(rest) == 3:
        return layout.move_light(rest[0], rest[1], number(rest[2], "INDEX")), None
    raise layout.Refused("light add ROOM ID [INDEX] | remove ROOM ID | rename ROOM ID [NAME] | move ROOM ID INDEX")


def section(args):
    what, rest = (args[0], args[1:]) if args else ("", [])
    if what == "add" and len(rest) == 2:
        return sections.add_section(*rest)
    if what == "rename" and len(rest) in (2, 3):
        return sections.rename_section(rest[0], rest[1], rest[2] if len(rest) == 3 else ""), None
    if what == "remove" and len(rest) == 2:
        return sections.remove_section(*rest), None
    if what == "move" and len(rest) == 3:
        return sections.move_section(rest[0], rest[1], number(rest[2], "INDEX")), None
    if what == "view" and len(rest) == 3:
        return sections.set_view(*rest), None
    if what == "closed" and len(rest) == 3:
        return sections.set_closed(rest[0], rest[1], onoff(rest[2])), None
    raise layout.Refused("section add ROOM TITLE | rename ROOM SECTION [TITLE] | remove ROOM SECTION | move ROOM SECTION "
                         "INDEX | view ROOM SECTION rows|cards | closed ROOM SECTION on|off")


def block(args):
    what, rest = (args[0], args[1:]) if args else ("", [])
    if what == "add" and len(rest) >= 3:
        return sections.add_block(rest[0], rest[1], rest[2], rest[3:])
    if what in ("rename", "glyph") and len(rest) in (2, 3):
        return sections.set_field(rest[0], rest[1], "name" if what == "rename" else "glyph",
                                  rest[2] if len(rest) == 3 else ""), None
    if what == "graph" and len(rest) == 3:
        return sections.set_field(rest[0], rest[1], "graph", onoff(rest[2])), None
    if what == "light" and len(rest) == 4 and rest[2] in ("add", "remove"):
        return sections.set_light(rest[0], rest[1], rest[3], rest[2] == "add"), None
    if what == "move" and len(rest) == 4:
        return sections.move_block(rest[0], rest[1], rest[2], number(rest[3], "INDEX")), None
    if what == "remove" and len(rest) == 2:
        return sections.remove_block(*rest), None
    raise layout.Refused("block add ROOM SECTION TYPE [ENTITY…] | rename ROOM BLOCK [NAME] | glyph ROOM BLOCK [ICON] | "
                         "graph ROOM BLOCK on|off | light ROOM BLOCK add|remove LIGHT | "
                         "move ROOM BLOCK SECTION INDEX | remove ROOM BLOCK")


WORDS = {"room": room, "light": light, "section": section, "block": block}
