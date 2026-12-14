"""A page's chips (#5128): the row of small readings under its title, a temperature, a lock, an alarm, and their edits by
hand, `nighthome chip …`.

    chips: [{id, entity, name?, glyph?}]        a key of the room's own beside its sections (layout.py)

A chip only shows: there is nothing to press on one, so it needs no question (guard.py), and what it may show is wider
than what a block does: an alarm panel, read and never armed or disarmed. `name` and `glyph` are the user's own, as a
block's (blocks.py); without a name the chip says its value alone. What it says, and what needs a look, is the
window's (app/Chips.js).

A Home older than this one keeps the list as it came, as it does any key of a room it doesn't know (layout.clean); so
does this one with a chip it can't show.
"""
import blocks
import layout
import sections
from layout import Refused

DOMAINS = ["sensor", "binary_sensor", "lock", "cover", "climate", "alarm_control_panel"]
KEYS = ("id", "entity", "name", "glyph")
MAX_CHIPS = 20      # on a page: what an edit may add up to, never a cut of what is there


def entity_ok(eid):
    return isinstance(eid, str) and bool(blocks.ENTITY.match(eid)) and eid.split(".", 1)[0] in DOMAINS


def problem(c):
    """Why c isn't a chip this Home can show, in words for whoever wrote it; None when it is one"""
    if not isinstance(c, dict):
        return "a chip is an object"
    if not entity_ok(c.get("entity")):
        return f"a chip takes one entity ({', '.join(DOMAINS)}), not {c.get('entity')!r}"
    if "name" in c and (not isinstance(c["name"], str) or not c["name"].strip() or len(c["name"]) > blocks.MAX_NAME):
        return f"name is a text of 1–{blocks.MAX_NAME} characters"
    if "glyph" in c and (not isinstance(c["glyph"], str) or not blocks.GLYPH.match(c["glyph"])):
        return "glyph is an icon's name (a Lucide one: thermometer)"
    return None


def clean(chips, rid):
    """Each chip with an id of its own, its name and icon dropped when they make no sense, everything else as it came: one
    whose entity this Home doesn't take, or that has none, is a newer Home's, shown as that and kept"""
    given = [c for c in chips if isinstance(c, dict)]
    taken = {c["id"] for c in given if isinstance(c.get("id"), str)}
    out, used = [], set()
    for i, c in enumerate(given):
        cid = c.get("id")
        if not isinstance(cid, str) or not cid or cid in used:
            cid = sections.worked_out("c", taken | used, rid, i, c.get("entity"))
        used.add(cid)
        new = {**c, "id": cid}
        if entity_ok(c.get("entity")):
            name = " ".join(c["name"].split())[:blocks.MAX_NAME] if isinstance(c.get("name"), str) else ""
            new.pop("name", None)
            if name:
                new["name"] = name
            if "glyph" in new and not (isinstance(new["glyph"], str) and blocks.GLYPH.match(new["glyph"])):
                del new["glyph"]
        out.append(new)
    return out


def chip_at(room, cid):
    for i, c in enumerate(room.get("chips", [])):
        if c["id"] == cid:
            return i
    raise Refused(f"no chip {cid}: it may have been removed on another machine")


def on_page(rid, change):
    """change(room) under the settings' lock; the rooms as saved after it"""
    def apply(rooms):
        change(rooms[layout.room_index(rooms, rid)])
        return rooms
    return layout.edit(apply)


def add_chip(rid, eid):
    """A new chip at the row's end; its id"""
    why = problem({"entity": eid})
    if why:
        raise Refused(why)
    added = {}

    def change(room):
        chips = room.setdefault("chips", [])
        if len(chips) >= MAX_CHIPS:
            raise Refused(f"a page has at most {MAX_CHIPS} chips")
        added["id"] = sections.fresh("c", {c["id"] for c in chips})
        chips.append({"id": added["id"], "entity": eid})
    return on_page(rid, change), added["id"]


def set_field(rid, cid, key, value):
    """A chip's name or icon; an empty one takes it away"""
    value = sections.title_of(value) if key == "name" else value

    def change(room):
        i = chip_at(room, cid)
        c = {k: v for k, v in room["chips"][i].items() if k != key}
        if value:
            c[key] = value
        why = problem(c)
        if why:
            raise Refused(why)
        room["chips"][i] = c
    return on_page(rid, change)


def move_chip(rid, cid, to):
    def change(room):
        at = chip_at(room, cid)         # first: a page without any has no list to take it from
        c = room["chips"].pop(at)
        room["chips"].insert(max(0, min(len(room["chips"]), to)), c)
    return on_page(rid, change)


def remove_chip(rid, cid):
    def change(room):
        at = chip_at(room, cid)
        del room["chips"][at]           # layout.clean drops an empty list
    return on_page(rid, change)
