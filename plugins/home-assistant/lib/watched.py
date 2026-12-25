"""Which Home Assistant entities the rules use (state_signals.py, #3775): only those go on the bus.

A home sends thousands of state changes an hour (power meters, signal strengths); the bus wants the few a rule waits
for. So an entity is watched only when a rule names it:
  on home_assistant.state (or a pattern that takes it, home_assistant.*), with --if 'entity eq light.hall' (or @key,
    or `in` a list of them);
  --while 'home_assistant.state@binary_sensor.door state eq on': the state's key is the entity.
A rule on home_assistant.state that names none watches nothing: Home Assistant's state trigger takes entity ids, and a
glob would be the flood this avoids.
"""
import json
import os
import re

TOPIC = "home_assistant.state"
ENTITY_RE = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")
MAX_ENTITIES = 200     # far more than anyone's rules name; a runaway script's rules stop here
FIELDS = ("entity", "@key")


def rules_path():
    return os.path.expanduser("~/.local/state/nightdrive/rules.json")


def read_rules(p=None):
    try:
        with open(p or rules_path()) as f:
            rules = json.load(f).get("rules", [])
    except (OSError, ValueError, AttributeError):
        return []
    return [r for r in rules if isinstance(r, dict)]


def takes(on):
    """Whether a rule's on (a topic or a pattern: a * word is one word, the last one the rest) takes TOPIC"""
    if not isinstance(on, str):
        return False
    want, have = on.split("."), TOPIC.split(".")
    for i, w in enumerate(want):
        if w == "*" and i == len(want) - 1:
            return True
        if i >= len(have) or (w != "*" and w != have[i]):
            return False
    return len(want) == len(have)


def entity_ids(v):
    vals = v if isinstance(v, list) else [v]
    return [s.lower() for s in vals if isinstance(s, str) and ENTITY_RE.match(s.lower())]


def entities(rules):
    """(on, while): the entities rules wait for a change of, and those a while asks the value of. Sorted, capped."""
    on, during = set(), set()
    for r in rules:
        if r.get("hub"):
            continue        # the Hub's machine runs it, with a connection of its own (config/hub/rules/ha.py, #5735)
        if takes(r.get("on")):
            for c in r.get("if") or ():
                if isinstance(c, dict) and c.get("field") in FIELDS and c.get("op") in ("eq", "in"):
                    on.update(entity_ids(c.get("value")))
        for c in r.get("while") or ():
            if isinstance(c, dict) and c.get("topic") == TOPIC:
                during.update(entity_ids(c.get("key")))
    on = sorted(on)[:MAX_ENTITIES]
    during = sorted(during)[:max(0, MAX_ENTITIES - len(on))]
    return on, during
