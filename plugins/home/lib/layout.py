"""The rooms Home shows and the lights in each, as the user chose them (#5064).

Kept in the shared settings (config/hypr/scripts/ndsettings.py) as home.json's `rooms`, so every machine the user syncs
shows the same rooms. home.json also holds the Home Assistant plugin's pinned devices (`favorites`): each key is
written alone, so neither steps on the other.

    rooms: [{id, name, glyph, lights: [{id, name?}]}]

A light's `name` is the user's own; without one the window shows Home Assistant's, the room's name taken off its start.
Until `rooms` is set the window offers suggest()'s: Home Assistant's areas with their lights. Once set, it is the user's
alone: a light added in Home Assistant later doesn't appear by itself, and an empty list stays empty.

The edits take the list as it is under ndsettings' lock and give back the new one, so two windows (or a sync) between a
read and a write don't lose each other's change. Pure functions here; cli.py does the reading and the printing.
"""
import hashlib
import os
import re
import secrets
import sys

sys.path.insert(1, os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../config/hypr/scripts"))
import ndsettings  # noqa: E402

AREA = "home"
KEY = "rooms"
GLYPH = "house"           # a room's glyph until it is given another (an Icons name)
LIGHT = re.compile(r"^light\.[a-z0-9_]+$")
MAX_NAME = 80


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


def edit(change):
    """change(rooms) → rooms, applied under the settings' lock; the rooms as saved after it"""
    def apply(values):
        rooms = values.get(KEY)
        return {KEY: clean(change(clean(rooms) if isinstance(rooms, list) else []))}
    return ndsettings.update(AREA, apply)[KEY]


def clean(rooms):
    """Only what the window can show: a room with an id and a name, each light a light's id once in it. A hand-edited or
    newer file's other keys on a room stay, so an older Home doesn't drop what a newer one keeps there."""
    out, seen = [], set()
    for r in rooms if isinstance(rooms, list) else []:
        if not isinstance(r, dict) or not isinstance(r.get("id"), str) or r["id"] in seen:
            continue
        name = r.get("name") if isinstance(r.get("name"), str) and r.get("name").strip() else "Room"
        lights, ids = [], set()
        for li in r.get("lights") if isinstance(r.get("lights"), list) else []:
            lid = li.get("id") if isinstance(li, dict) else None
            if isinstance(lid, str) and LIGHT.match(lid) and lid not in ids:
                ids.add(lid)
                lights.append({"id": lid, **({"name": li["name"]} if isinstance(li.get("name"), str) and li["name"].strip() else {})})
        seen.add(r["id"])
        out.append({**r, "name": name.strip()[:MAX_NAME], "glyph": r.get("glyph") if isinstance(r.get("glyph"), str) else GLYPH,
                    "lights": lights})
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
    raise Refused(f"no room {rid}: it may have been removed on another machine")


def name_of(text):
    text = " ".join(str(text).split())
    if not text:
        raise Refused("a name can't be empty")
    return text[:MAX_NAME]


def add_room(name, glyph=GLYPH):
    added = {}

    def change(rooms):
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


def remove_room(rid):
    def change(rooms):
        del rooms[room_index(rooms, rid)]
        return rooms
    return edit(change)


def move_room(rid, to):
    def change(rooms):
        r = rooms.pop(room_index(rooms, rid))
        rooms.insert(max(0, min(len(rooms), to)), r)
        return rooms
    return edit(change)


def add_light(rid, lid, at=None):
    """lid into the room, at the end or at `at` (an undo puts a removed one back in its place); already there, it stays"""
    if not LIGHT.match(lid):
        raise Refused(f"not a light: {lid}")

    def change(rooms):
        lights = rooms[room_index(rooms, rid)]["lights"]
        if all(li["id"] != lid for li in lights):
            lights.insert(len(lights) if at is None else max(0, min(len(lights), at)), {"id": lid})
        return rooms
    return edit(change)


def remove_light(rid, lid):
    def change(rooms):
        r = rooms[room_index(rooms, rid)]
        r["lights"] = [li for li in r["lights"] if li["id"] != lid]
        return rooms
    return edit(change)


def rename_light(rid, lid, name):
    """The user's own name for a light in this room; an empty one goes back to Home Assistant's"""
    name = " ".join(str(name).split())[:MAX_NAME]

    def change(rooms):
        for li in rooms[room_index(rooms, rid)]["lights"]:
            if li["id"] == lid:
                if name:
                    li["name"] = name
                else:
                    li.pop("name", None)
                return rooms
        raise Refused(f"{lid} isn't in that room")
    return edit(change)


def move_light(rid, lid, to):
    def change(rooms):
        lights = rooms[room_index(rooms, rid)]["lights"]
        i = next((i for i, li in enumerate(lights) if li["id"] == lid), None)
        if i is None:
            raise Refused(f"{lid} isn't in that room")
        lights.insert(max(0, min(len(lights) - 1, to)), lights.pop(i))
        return rooms
    return edit(change)
