"""The rooms Home shows and the lights in each, as the user chose them (#5064).

Kept in the shared settings (config/hypr/scripts/ndsettings.py) as home.json's `rooms`, so every machine the user syncs
shows the same rooms. home.json also holds the Home Assistant plugin's pinned devices (`favorites`): each key is
written alone, so neither steps on the other.

    rooms: [{id, name, glyph, colour?, lights: [{id, name?}], group?, area?, chips?, sections?}]

Each is a page in the sidebar. `colour` is its icon's, a name of the palette (colours.py). `group` is the heading it stands under there (neighbours with the same one share it),
`area` Home Assistant's area when it goes by another name, `sections` what the page shows when that is more than its
lights as rows (sections.py, blocks.py), `chips` the row of readings under its title (chips.py). A light's `name` is the user's own; without one the window shows Home
Assistant's, the room's name taken off its start.
Until `rooms` is set the window offers suggest()'s: Home Assistant's areas with their lights. Once set, it is the user's
alone: a light added in Home Assistant later doesn't appear by itself, and an empty list stays empty.

The edits take the list as it is under ndsettings' lock and give back the new one, so two windows (or a sync) between a
read and a write don't lose each other's change; each is kept, to be taken back (history.py). cli.py does the reading and
the printing.
"""
import copy
import hashlib
import os
import re
import secrets
import sys

sys.path.insert(1, os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../config/hypr/scripts"))
import blocks  # noqa: E402
import colours  # noqa: E402
import ndsettings  # noqa: E402

AREA = "home"
KEY = "rooms"
GLYPH = "house"           # a room's glyph until it is given another (an Icons name)
LIGHT = re.compile(r"^light\.[a-z0-9_]+$")
MAX_NAME = 80
MAX_ROOMS = 60            # what an edit may add up to, never a cut of what is there


class Refused(Exception):
    """An edit that can't be made (no such room, a bad id): its words go to the user"""


def stored():
    """The rooms as saved, or None while there are none yet (the window then offers a suggestion)"""
    rooms = ndsettings.get(AREA, KEY)
    return clean(rooms) if isinstance(rooms, list) else None


def save(rooms):
    ndsettings.update(AREA, {KEY: clean(rooms)})
    return stored()


def keep(rooms):
    """The suggestion saved, unless rooms came meanwhile (a sync, another window, during the seconds Home Assistant
    took): checked under the lock, so those are never written over. (rooms as saved, whether these were kept)"""
    kept = {}

    def change(values):
        kept["yes"] = not isinstance(values.get(KEY), list)
        return {KEY: clean(rooms)} if kept["yes"] else {}
    ndsettings.update(AREA, change)
    return stored(), kept["yes"]


def put(change, base=()):
    """change(rooms) → rooms, applied under the settings' lock; the rooms as saved after it. Only through edit() or
    history.py, which keep what it changed. base: the rooms to start from while none are saved"""
    def apply(values):
        return {KEY: clean(change(clean(values[KEY] if isinstance(values.get(KEY), list) else list(base))))}
    return ndsettings.update(AREA, apply)[KEY]


def edit(change, base=()):
    """put(), kept for ⌘Z (history.py): how every change of the rooms is made, by hand or Claude's"""
    import history      # it takes this file's names, so not at the top
    found = []

    def noted(rooms):
        found[:] = copy.deepcopy(rooms)
        return change(rooms)
    with history.locked():
        rooms = put(noted, base)
        history.record(found, rooms)
    return rooms


def clean(rooms):
    """Only what the window can show: a room with an id and a name, each light a light's id once in it. A hand-edited or
    newer file's other keys on a room stay, so an older Home doesn't drop what a newer one keeps there."""
    import chips        # these take this file's names, so not at the top
    import sections
    out, seen = [], set()
    for r in rooms if isinstance(rooms, list) else []:
        if not isinstance(r, dict) or not isinstance(r.get("id"), str) or r["id"] in seen:
            continue
        name = r.get("name") if isinstance(r.get("name"), str) and r.get("name").strip() else "Group"
        lights, ids = [], set()
        for li in r.get("lights") if isinstance(r.get("lights"), list) else []:
            lid = li.get("id") if isinstance(li, dict) else None
            if isinstance(lid, str) and LIGHT.match(lid) and lid not in ids:
                ids.add(lid)
                lights.append({"id": lid, **({"name": li["name"]} if isinstance(li.get("name"), str) and li["name"].strip() else {})})
        seen.add(r["id"])
        room = {**r, "name": name.strip()[:MAX_NAME], "glyph": r.get("glyph") if isinstance(r.get("glyph"), str) else GLYPH,
                "lights": lights}
        if room.get("colour") in ("", None):
            room.pop("colour", None)
        for key in ("group", "area"):
            text = " ".join(r[key].split())[:MAX_NAME] if isinstance(r.get(key), str) else ""
            room.pop(key, None)
            if text:
                room[key] = text
        if isinstance(r.get("sections"), list):
            room["sections"] = sections.clean(r["sections"], r["id"])
        else:
            room.pop("sections", None)
        row = chips.clean(r["chips"], r["id"]) if isinstance(r.get("chips"), list) else []
        room.pop("chips", None)
        if row:
            room["chips"] = row
        out.append(room)
    return out


def new_id(rooms, name=""):
    """A room's id: from its name for a suggested one, so the same areas give the same ids each time; else random"""
    taken = {r["id"] for r in rooms}
    if name:
        rid = "a" + hashlib.sha1(name.encode()).hexdigest()[:6]
        if rid not in taken:
            return rid
    while True:
        rid = "r" + secrets.token_hex(3)
        if rid not in taken:
            return rid


def suggest(lights):
    """Rooms from Home Assistant's areas: each area that has lights, its lights in it, and a light with no area whose
    name begins with an area's name ("Keittiö Ikkuna", or a Hue room's own light "Keittiö") put in that area. The rest
    stay out, to be added by hand: a home has lights nobody switches from a desk (a router's LED), and one Home
    Assistant can't reach now is mostly a light long gone."""
    lights = [li for li in lights if li.get("state") != "unavailable"]
    areas = sorted({li["area"] for li in lights if li.get("area")}, key=str.casefold)
    by_area = {a: [] for a in areas}
    for li in lights:
        area = li.get("area") or longest_prefix(li.get("name", ""), areas)
        if area:
            by_area[area].append(li)
    rooms = []
    for a in areas:
        if not by_area[a]:
            continue
        # A light named as the whole room (a Hue room, a light group) first: it switches the others
        members = sorted(by_area[a], key=lambda li: (li.get("name", "").casefold() != a.casefold(), li.get("name", "").casefold()))
        rooms.append({"id": new_id(rooms, a), "name": a, "glyph": GLYPH, "lights": [{"id": li["id"]} for li in members]})
    return clean(rooms)


def longest_prefix(name, areas):
    """The area a name begins with, as a whole word ("Keittiö", "Keittiö Ikkuna"; not "Keittiöt"), longest first"""
    n = name.casefold()
    hits = [a for a in areas if n == a.casefold() or n.startswith(a.casefold() + " ")]
    return max(hits, key=len) if hits else ""


def room_index(rooms, rid):
    for i, r in enumerate(rooms):
        if r["id"] == rid:
            return i
    raise Refused(f"no group {rid}: it may have been removed on another machine")


def name_of(text):
    text = " ".join(str(text).split())
    if not text:
        raise Refused("a name can't be empty")
    return text[:MAX_NAME]


def add_room(name, glyph=GLYPH):
    added = {}

    def change(rooms):
        if len(rooms) >= MAX_ROOMS:
            raise Refused(f"Home has at most {MAX_ROOMS} groups")
        added["id"] = new_id(rooms)
        return rooms + [{"id": added["id"], "name": name_of(name), "glyph": glyph or GLYPH, "lights": []}]
    rooms = edit(change)
    return rooms, added["id"]


def rename_room(rid, name):
    name = name_of(name)

    def change(rooms):
        rooms[room_index(rooms, rid)]["name"] = name
        return rooms
    return edit(change)


def set_glyph(rid, glyph, colour=None):
    """An Icons name; an empty one is the house again. colour: its colour in the same change, so one ⌘Z takes both back;
    None leaves it"""
    if glyph and not blocks.GLYPH.match(glyph):
        raise Refused(f"not an icon's name: {glyph}")
    known_colour(colour)

    def change(rooms):
        room = rooms[room_index(rooms, rid)]
        room["glyph"] = glyph or GLYPH
        if colour is not None:
            room["colour"] = colour             # clean() drops an empty one
        return rooms
    return edit(change)


def set_colour(rid, colour):
    """The icon's colour, a name of the palette; an empty one is none"""
    known_colour(colour)

    def change(rooms):
        rooms[room_index(rooms, rid)]["colour"] = colour
        return rooms
    return edit(change)


def known_colour(colour):
    if colour and colour not in colours.NAMES:
        raise Refused(f"no colour {colour}: one of {', '.join(colours.NAMES)}")


def set_group(rid, group):
    """The heading the room stands under in the sidebar; an empty one takes it out from under any"""
    def change(rooms):
        rooms[room_index(rooms, rid)]["group"] = str(group)      # clean() trims it, and drops an empty one
        return rooms
    return edit(change)


def remove_room(rid):
    def change(rooms):
        del rooms[room_index(rooms, rid)]
        return rooms
    return edit(change)


def move_room(rid, to, group=None):
    """rid to the index `to` among the others, and under the heading `group` ("" for none) in the same change, so one ⌘Z
    takes both back; None leaves its heading"""
    def change(rooms):
        r = rooms.pop(room_index(rooms, rid))
        if group is not None:
            r["group"] = str(group)
        rooms.insert(max(0, min(len(rooms), to)), r)
        return rooms
    return edit(change)


def add_light(rid, lid, at=None):
    """lid into the room, at the end or at `at`; already there, it stays"""
    if not LIGHT.match(lid):
        raise Refused(f"not a light: {lid}")

    import sections

    def change(rooms):
        room = rooms[room_index(rooms, rid)]
        lights = room["lights"]
        if all(li["id"] != lid for li in lights):
            lights.insert(len(lights) if at is None else max(0, min(len(lights), at)), {"id": lid})
        sections.light_added(room, lid)
        return rooms
    return edit(change)


def remove_light(rid, lid):
    import sections

    def change(rooms):
        r = rooms[room_index(rooms, rid)]
        r["lights"] = [li for li in r["lights"] if li["id"] != lid]
        sections.light_removed(r, lid)
        return rooms
    return edit(change)


def rename_light(rid, lid, name):
    """The user's own name for a light in this room; an empty one goes back to Home Assistant's"""
    name = " ".join(str(name).split())[:MAX_NAME]

    import sections

    def change(rooms):
        room = rooms[room_index(rooms, rid)]
        for li in room["lights"]:
            if li["id"] == lid:
                sections.light_renamed(room, lid, name)
                if name:
                    li["name"] = name
                else:
                    li.pop("name", None)
                return rooms
        raise Refused(f"{lid} isn't in that group")
    return edit(change)


def move_light(rid, lid, to):
    def change(rooms):
        lights = rooms[room_index(rooms, rid)]["lights"]
        i = next((i for i, li in enumerate(lights) if li["id"] == lid), None)
        if i is None:
            raise Refused(f"{lid} isn't in that group")
        lights.insert(max(0, min(len(lights) - 1, to)), lights.pop(i))
        return rooms
    return edit(change)
