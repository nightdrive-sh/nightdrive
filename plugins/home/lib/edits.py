"""The edits of the pages from the command line (#5064, #5068): each takes its words and gives the rooms as saved after
it, and the id of what it added, or None. cli.py prints them.

  room, light                   as cli.py lists them
  section add ROOM TITLE | rename ROOM SECTION [TITLE] | remove ROOM SECTION | move ROOM SECTION INDEX
  section add ROOM TITLE SIDE TARGET | put ROOM SECTION SIDE TARGET         at the section TARGET (rows.py), SIDE: over or
                                under it in its column, left or right in a new column, above or below in a new row
  section share ROOM SECTION 1–4                how wide its column is beside the row's others
  section view ROOM SECTION rows|cards | closed ROOM SECTION on|off       closed: until it is opened in the window
  block add ROOM SECTION TYPE [ENTITY…]
  block rename ROOM BLOCK [NAME] | glyph ROOM BLOCK [ICON] | graph ROOM BLOCK on|off
  block days ROOM BLOCK on|off              a counting sensor's last 7 days as bars, in the curve's place
  block width ROOM BLOCK 1–5|full               how many cards wide it is, in a section shown as cards
  block look ROOM BLOCK [tile|row|slider]       how it is drawn (its type's looks); none: as its section shows them
  block light ROOM BLOCK add|remove LIGHT       in a group of lights
  block move ROOM BLOCK SECTION INDEX | remove ROOM BLOCK
  block send ROOM BLOCK TO                      to the end of another room's page, TO; a light joins its lights
  chip add ROOM ENTITY | rename ROOM CHIP [NAME] | glyph ROOM CHIP [ICON]       the row under the page's title (chips.py)
  chip move ROOM CHIP INDEX | remove ROOM CHIP

ROOM, SECTION, BLOCK and CHIP are ids; SECTION "" is the page's last. On a page that shows just its lights a BLOCK is the
light's id, and the first edit of its sections or blocks writes those out (sections.py).
"""
import chips
import colours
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


def room(args):
    what, rest = (args[0], args[1:]) if args else ("", [])
    if what == "add" and len(rest) == 1:
        return layout.add_room(rest[0])
    if what == "rename" and len(rest) == 2:
        return layout.rename_room(*rest), None
    if what == "remove" and len(rest) == 1:
        return layout.remove_room(rest[0]), None
    if what == "move" and len(rest) in (2, 3):
        return layout.move_room(rest[0], number(rest[1], "INDEX"), *rest[2:]), None
    if what == "glyph" and len(rest) in (1, 2, 3):
        return layout.set_glyph(rest[0], rest[1] if len(rest) > 1 else "", *rest[2:]), None
    if what == "colour" and len(rest) in (1, 2):
        return layout.set_colour(rest[0], rest[1] if len(rest) == 2 else ""), None
    if what == "group" and len(rest) in (1, 2):
        return layout.set_group(rest[0], rest[1] if len(rest) == 2 else ""), None
    raise layout.Refused("room add NAME | rename ROOM NAME | remove ROOM | move ROOM INDEX [HEADING] | "
                         "glyph ROOM [ICON [COLOUR]] | colour ROOM [COLOUR] | group ROOM [HEADING]. "
                         f"COLOUR: {', '.join(colours.NAMES)}")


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
    if what == "add" and len(rest) in (2, 4):
        return sections.add_section(*rest)
    if what == "put" and len(rest) == 4:
        return sections.put_section(*rest), None
    if what == "share" and len(rest) == 3:
        return sections.set_share(rest[0], rest[1], number(rest[2], "SHARE")), None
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
    raise layout.Refused("section add ROOM TITLE [SIDE TARGET] | put ROOM SECTION over|under|left|right|above|below TARGET | "
                         "share ROOM SECTION 1-4 | rename ROOM SECTION [TITLE] | remove ROOM SECTION | "
                         "move ROOM SECTION INDEX | view ROOM SECTION rows|cards | closed ROOM SECTION on|off")


def block(args):
    what, rest = (args[0], args[1:]) if args else ("", [])
    if what == "add" and len(rest) >= 3:
        return sections.add_block(rest[0], rest[1], rest[2], rest[3:])
    if what in ("rename", "glyph") and len(rest) in (2, 3):
        return sections.set_field(rest[0], rest[1], "name" if what == "rename" else "glyph",
                                  rest[2] if len(rest) == 3 else ""), None
    if what in sections.SHOWS and len(rest) == 3:
        return sections.set_field(rest[0], rest[1], what, onoff(rest[2])), None
    if what == "width" and len(rest) == 3:
        wide = rest[2] if rest[2] == "full" else number(rest[2], "a width other than full")
        return sections.set_field(rest[0], rest[1], "width", None if wide == 1 else wide), None
    if what == "look" and len(rest) in (2, 3):
        return sections.set_field(rest[0], rest[1], "look", rest[2] if len(rest) == 3 else ""), None
    if what == "light" and len(rest) == 4 and rest[2] in ("add", "remove"):
        return sections.set_light(rest[0], rest[1], rest[3], rest[2] == "add"), None
    if what == "move" and len(rest) == 4:
        return sections.move_block(rest[0], rest[1], rest[2], number(rest[3], "INDEX")), None
    if what == "send" and len(rest) == 3:
        return sections.send_block(*rest), None
    if what == "remove" and len(rest) == 2:
        return sections.remove_block(*rest), None
    raise layout.Refused("block add ROOM SECTION TYPE [ENTITY…] | rename ROOM BLOCK [NAME] | glyph ROOM BLOCK [ICON] | "
                         "graph ROOM BLOCK on|off | days ROOM BLOCK on|off | width ROOM BLOCK 1-5|full | look ROOM BLOCK [LOOK] | light ROOM BLOCK add|remove LIGHT | "
                         "move ROOM BLOCK SECTION INDEX | send ROOM BLOCK TO | remove ROOM BLOCK")


def chip(args):
    what, rest = (args[0], args[1:]) if args else ("", [])
    if what == "add" and len(rest) == 2:
        return chips.add_chip(*rest)
    if what in ("rename", "glyph") and len(rest) in (2, 3):
        return chips.set_field(rest[0], rest[1], "name" if what == "rename" else "glyph", rest[2] if len(rest) == 3 else ""), None
    if what == "move" and len(rest) == 3:
        return chips.move_chip(rest[0], rest[1], number(rest[2], "INDEX")), None
    if what == "remove" and len(rest) == 2:
        return chips.remove_chip(*rest), None
    raise layout.Refused("chip add ROOM ENTITY | rename ROOM CHIP [NAME] | glyph ROOM CHIP [ICON] | move ROOM CHIP INDEX | "
                         "remove ROOM CHIP")


WORDS = {"room": room, "light": light, "section": section, "block": block, "chip": chip}
