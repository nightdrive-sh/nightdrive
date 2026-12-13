"""Home Assistant for Home (#5064), through the Home Assistant plugin's own connection: its config, token and the address
a request may go to (plugins/home-assistant/lib/client.py, network.py's rules), so Home asks for nothing of its own.

Lights only: what this file switches is a light's on, off and brightness, never a lock or a cover, so none of the
plugin's checks for those (opens.py) is needed here. A call that was sent and got no answer isn't sent again
(client.Client.send), as the plugin's own.
"""
import json
import os
import sys

HA_LIB = os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../home-assistant/lib")
sys.path.insert(1, HA_LIB)
import client  # noqa: E402

# Area names in one request (the REST API's states don't have them): the plugin's bin/home-assistant asks the same way
AREAS_TEMPLATE = ("{% set ns = namespace(o={}) %}{% for s in states %}{% set a = area_name(s.entity_id) %}"
                  "{% if a %}{% set ns.o = dict(ns.o, **{s.entity_id: a}) %}{% endif %}{% endfor %}{{ ns.o | tojson }}")


class Unreachable(Exception):
    """Home Assistant isn't set up, refused the token or doesn't answer: client.die's words"""


def _die(msg, code=1):
    raise Unreachable(msg)


# The plugin's die() prints and exits, which suits its one-shot command; Home's watch goes on after a failure and the
# window shows the words, so here they come as an exception (client.py looks die up in its module at each call)
client.die = _die


def connect():
    return client.Client()


def call(c, method, path, body=None):
    try:
        return c.call(method, path, body)
    except OSError as e:     # urllib's errors past the plugin's own handling (an HTTP 500, a refused retry)
        raise Unreachable(f"Home Assistant: {e}")


def dimmable(attrs):
    """As bin/home-assistant has it: a colour mode other than on/off, or (older integrations) a brightness"""
    modes = attrs.get("supported_color_modes")
    if modes:
        return any(m != "onoff" for m in modes)
    return attrs.get("brightness") is not None


def light(eid, state, attrs):
    """What the window shows of a light: {id, name, state, on, bright (0..1, 0 when off), dimmable, group,
    members}. group: a light that switches others (a light group's entity_id list, a Hue room or zone's group_entities
    or is_hue_group); members: their ids, as far as Home Assistant says them"""
    on = state == "on"
    b = attrs.get("brightness")
    lists = [attrs[k] for k in ("entity_id", "group_entities") if isinstance(attrs.get(k), list)]
    return {"id": eid, "name": attrs.get("friendly_name") or eid, "state": state, "on": on,
            "bright": round(b / 255, 3) if on and isinstance(b, (int, float)) else (1.0 if on else 0.0),
            "dimmable": dimmable(attrs),
            "group": bool(lists) or bool(attrs.get("is_hue_group")),
            "members": [m for m in (lists[0] if lists else []) if isinstance(m, str) and m.startswith("light.")]}


def areas_of(c):
    """{entity_id: area name}, or None when Home Assistant didn't give them. Asked past Client.call: a 401 there would
    read HA_TOKEN_CMD's token again, and Home Assistant may refuse templates to a token that isn't an admin's, which
    says nothing about the token"""
    try:
        if not c.base:
            c.base, c.host = c.pick()
        got = client.request(c.base, c.tok, "POST", "/api/template", {"template": AREAS_TEMPLATE}, host=c.host)
        got = json.loads(got) if isinstance(got, str) else got
        return got if isinstance(got, dict) else None
    except (OSError, ValueError, Unreachable):
        return None


def lights(c, need_areas=False):
    """Every light Home Assistant has, with its area ("" without one), by name: [{id, name, area, ...light()}].
    need_areas: Unreachable when the areas can't be had (a suggestion made without them would be no rooms at all)"""
    states = call(c, "GET", "/api/states") or []
    areas = areas_of(c)
    if areas is None:
        if need_areas:
            raise Unreachable("Home Assistant didn't give its areas (a token that isn't an admin's may not read them): "
                              "make your rooms with ⌘⇧N")
        areas = {}
    out = []
    for s in states:
        eid = s.get("entity_id", "")
        if not eid.startswith("light."):
            continue
        li = light(eid, s.get("state", ""), s.get("attributes") or {})
        li["area"] = areas.get(eid, "")
        out.append(li)
    out.sort(key=lambda li: li["name"].casefold())
    return out


def switch(c, ids, on, pct=None):
    """Turns the lights on (at pct %, when given) or off, all in one call: a room's All off is one request"""
    if not ids:
        return
    if on and pct is not None and pct <= 0:
        on = False
    body = {"entity_id": list(ids)}
    if on and pct is not None:
        body["brightness_pct"] = max(1, min(100, round(pct)))
    call(c, "POST", f"/api/services/light/{'turn_on' if on else 'turn_off'}", body)
