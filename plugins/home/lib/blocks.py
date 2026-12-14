"""The blocks a page of Home is put together from (#5068): one list of their types, which Home Assistant entities each
takes and what else it may say. The check of a layout reads it, the window gets it with the rooms (cli.py's show), and
so will Claude's tool (#5069), so none of them can know a type the others don't.

A block is {id, type, entity | entities, name?, glyph?, width?, …}. `name` and `glyph` are the user's own; without them
the window shows Home Assistant's name and the type's glyph. `width` is how many cards wide it is in a section shown as
cards (#5088), whose columns fill the page's width (#5098). `look` is how it is drawn, whatever its section's view (#5099): one of its type's `looks`; none: as
the section shows them, rows or cards. What a block says never decides whether opening something asks: that is read from the entity each time
(guard.py).
"""
import re

ENTITY = re.compile(r"[a-z_]+\.[a-z0-9_]+\Z")
GLYPH = re.compile(r"[a-z0-9-]{1,60}\Z")       # an Icons name; one it doesn't have shows the type's own
MAX_NAME = 80
MAX_ENTITIES = 60         # in one group of lights
WIDTHS = (2, 3, 4, 5, "full")     # a card's, in cards; none: one. "full": the page's, however many cards that is
# How a block may look (#5099), and what the window's menu calls each: a card ("tile"), a row, or a row whose slider
# runs across the page ("slider", what has one)
LOOKS = {"tile": "Tile", "row": "Row", "slider": "Long slider"}
PLAIN = ["tile", "row"]
SLID = ["tile", "row", "slider"]

# type → domains: the entities it takes; many: `entities`, a list, which may be left out (then the page's own lights);
# flags: what else it may say, on or off; looks: how it may be drawn (LOOKS); label and glyph: what the window's menus call it
TYPES = {
    "light": {"domains": ["light"], "looks": SLID, "label": "Light", "glyph": "lightbulb"},
    "lights": {"domains": ["light"], "many": True, "looks": SLID, "label": "Lights as one", "glyph": "lamp-ceiling"},
    "switch": {"domains": ["switch", "input_boolean", "fan"], "looks": PLAIN, "label": "Switch", "glyph": "toggle-left"},
    "button": {"domains": ["scene", "script", "button", "input_button"], "looks": PLAIN, "label": "Button", "glyph": "circle-play"},
    "slider": {"domains": ["number", "input_number"], "looks": SLID, "label": "Slider", "glyph": "sliders-horizontal"},
    "climate": {"domains": ["climate"], "looks": PLAIN, "label": "Heating", "glyph": "thermometer"},
    "sensor": {"domains": ["sensor", "binary_sensor"], "flags": ["graph", "days"], "looks": PLAIN, "label": "Sensor", "glyph": "activity"},
    "cover": {"domains": ["cover"], "looks": PLAIN, "label": "Cover", "glyph": "blinds"},
    "lock": {"domains": ["lock"], "looks": PLAIN, "label": "Lock", "glyph": "lock"},
}
# domain → the type that shows one of it
TYPE_OF = {d: t for t, spec in TYPES.items() for d in spec["domains"] if not spec.get("many")}


def entity_ok(eid, kind):
    return isinstance(eid, str) and bool(ENTITY.match(eid)) and eid.split(".", 1)[0] in TYPES[kind]["domains"]


def width_ok(w):
    return type(w) in (int, str) and w in WIDTHS        # not True or 2.0, which are equal to numbers


def problem(b):
    """Why b isn't a block this Home can show, in words for whoever wrote it; None when it is one"""
    if not isinstance(b, dict):
        return "a block is an object"
    kind = b.get("type")
    if not isinstance(kind, str) or kind not in TYPES:
        return f"no block type {kind!r}: they are {', '.join(TYPES)}"
    spec = TYPES[kind]
    takes = ", ".join(spec["domains"])
    if spec.get("many"):
        if "entity" in b:
            return f"a {kind} block takes entities, a list (or none: the page's own lights), not entity"
        ids = b.get("entities")
        if ids is not None:
            if not isinstance(ids, list) or not ids or len(ids) > MAX_ENTITIES:
                return f"entities is a list of 1–{MAX_ENTITIES} ids"
            bad = [i for i in ids if not entity_ok(i, kind)]
            if bad:
                return f"a {kind} block takes {takes}, not {', '.join(map(str, bad))}"
    elif not entity_ok(b.get("entity"), kind):
        return f"a {kind} block takes one entity ({takes}), not {b.get('entity')!r}"
    if "name" in b and (not isinstance(b["name"], str) or not b["name"].strip() or len(b["name"]) > MAX_NAME):
        return f"name is a text of 1–{MAX_NAME} characters"
    if "glyph" in b and (not isinstance(b["glyph"], str) or not GLYPH.match(b["glyph"])):
        return "glyph is an icon's name (a Lucide one: sofa)"
    if "width" in b and b["width"] != 1 and not width_ok(b["width"]):
        return "width is 1–5 (cards wide) or full"
    if "look" in b and b["look"] not in spec["looks"]:
        return f"look is {' or '.join(spec['looks'])} for a {kind} block (or left out: as its section shows them)"
    for flag in spec.get("flags", []):
        if flag in b and not isinstance(b[flag], bool):
            return f"{flag} is true or false"
    if kind == "sensor" and b.get("days") and b.get("graph"):
        return "a sensor shows its last day (graph) or its days (days), not both"
    if kind == "sensor" and b.get("days") and not b["entity"].startswith("sensor."):
        return "days is for a sensor that counts up (kWh, m³, litres)"
    return None


def clean(b):
    """A block as it is kept: its name, glyph, width and look dropped when they make no sense, everything else as it came. One
    whose type or entity this Home doesn't know stays whole, so a newer Home's block isn't lost here: the window shows
    "Needs a newer Home" in its place. None for what can't be a block at all."""
    if not isinstance(b, dict) or not isinstance(b.get("type"), str):
        return None
    out = dict(b)
    if b["type"] not in TYPES:
        return out
    if "name" in out:
        name = " ".join(out["name"].split())[:MAX_NAME] if isinstance(out["name"], str) else ""
        if name:
            out["name"] = name
        else:
            del out["name"]
    if "glyph" in out and not (isinstance(out["glyph"], str) and GLYPH.match(out["glyph"])):
        del out["glyph"]
    if "width" in out and not width_ok(out["width"]):      # 1 too: that is what a card without one is
        del out["width"]
    if "look" in out and out["look"] not in TYPES[b["type"]]["looks"]:
        del out["look"]
    # An older Home, which doesn't know days, may have turned the curve on beside it
    if b["type"] == "sensor" and out.get("days"):
        out.pop("graph" if str(out.get("entity")).startswith("sensor.") else "days", None)
    return out


def entities(b, lights=()):
    """The entities a block shows; `lights`: the page's own, which a group without a list of its own stands for"""
    if problem(b):
        return []
    if TYPES[b["type"]].get("many"):
        return list(b.get("entities") or lights)
    return [b["entity"]]
