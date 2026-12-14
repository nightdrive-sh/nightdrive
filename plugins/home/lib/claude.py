"""What Claude sees of Home (#5069): the things a page can have, and the pages, without what Settings › Claude › Access ›
Home Assistant keeps from it.

Claude's calls come from Nightdrive's MCP server with NIGHTDRIVE_MCP=1 and the area's choices in NIGHTDRIVE_MCP_OPTIONS.
Without "Presence and location" it doesn't get what tells whether anyone is home (the plugin's lib/presence.py): not in
home_devices, not as something to add, and one the user has put on a page shows as {id, type, kept}, to be left or
moved. In a terminal, by hand, nothing is left out. States aren't in any of these: home_assistant_states has them.
"""
import json
import os

import blocks
import chips
import days
import ha
import layout
from things import counts
from presence import presence       # the Home Assistant plugin's lib, which ha has put in the path

SEARCHED = ("sensor", "binary_sensor")      # a home has hundreds: listed only by a search
MOST = 300                                  # devices in one answer
TOLD = ("sensor", "binary_sensor", "input_boolean")     # the domains presence.py judges
ARMED = "alarm_control_panel"               # armed away says it whatever its name, so it is hidden as they are
HIDDEN = "hidden from you by the user's Access (it may tell whether anyone is home)"
NEWER = "from a newer Home than this one"


def limited():
    """Whether presence is kept from this call; choices that can't be read allow nothing"""
    if os.environ.get("NIGHTDRIVE_MCP") != "1":
        return False
    try:
        options = json.loads(os.environ.get("NIGHTDRIVE_MCP_OPTIONS", ""))
    except ValueError:
        return True
    return not (isinstance(options, dict) and options.get("presence") is True)


class Things:
    """Home Assistant's things as this call may see them. Read once, when first asked for"""

    def __init__(self, connect=ha.connect):
        self.connect, self.limited, self.got = connect, limited(), None
        self.summed = False          # days.summed, once asked

    def read(self):
        if self.got is None:
            c = self.connect()
            self.got = {s["entity_id"]: s.get("attributes") or {} for s in ha.call(c, "GET", "/api/states") or []
                        if isinstance(s, dict) and blocks.ENTITY.match(s.get("entity_id", ""))}
            self.areas = ha.areas_of(c) or {}
        return self.got

    def hides(self, eid, name=""):
        """Whether the entity is kept from Claude. name: the user's own for it, which may tell what Home Assistant's
        doesn't. One Home Assistant no longer has is hidden too: what it was can't be told"""
        domain = eid.split(".", 1)[0] if isinstance(eid, str) else ""
        if not self.limited or domain not in (*TOLD, ARMED):
            return False
        if domain == ARMED:
            return True
        attrs = self.read().get(eid)
        if attrs is None:
            return True
        return presence(domain, eid, attrs) or presence(domain, eid, {"friendly_name": name})

    def has(self, eid):
        return eid in self.read() and not self.hides(eid)

    def counts(self, eid):
        """Whether it is a sensor that counts up, whose days can be shown as bars (days.py): one left out of Home
        Assistant's recorder has none. When that can't be asked, its state_class alone decides"""
        if not eid.startswith("sensor.") or not counts(self.read().get(eid) or {}):
            return False
        if self.summed is False:
            self.summed = days.summed(self.connect())
        return self.summed is None or eid in self.summed

    def suggestion(self):
        """The rooms the window would begin with, while none are saved"""
        return layout.suggest(ha.lights(self.connect(), need_areas=True))


def kept(b, things):
    """Why a block is shown only as {id, type, kept}, or None: one this Home can't read, or one Claude may not"""
    if blocks.problem(b):
        # What a newer Home's block holds can't be judged, so Claude gets none of it
        return NEWER
    return HIDDEN if "entity" in b and things.hides(b["entity"], b.get("name", "")) else None


ROOM = ("id", "name", "glyph", "colour", "group", "area", "lights")
SECTION = ("id", "title", "row", "column", "share", "view", "closed")
BLOCK = ("id", "type", "entity", "entities", "name", "glyph", "width", "look")


def block(b, things):
    why = kept(b, things)
    if why:
        return {"id": b["id"], "type": b["type"], "kept": why}
    return {k: b[k] for k in (*BLOCK, *blocks.TYPES[b["type"]].get("flags", [])) if k in b}


def chip_kept(c, things):
    """Why a chip is shown only as {id, kept}, or None: kept()'s, for the row under the title (chips.py)"""
    if chips.problem(c):
        return NEWER
    return HIDDEN if things.hides(c["entity"], c.get("name", "")) else None


def chip(c, things):
    why = chip_kept(c, things)
    return {"id": c["id"], "kept": why} if why else {k: c[k] for k in chips.KEYS if k in c}


def page(r, things):
    """A page without what this Home has no name for: an edit keeps those as they are (layout_change.py)"""
    out = {k: r[k] for k in ROOM if k in r}
    if "chips" in r:
        out["chips"] = [chip(c, things) for c in r["chips"]]
    if "sections" in r:
        out["sections"] = [{**{k: s[k] for k in SECTION if k in s}, "blocks": [block(b, things) for b in s["blocks"]]}
                           for s in r["sections"]]
    return out


def devices(things, search=""):
    """What a page can have, by area: {areas: [{area, devices: [{id, name, type, days?}]}], sensors: how many were left out, more:
    how many past MOST}"""
    find, rows, sensors = search.casefold().strip(), [], 0
    for eid, attrs in things.read().items():
        domain = eid.split(".", 1)[0]
        if domain not in blocks.TYPE_OF and domain not in chips.DOMAINS or things.hides(eid):
            continue
        name, area = attrs.get("friendly_name"), things.areas.get(eid, "")
        name = name if isinstance(name, str) and name else eid
        if find and not any(find in t.casefold() for t in (eid, name, area)):
            continue
        if not find and domain in SEARCHED:
            sensors += 1
            continue
        rows.append((area == "", area.casefold(), name.casefold(), area, {"id": eid, "name": name, "type": blocks.TYPE_OF.get(domain, "chip"),
                                                                            **({"days": True} if things.counts(eid) else {})}))
    rows.sort(key=lambda r: r[:3])
    out = {}
    for *_, area, d in rows[:MOST]:
        out.setdefault(area, []).append(d)
    return {"areas": [{"area": a, "devices": ds} for a, ds in out.items()],
            **({"sensors": f"{sensors} left out: give search to find one"} if sensors else {}),
            **({"more": len(rows) - MOST} if len(rows) > MOST else {})}
