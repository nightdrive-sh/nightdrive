"""What a rule marked "hub": true may be (#5735): one that the Hub's machine runs with the computer off
(config/hub/rules/runner.py) instead of the bus here. Both sides ask this: the store before it keeps one, and the
Hub's service before it runs one, as a file of a synced folder may say anything.

- It waits for a time of day (clock), for a Home Assistant entity it names (home_assistant.state, `entity eq` or
  `in`), or for the phone at one location (place.arrive, place.leave with `place eq`, #5736: the computer's own coming by
  its Wi-Fi isn't known there), and a while asks only about such entities: nothing else is known there.
- It does what ALLOWED names and sends notifications to the phone. No command, no Claude, no other tool.
- It never unlocks, opens or disarms, nor turns an automation on or off, whatever Access allows on the computer, and
  runs no script or automation: what one would do can be read only with an admin's token, which the Hub isn't given.
  A scene's locks and covers are looked at there before it runs (ha.py).
Text in an action may have {fields}; what a device does may not, so the whole of it is seen before it is kept.
"""
import re

import rules_match
import rules_time

TOPIC = "home_assistant.state"
PLACED = ("place.arrive", "place.leave")
ENTITY = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")
ID = re.compile(r"[A-Za-z0-9_-]{1,64}")          # phones.REMIND_ID
MOST_ENTITIES = 50        # a rule: more is a runaway script's
SET, BRIGHTNESS = "home_assistant_set", "home_assistant_brightness"
# (domain, state) → Home Assistant's service. What isn't here isn't done from the Hub
ALLOWED = {**{(d, s): "turn_" + s for d in ("light", "switch", "fan", "climate", "media_player", "input_boolean")
              for s in ("on", "off")},
           ("cover", "close"): "close_cover", ("lock", "lock"): "lock", ("scene", "run"): "turn_on",
           ("button", "run"): "press", ("input_button", "run"): "press"}
OPENING = ("unlock", "open")
ONLY_HERE = ("unless", "instead", "login", "on_expire", "app", "row")     # keys of the bus on the computer


def ids_of(v):
    """The entity ids of a condition's value, None when one of them isn't an id."""
    vals = v if isinstance(v, list) else [v]
    ids = [s.lower() for s in vals if isinstance(s, str) and ENTITY.fullmatch(s.lower())]
    return ids if ids and len(ids) == len(vals) else None


def waited(rule):
    """The entities a rule on TOPIC names: every one it could fire for."""
    out = []
    for c in rule.get("if") or ():
        if c.get("field") in ("entity", "@key") and c.get("op") in ("eq", "in"):
            out += ids_of(c.get("value")) or []
    return out


def location(rule):
    """("arrive" | "leave", the location's name folded) of a rule that waits for the phone at one, else None."""
    if rule.get("on") not in PLACED:
        return None
    names = [c["value"] for c in rule.get("if") or () if c.get("field") == "place" and c.get("op") == "eq"]
    one = len(names) == 1 and isinstance(names[0], str) and names[0].strip()
    return (rule["on"][6:], one.casefold()) if one else None


def place_problems(rule, conds):
    """What a rule on place.arrive or place.leave asks that isn't known there."""
    out = []
    if location({**rule, "if": conds}) is None:
        out.append(f"{rule['on']} there names one location: --if 'place eq home'")
    if any(c.get("field") not in ("place", "by") for c in conds):
        out.append(f"of {rule['on']} only place and by are known there")
    if any(c.get("field") == "by" and not rules_match.holds(c.get("op"), "phone", c.get("value")) for c in conds):
        out.append("by: only your phone's coming and going is known there, the computer's own Wi-Fi isn't")
    if "for" in rule:
        out.append("for goes with a state, not with " + rule["on"])
    return out


def entities(rule):
    """Every entity whose state the rule needs known."""
    asked = [c["key"].lower() for c in rule.get("while") or () if c.get("key")]
    return sorted(set(waited(rule) if rule["on"] == TOPIC else []) | set(asked))


def needs_home(rule):
    """Whether it needs Home Assistant: a time and a notification alone don't, nor its token."""
    return rule["on"] == TOPIC or bool(rule.get("while")) or any(a["type"] == "tool" for a in rule["do"])


def tool_problem(a):
    """Why the Hub doesn't do this tool action, or None."""
    args = a.get("args", {})
    if a.get("tool") not in (SET, BRIGHTNESS):
        return f"{a.get('tool')} doesn't run there: of the tools only {SET} and {BRIGHTNESS} do"
    if not isinstance(args, dict):
        return f"{a['tool']}: args is an object"
    eid = args.get("entity")
    if not isinstance(eid, str) or not ENTITY.fullmatch(eid):
        return f"{a['tool']}: entity is one device's id as it is (light.kitchen), without {{fields}}"
    domain = eid.partition(".")[0]
    if a["tool"] == BRIGHTNESS:
        pct = args.get("brightness")
        if domain != "light" or set(args) != {"entity", "brightness"}:
            return f"{BRIGHTNESS}: a light's entity and brightness"
        if isinstance(pct, bool) or not isinstance(pct, int) or not 1 <= pct <= 100:
            return f"{BRIGHTNESS}: brightness is 1 to 100"
        return None
    state = args.get("state")
    if set(args) != {"entity", "state"} or not isinstance(state, str):
        return f"{SET}: entity and state"
    if state in OPENING:
        return f"{eid} can't be set to {state}: a rule in the Hub only locks and closes, whatever Access allows here"
    if domain in ("script", "automation"):
        return f"{eid}: a rule in the Hub runs no {domain}, as what it would open can't be checked there (a scene can)"
    if (domain, state) not in ALLOWED:
        return f"{eid} can't be set to {state} from the Hub"
    return None


def action_problem(a):
    if not isinstance(a, dict):
        return "an action is an object"
    t = a.get("type")
    if t == "tool":
        return tool_problem(a)
    if t != "notify":
        return (f"no {t} action there: it sends notifications to your phone (notify) and switches Home Assistant's "
                f"devices ({SET}, {BRIGHTNESS})")
    extra = sorted(set(a) - {"type", "title", "body"})
    return f"a notification there has a title and a body, no {', '.join(extra)}" if extra else None


def problems(rule):
    """Why the Hub can't run this rule, as texts; [] when it can. The rule's general form is checked elsewhere
    (rules_store.problems; whole(), on the Hub)."""
    out = [f"no {k} there" for k in ONLY_HERE if k in rule]
    if "id" in rule and not (isinstance(rule["id"], str) and ID.fullmatch(rule["id"])):
        out.append("its id is the name of its file there: letters, digits, - and _, at most 64")
    on = rule.get("on")
    if on not in ("clock", TOPIC, *PLACED):
        out.append(f"it waits there for a time (clock), a Home Assistant entity ({TOPIC}) or your phone at a location "
                   f"({', '.join(PLACED)}), not {on!r}: the rest is known only on this computer")
    conds, during = rule.get("if", []), rule.get("while", [])
    conds, during = [[c for c in x if isinstance(c, dict)] if isinstance(x, list) else [] for x in (conds, during)]
    if on == TOPIC and not waited({"if": conds}):
        out.append(f"{TOPIC} needs the entity it waits for: --if 'entity eq binary_sensor.door'")
    if on in PLACED:
        out += place_problems(rule, conds)
    for c in during:
        if c.get("topic") != TOPIC or ids_of(c.get("key")) is None:
            out.append(f"a while there names a Home Assistant entity: '{TOPIC}@light.hall state eq on'")
    acts = rule.get("do")
    out += [p for p in map(action_problem, acts if isinstance(acts, list) else []) if p]
    if not out and len(entities({**rule, "if": conds, "while": during})) > MOST_ENTITIES:
        out.append(f"at most {MOST_ENTITIES} entities")
    return ["hub: " + p for p in out]


def text_ok(v, needed):
    return isinstance(v, str) and len(v) <= 2000 and (bool(v.strip()) or not needed)


def whole(rule):
    """Everything the Hub's service wants of a rule's file, as texts: its form too, which no one has checked there."""
    if not isinstance(rule, dict):
        return ["not an object"]
    acts = rule.get("do")
    if not isinstance(acts, list) or not 1 <= len(acts) <= 10:
        return ["do: a list of 1 to 10 actions"]
    out = rules_match.problems(rule) + rules_time.problems(rule)
    out = out or problems(rule)
    for a in acts if not out else ():
        if a["type"] == "notify" and not (text_ok(a.get("title"), True) and text_ok(a.get("body", ""), False)):
            out.append("notify: a title and a body, as text")
    for k in ("created", "expires"):
        if k in rule and (isinstance(rule[k], bool) or not isinstance(rule[k], (int, float))):
            out.append(f"{k}: a Unix time")
    if not all(isinstance(rule.get(k, ""), str) for k in ("label", "zone")) or not isinstance(rule.get("once", False), bool):
        out.append("label and zone are text, once true or false")
    return out
