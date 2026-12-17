"""A page's sections and the blocks in them, and their edits by hand (#5068): `nighthome section …`, `block …`.

    sections: [{id, title?, view?: "rows"|"cards", closed?, row?, column?, share?, blocks: [a block (blocks.py), …]}]

row, column and share are its place on the page (rows.py); the list is kept in their order.

A page (layout.py's room) without `sections` shows its lights as rows. The first edit that needs sections writes those
same rows out as one section (written_out), and the page is put together from its blocks from then on.

The page's `lights` stay what its count, "3 of 9 on" and `a` mean, whatever the blocks show. By hand the two go
together: a light put on the page joins its lights, unless it is another page's already (that one is only shown here),
and one taken off leaves them, unless another block still shows it.

The ids of sections and blocks are given here. One without an id (written by hand) gets one worked out from its place,
so it is the same at each read until an edit saves it.
"""
import hashlib
import secrets

import blocks
import layout
import rows
from layout import Refused

VIEWS = ("rows", "cards")
SHOWS = ("graph", "days")
MAX_SECTIONS, MAX_BLOCKS = 24, 40       # on a page, in a section: what an edit may add up to, never a cut of what is there


def worked_out(letter, taken, *place):
    n = 0
    while True:
        sid = letter + hashlib.sha1("/".join([*map(str, place), str(n)]).encode()).hexdigest()[:6]
        if sid not in taken:
            return sid
        n += 1


def fresh(letter, taken):
    while True:
        sid = letter + secrets.token_hex(3)
        if sid not in taken:
            return sid


def ids_of(sections):
    return {x["id"] for s in sections for x in [s, *s["blocks"]]}


def clean(sections, rid):
    """Only what the window can show, each section and block with an id of its own; unknown keys and blocks stay
    (blocks.clean), as a room's do"""
    out, seen = [], set()
    given = [s for s in sections if isinstance(s, dict)]
    # Ids already given go first, so one worked out never takes a later section's or block's
    for s in given:
        for x in [s, *(s["blocks"] if isinstance(s.get("blocks"), list) else [])]:
            if isinstance(x, dict) and isinstance(x.get("id"), str):
                seen.add(x["id"])
    used = set()

    def own_id(x, letter, *place):
        sid = x.get("id")
        if not isinstance(sid, str) or not sid or sid in used:
            sid = worked_out(letter, seen | used, rid, *place)
        used.add(sid)
        return sid
    for i, s in enumerate(given):
        sec = {**s, "id": own_id(s, "s", i)}
        title = " ".join(s["title"].split())[:layout.MAX_NAME] if isinstance(s.get("title"), str) else ""
        sec.pop("title", None)
        if title:
            sec["title"] = title
        if not isinstance(sec.get("view"), str):       # a newer Home's stays, and shows as rows here
            sec.pop("view", None)
        if sec.get("closed") is not True:
            sec.pop("closed", None)
        sec["blocks"] = []
        for j, b in enumerate(s["blocks"] if isinstance(s.get("blocks"), list) else []):
            b = blocks.clean(b)
            if b:
                sec["blocks"].append({**b, "id": own_id(b, "b", i, j, b["type"], b.get("entity"))})
        out.append(sec)
    return rows.flat(rows.shape(out))


def written_out(room):
    """The page's sections, its rows of lights made into one when it has none yet (none at all without lights)"""
    if not isinstance(room.get("sections"), list):
        rows = [{"type": "light", "entity": li["id"], **({"name": li["name"]} if li.get("name") else {})} for li in room["lights"]]
        room["sections"] = clean([{"blocks": rows}] if rows else [], room["id"])
    return room["sections"]


def section_at(room, sid):
    """sid's place among the page's sections; "" is the last one (a page's only, before it had any)"""
    secs = written_out(room)
    if not sid:
        if not secs:
            secs.append({"id": fresh("s", set()), "blocks": []})
        return len(secs) - 1
    for i, s in enumerate(secs):
        if s["id"] == sid:
            return i
    raise Refused(f"no section {sid}: it may have been removed on another machine")


def block_at(room, bid):
    """(section, place) of a block: by its id, or, on a page that had no sections, by its light's"""
    secs = written_out(room)
    for match in (lambda b: b["id"] == bid, lambda b: b.get("type") == "light" and b.get("entity") == bid):
        for s in secs:
            for i, b in enumerate(s["blocks"]):
                if match(b):
                    return s, i
    raise Refused(f"no block {bid}: it may have been removed on another machine")


def on_page(rid, change):
    """change(room, rooms) under the settings' lock; the rooms as saved after it"""
    def apply(rooms):
        change(rooms[layout.room_index(rooms, rid)], rooms)
        return rooms
    return layout.edit(apply)


def join_lights(room, rooms, block):
    """A light's block put on the page by hand: the light is the page's own too, unless another page has it"""
    if block.get("type") != "light" or blocks.problem(block):
        return
    eid = block["entity"]
    if any(li["id"] == eid for r in rooms for li in r["lights"]):
        return
    room["lights"].append({"id": eid, **({"name": block["name"]} if block.get("name") else {})})


def leave_lights(room, block):
    """The lights of a block taken off the page leave it, but for those another block still shows. A group that stands
    for the page's lights isn't such a one for a single light: taken off, the light leaves the group with it"""
    own = [li["id"] for li in room["lights"]]
    alone = block.get("type") == "light"
    left = {e for s in room.get("sections", []) for b in s["blocks"] for e in blocks.entities(b, [] if alone else own)}
    out = set(blocks.entities(block, own)) - left if block.get("type") in ("light", "lights") else set()
    room["lights"] = [li for li in room["lights"] if li["id"] not in out]


# Sections

def title_of(text):
    return " ".join(str(text).split())[:layout.MAX_NAME]


def add_section(rid, title, side=None, target=None):
    """A new section at the page's end, or beside the section target (rows.put), where it needs no name; its id"""
    added = {}

    def change(room, rooms):
        secs = written_out(room)
        if len(secs) >= MAX_SECTIONS:
            raise Refused(f"a page has at most {MAX_SECTIONS} sections")
        beside = secs[section_at(room, target)]["id"] if side else None      # before the new one is the last, which "" means
        added["id"] = fresh("s", ids_of(secs))
        name = title_of(title) if side else layout.name_of(title)
        secs.append({"id": added["id"], **({"title": name} if name else {}), "blocks": []})
        if side:
            placed(room, added["id"], side, beside)
    return on_page(rid, change), added["id"]


def placed(room, sid, side, target):
    """The section sid put beside another (rows.put), in a room an edit has at hand"""
    if side not in rows.SIDES:
        raise Refused("a section goes " + ", ".join(rows.SIDES) + " another")
    secs = written_out(room)
    secs = rows.put(secs, secs[section_at(room, sid)]["id"], side, secs[section_at(room, target)]["id"])
    if secs is None:
        raise Refused(f"a row has at most {rows.MAX_COLUMNS} columns")
    room["sections"] = secs


def put_section(rid, sid, side, target):
    return on_page(rid, lambda room, rooms: placed(room, sid, side, target))


def set_share(rid, sid, share):
    """How wide the section's column is beside the others of its row"""
    if not 1 <= share <= rows.MAX_SHARE:
        raise Refused(f"a column is 1–{rows.MAX_SHARE} shares wide")

    def change(room, rooms):
        secs = written_out(room)
        s = secs[section_at(room, sid)]
        if not any(len(row) > 1 and any(s in c for c in row) for row in rows.shape(secs)):
            raise Refused("it has its row to itself: a column's width is beside others")
        rows.widen(secs, s["id"], share)
    return on_page(rid, change)


def rename_section(rid, sid, title):
    """An empty title leaves the section without a heading"""
    def change(room, rooms):
        s = written_out(room)[section_at(room, sid)]
        s.pop("title", None)
        if title_of(title):
            s["title"] = title_of(title)
    return on_page(rid, change)


def set_view(rid, sid, view):
    if view not in VIEWS:
        raise Refused("a section shows as " + " or ".join(VIEWS))

    def change(room, rooms):
        written_out(room)[section_at(room, sid)]["view"] = view
    return on_page(rid, change)


def set_closed(rid, sid, closed):
    def change(room, rooms):
        s = written_out(room)[section_at(room, sid)]
        s.pop("closed", None)
        if closed:
            s["closed"] = True
    return on_page(rid, change)


def move_section(rid, sid, to):
    """To a row of its own, the one at `to` among the page's"""
    def change(room, rooms):
        secs = written_out(room)
        s = secs[section_at(room, sid)]
        others = [row for row in rows.shape(secs) if row != [[s]]]
        if not others:
            return
        at = max(0, min(len(others), to))
        target = others[at][0][0] if at < len(others) else others[-1][0][0]
        placed(room, s["id"], "above" if at < len(others) else "below", target["id"])
    return on_page(rid, change)


def drop(room, s):
    """A section out of the page, its column and row with it when it was all they had"""
    room["sections"] = rows.without(room["sections"], s)


def remove_section(rid, sid):
    def change(room, rooms):
        secs = written_out(room)
        gone = secs[section_at(room, sid)]
        drop(room, gone)
        for b in gone["blocks"]:
            leave_lights(room, b)
        if not room["sections"]:         # the last one: a page of its lights again, if it has any left
            del room["sections"]
    return on_page(rid, change)


def left(room, s):
    """After a block went out of s: one with no name and nothing more in it goes too, and an emptied column or row with it"""
    if not s["blocks"] and not s.get("title") and len(room["sections"]) > 1:
        drop(room, s)


# Blocks

def add_block(rid, sid, kind, ids):
    """A new block at a section's end; its id"""
    many = blocks.TYPES.get(kind, {}).get("many")
    if kind in blocks.TYPES and not many and len(ids) != 1:
        raise Refused(f"a {kind} block takes one entity")
    new = {"type": kind, **(({"entities": ids} if ids else {}) if many else {"entity": ids[0] if ids else None})}
    why = blocks.problem(new)
    if why:
        raise Refused(why)
    added = {}

    def change(room, rooms):
        s = written_out(room)[section_at(room, sid)]
        if len(s["blocks"]) >= MAX_BLOCKS:
            raise Refused(f"a section holds at most {MAX_BLOCKS}: make a new one")
        added["id"] = fresh("b", ids_of(room["sections"]))
        s["blocks"].append({"id": added["id"], **new})
        join_lights(room, rooms, new)
    return on_page(rid, change), added["id"]


def set_field(rid, bid, key, value):
    """A block's name, glyph, width, look or flag; an empty one takes it away (Home Assistant's name, the type's glyph, one
    card, as its section shows them, off)"""
    if key == "name":
        value = title_of(value)

    def change(room, rooms):
        s, i = block_at(room, bid)
        b = dict(s["blocks"][i])
        b.pop(key, None)
        if value is not None and value is not False and value != "":     # 0 is a width to refuse, not none
            b[key] = value
            if key in SHOWS:                 # a sensor shows one of them: its last day or its days
                b.pop(SHOWS[1 - SHOWS.index(key)], None)
        why = blocks.problem(b) if key in b else None
        if why:
            raise Refused(why)
        s["blocks"][i] = b
        if key == "name" and b.get("type") == "light":       # the light's name on the page is one, wherever it shows
            for li in room["lights"]:
                if li["id"] == b.get("entity"):
                    li.pop("name", None)
                    if value:
                        li["name"] = value
    return on_page(rid, change)


def set_light(rid, bid, lid, on):
    """A light into a group (a `lights` block) or out of it. One that stood for the page's lights gets a list of its own
    from them first"""
    def change(room, rooms):
        s, i = block_at(room, bid)
        b = s["blocks"][i]
        if b.get("type") != "lights":
            raise Refused(f"{bid} isn't several lights as one")
        ids = [e for e in blocks.entities(b, [li["id"] for li in room["lights"]]) if e != lid]
        if on:
            ids.append(lid)
        new = {**b, "entities": ids}
        why = "lights as one need a light: take them all off the page instead" if not ids else blocks.problem(new)
        if why:
            raise Refused(why)
        s["blocks"][i] = new
        own = [li["id"] for li in room["lights"]]
        if not on and not any(lid in blocks.entities(b, own) for s in room["sections"] for b in s["blocks"]):
            room["lights"] = [li for li in room["lights"] if li["id"] != lid]
    return on_page(rid, change)


def move_block(rid, bid, sid, to):
    """A block to a place in a section of the page: its own, or another"""
    def change(room, rooms):
        s, i = block_at(room, bid)
        target = written_out(room)[section_at(room, sid)]
        if target is not s and len(target["blocks"]) >= MAX_BLOCKS:
            raise Refused(f"a section holds at most {MAX_BLOCKS}")
        b = s["blocks"].pop(i)
        target["blocks"].insert(max(0, min(len(target["blocks"]), to)), b)
        left(room, s)
    return on_page(rid, change)


def send_block(rid, bid, to):
    """A block to the end of another room's page (a drag onto it in the sidebar, #5095). A light goes with its name, from
    the one room's lights into the other's, so `a` and the counts follow it; a group that lists it here still shows it.
    One that has a block there already isn't shown twice. A page of just lights stays one, at both ends"""
    def change(room, rooms):
        target = rooms[layout.room_index(rooms, to)]
        if target is room:
            raise Refused("it is in that group already")
        own = next((li for li in room["lights"] if li["id"] == bid), None)
        if own and not isinstance(room.get("sections"), list):
            b = {"type": "light", "entity": bid, **({"name": own["name"]} if own.get("name") else {})}
        else:
            s, i = block_at(room, bid)
            if blocks.TYPES.get(s["blocks"][i].get("type"), {}).get("many"):
                raise Refused("several lights as one stay in their group: move the lights themselves")
            b = s["blocks"].pop(i)
            left(room, s)
        lid = b["entity"] if b.get("type") == "light" and not blocks.problem(b) else None
        # Only shown on this page, the light is another room's, and stays that one's
        has = lambda r: any(li["id"] == lid for li in r["lights"])  # noqa: E731
        joins = lid and (has(room) or not any(has(r) for r in rooms))
        # A plain list has just the room's own lights and their names: a block that says more (an icon, a width, a newer
        # Home's key) or is another's needs the page's sections
        more = set(b) - {"id", "type", "entity", "name"}
        if isinstance(target.get("sections"), list) or not (joins or lid and has(target)) or more:
            s = written_out(target)[section_at(target, "")]
            there = any(x.get("type") == "light" and x.get("entity") == lid for t in target["sections"] for x in t["blocks"])
            if not lid or not there:
                if len(s["blocks"]) >= MAX_BLOCKS:
                    raise Refused(f"a section holds at most {MAX_BLOCKS}: make a new one in {target['name']}")
                s["blocks"].append({**b, "id": fresh("b", ids_of(target["sections"]))})
        if joins:
            room["lights"] = [li for li in room["lights"] if li["id"] != lid]
            if not has(target):
                target["lights"].append({"id": lid, **({"name": b["name"]} if b.get("name") else {})})
    return on_page(rid, change)


def remove_block(rid, bid):
    def change(room, rooms):
        s, i = block_at(room, bid)
        leave_lights(room, s["blocks"].pop(i))
        left(room, s)
    return on_page(rid, change)


# layout's own light edits (a page's lights, `nighthome light …`), on a page that has sections: its blocks go along

def light_added(room, lid):
    if isinstance(room.get("sections"), list) and not shows(room, lid):
        s = room["sections"][section_at(room, "")]
        s["blocks"].append({"id": fresh("b", ids_of(room["sections"])), "type": "light", "entity": lid})


def light_removed(room, lid):
    for s in room.get("sections", []):
        s["blocks"] = [b for b in s["blocks"] if not (b.get("type") == "light" and b.get("entity") == lid)]


def light_renamed(room, lid, name):
    for s in room.get("sections", []):
        for b in s["blocks"]:
            if b.get("type") == "light" and b.get("entity") == lid:
                b.pop("name", None)
                if name:
                    b["name"] = name


def shows(room, lid):
    own = [li["id"] for li in room["lights"]]
    return any(lid in blocks.entities(b, own) for s in room["sections"] for b in s["blocks"])
