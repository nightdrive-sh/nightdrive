"""What a config Claude writes, or a service it calls, reaches that Access's automations and presence choices keep from
it (#5553): lib/configs.py and lib/service.py ask here; the unlock choice's is lib/opens.py.

- Automations: any turn_on, turn_off or toggle (automation's or homeassistant's) that names an automation, or names
  its targets another way (an area, a device, a label, a template), and a templated service, which may be one.
- Presence: every entity id the config or data names, in its keys and values and inside templates, checked as the
  signals' check does (a person, a phone, a zone's count of people, a sensor by its class or name). A template that
  reads states without naming them (`states.person`, `expand`, a loop over `states`) can't be told, so it counts; so
  do conversation's services, which answer anything about the home, and an automation's trigger.to_state when it
  is triggered by one of them (its trigger names it, so it's caught as named).
"""
import re

import opens
from presence import tells_presence

SWITCH = ("turn_on", "turn_off", "toggle")
# Whose state says where people are, whatever its name: a zone's is how many people are in it
WHERE = ("person", "device_tracker", "zone")
# Services that answer with whatever the home knows, presence too
ASKS_ANYTHING = ("conversation.",)
# Ids a template names: in quotes ('person.jari'), or as states.person.jari
QUOTED = re.compile(r"""['"]([a-z_]+\.[a-z0-9_]+)['"]""")
DOTTED = re.compile(r"\bstates\.([a-z_]+\.[a-z0-9_]+)")
# What reads states without naming them, once the named ones are taken out
UNNAMED = re.compile(r"\bstates\b|\bexpand\s*\(|_entities\s*\(|\bclosest\s*\(|\bdistance\s*\(")


def services(calls):
    return [str(c.get("action", c.get("service", c.get("service_template", "")))) for c in calls]


def switches_automation(calls):
    """Whether one of these calls may turn an automation on or off"""
    for call in calls:
        service = str(call.get("action", call.get("service", call.get("service_template", ""))))
        if opens.templated(service):
            return True
        domain, _, name = service.partition(".")
        if name not in SWITCH or domain not in ("automation", "homeassistant"):
            continue
        ids, other = opens.named(call)
        if domain == "automation" or other or any(i.startswith("automation.") for i in ids):
            return True
    return False


def strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, list):
        for v in node:
            yield from strings(v)
    elif isinstance(node, dict):
        for k, v in node.items():
            yield from strings(k)
            yield from strings(v)


def named_anywhere(node):
    """Every entity id the node names, whole or in a template; and whether a template reads states it doesn't name"""
    ids, unnamed = set(), False
    for s in strings(node):
        ids.update(w for w in re.split(r"[\s,]+", s) if opens.ENTITY.fullmatch(w))
        if opens.templated(s):
            found = QUOTED.findall(s) + DOTTED.findall(s)
            ids.update(found)
            rest = DOTTED.sub("", QUOTED.sub("''", s))
            rest = re.sub(r"\bstates\s*\(\s*''", "", rest)   # states('sensor.x'): named, so it's told above
            unnamed = unnamed or bool(UNNAMED.search(rest))
    return ids, unnamed


def presence_hits(c, node):
    """What in the node tells whether anyone is home: the ids, or a line for what can't be told. Empty when nothing."""
    ids, unnamed = named_anywhere(node)
    attrs = {}
    if any(i.partition(".")[0] not in WHERE for i in ids):
        try:
            got = c.call("GET", "/api/states")
            attrs = {s["entity_id"]: s.get("attributes", {}) for s in got if isinstance(s, dict) and "entity_id" in s}
        except Exception:
            attrs = {}   # their names can't be read: the ids alone still tell most
    hits = sorted(i for i in ids if i.partition(".")[0] in WHERE or tells_presence(i, attrs.get(i, {})))
    if unnamed:
        hits.append("a template that reads states it doesn't name")
    return hits


def asks_anything(service):
    return service.startswith(ASKS_ANYTHING)


def hidden(eid, attrs):
    """A state Claude doesn't get back without the presence choice"""
    return eid.partition(".")[0] in WHERE or tells_presence(eid, attrs or {})
