"""What asks before it is done (#5068): whatever opens or unlocks. Locking and closing happen at once, opening
always asks, and no layout can take the question away.

So it is decided here from the entity, as Home Assistant has it at the press, never from what a block says of it:
  - unlocking a lock and opening a cover;
  - a scene or a script that would open or unlock something (the Home Assistant plugin's opens.py reads what it does),
    or switch what is named as a door, a gate or a lock; and a script that can't be read, unless the user trusts it;
  - a switch, a button or a number named so itself, or a group with such a one in it: what a relay does can't be read.
Anything Home Assistant doesn't tell counts as opening. The question shows Home Assistant's own name of the thing, so a
button a page calls "Night light" can't open a door unnoticed.

A script the user trusts is kept on this machine (~/.local/state/nightdrive/home/trusted.json), not in the layout, which
a sync, or Claude, may write. Trust covers only "can't be read": once a script can be, and opens something, it asks.
"""
import json
import os
import re

import ha  # noqa: F401  (the Home Assistant plugin's lib comes with it)
import opens
from opens import UNREAD

# Domains whose things open nothing, whatever their name ("Front door light"), and those opens.opens judges by what is
# done to them. Anything else a scene or a script names counts by its name: a switch, a valve, a group of them
PASSED = {"light", "sensor", "binary_sensor", "climate", "media_player", "camera", "image", "weather", "sun", "zone", "person",
          "device_tracker", "notify", "tts", "persistent_notification", "lock", "cover", "scene", "script", "automation",
          "mobile_app", "vacuum", "lawn_mower", "humidifier", "water_heater", "timer", "counter", "todo", "calendar", "recorder",
          "logbook", "system_log", "logger", "hue"}
JUDGED = {"lock", "cover", "scene", "script", "automation"}      # of those, the ones that open by what is done to them
# Services that hand something on to what Home Assistant can't tell about: a command, a message, a radio's own
OPAQUE = {"shell_command", "rest_command", "mqtt", "python_script", "pyscript", "hassio", "node_red", "zwave_js", "zha", "remote",
          "conversation"}
LIGHT_WORDS = {"light", "lights", "lamp", "lamps", "valo", "valot"}
IDS = re.compile(r"\b[a-z_]+\.[a-z0-9_]+")
OF_STATES = re.compile(r"\bstates\.(?=[a-z_]+\.[a-z0-9_])")      # a template's states.lock.front_door names lock.front_door
RUNS = ("scene", "script", "automation")
MAX_FOLLOW = 60           # scenes, scripts and group members one press is followed through


def state_dir():
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.environ["HOME"], ".local/state")
    return os.path.join(base, "nightdrive", "home")


def trusted():
    try:
        with open(os.path.join(state_dir(), "trusted.json")) as f:
            ids = json.load(f)
    except (OSError, ValueError):
        return []
    return [i for i in ids if isinstance(i, str)] if isinstance(ids, list) else []


def set_trusted(eid, on):
    """Adds a script to the trusted ones or takes it out; a list that can't be read is none, so it asks again"""
    ids = [i for i in trusted() if i != eid] + ([eid] if on else [])
    os.makedirs(state_dir(), exist_ok=True)
    path = os.path.join(state_dir(), "trusted.json")
    tmp = f"{path}.{os.getpid()}"
    with open(tmp, "w") as f:
        json.dump(sorted(ids), f)
    os.replace(tmp, path)
    return sorted(ids)


def name_of(now, eid):
    name = now.get("attributes", {}).get("friendly_name")
    return name if isinstance(name, str) and name else eid


def named_opening(c, ids, seen):
    """Those of ids that are named as a door, a gate or a lock in their id, their name, or in a group they are, and
    those that can't be asked about"""
    hits = []
    for eid in ids:
        if eid in seen:
            continue
        seen.add(eid)
        if len(seen) > MAX_FOLLOW:
            return hits + [eid + UNREAD]
        group = eid.startswith("group.")              # what is in a group tells more than its name
        if not group and opens.opening(eid, {}):
            hits.append(eid)
            continue
        try:
            now = c.call("GET", "/api/states/" + eid)
        except Exception as e:
            if getattr(e, "code", None) != 404:       # one Home Assistant doesn't have switches nothing
                hits.append(eid + UNREAD)
            continue
        attrs = now.get("attributes", {}) if isinstance(now, dict) else {}
        inside = members(attrs)
        if opens.opening(eid, attrs) and not (group and inside and all(domain_of(m) in PASSED for m in inside)):
            hits.append(eid)
        else:
            hits += named_opening(c, unpassed(inside), seen)
    return hits


def domain_of(eid):
    return eid.split(".", 1)[0]


def unpassed(ids):
    return [i for i in ids if domain_of(i) not in PASSED]


def members(attrs):
    ids = attrs.get("entity_id")
    return [m for m in ids if isinstance(m, str) and opens.ENTITY.fullmatch(m)] if isinstance(ids, list) else []


def service_of(call):
    service = call.get("action", call.get("service", call.get("service_template")))
    return service if isinstance(service, str) else ""


def actions(cfg):
    return cfg.get("sequence", cfg.get("actions", cfg.get("action")))


def hue(attrs):
    """A Hue scene doesn't list its lights, but says it is a room's or a zone's"""
    return "group_type" in attrs and "is_dynamic" in attrs


def unlisted(now):
    """Whether a scene doesn't say what it sets: one of an integration's own"""
    attrs = now.get("attributes", {})
    return not isinstance(attrs.get("entity_id"), list) and not hue(attrs)


def harmless(attrs):
    """Whether a scene sets only lights and the like: then its name ("Front door lights") says nothing more"""
    inside = members(attrs)
    return all(domain_of(m) in PASSED - JUDGED for m in inside) if inside else hue(attrs)


def says_opening(data):
    """Whether a call's data names a door, a gate or a lock: a topic, a payload, a command. A part that says it is a
    light (zigbee2mqtt/front_door_light/set) isn't one"""
    if isinstance(data, dict):
        return any(says_opening(x) for pair in data.items() for x in pair)
    if isinstance(data, list):
        return any(says_opening(x) for x in data)
    return isinstance(data, str) and any(opens.opening("", {"friendly_name": part}) and not LIGHT_WORDS & opens.words_of("", {"friendly_name": part})
                                         for part in re.split(r"[/\s]+", data))


def events(node):
    """The events a sequence fires, however deep: an automation may open something on one"""
    if isinstance(node, list):
        return [e for n in node for e in events(n)]
    if not isinstance(node, dict) or "condition" in node or service_of(node):
        return []
    if isinstance(node.get("event"), str):
        return [node]
    return [e for k, v in node.items() if k not in opens.NOT_ACTIONS for e in events(v)]


def switches(c, eid, now, seen):
    """What a scene, a script or an automation may open past the locks and covers opens.opens finds: every id in it
    that is named so, in the groups it names and in what it starts too, every service named so, and what can't be told.
    More than it may really do (one in a condition counts too), never less"""
    if eid in seen:
        return []
    seen.add(eid)
    if len(seen) > MAX_FOLLOW:
        return [eid + UNREAD]
    if eid.startswith("scene."):
        if now is None:
            try:
                now = c.call("GET", "/api/states/" + eid)
            except Exception as e:
                return [] if getattr(e, "code", None) == 404 else [eid + UNREAD]
        if unlisted(now):
            return [eid + UNREAD]
        return named_opening(c, unpassed(members(now["attributes"])), seen)
    cfg = opens.config(c, eid, now) or {}      # one that can't be read is opens.opens' to say
    calls, hits = [], []
    opens.calls_in(actions(cfg), calls)
    services = {service_of(call) for call in calls}
    for call in calls:
        service = service_of(call)
        domain = domain_of(service) if service else call.get("domain")
        if not domain or domain in PASSED:             # no domain: a scene by its id, followed below
            continue
        ids, other = opens.named(call)
        if service and opens.opening("x." + service.replace(".", "_"), {}):
            hits.append(service)
        elif domain in OPAQUE:
            data = {k: v for k, v in call.items() if k not in ("action", "service", "alias")}
            hits.append((service or f"a {domain} device") + ("" if says_opening(data) else UNREAD))
        elif domain != "homeassistant" and (other or not ids):
            hits.append((service or f"a {domain} device") + UNREAD)      # by its device, its area, a template, or not at all
    hits += [e["event"] + ("" if says_opening(e) else UNREAD) for e in events(actions(cfg))]
    text = OF_STATES.sub("", json.dumps(cfg))
    for other in sorted(set(IDS.findall(text)) - {s for s in services if not s.startswith("script.")}):
        domain, name = other.split(".", 1)
        if domain in RUNS:
            if name not in ("turn_on", "turn_off", "toggle", "reload", "trigger", "apply", "create"):
                hits += switches(c, other, None, seen)
        elif domain not in PASSED:
            hits += named_opening(c, [other], seen)
    return hits


def closes_only(c, eid, now):
    """Whether a script does nothing but lock and close: "Lock the doors" runs at once, though its name says doors"""
    cfg = opens.config(c, eid, now) or {}
    calls = []
    opens.calls_in(actions(cfg), calls)
    return bool(calls) and all(service_of(call) in opens.SAFE for call in calls)


def asks(c, eid, action, now):
    """The question to ask before `action` on eid, or None when it is done at once:
    {id, name, action, why, trustable: a script that only can't be read, which the user may say to trust}"""
    domain, attrs = eid.split(".", 1)[0], now.get("attributes", {})
    question = {"id": eid, "name": name_of(now, eid), "action": action, "why": "", "trustable": False}
    if domain in ("lock", "cover"):
        return question if action in ("unlock", "open") else None
    if domain in ("light", "climate"):
        return None
    if domain in ("scene", "script"):
        hits = set(opens.opens(c, eid, now)) | set(switches(c, eid, now, set()))
        known = sorted(h for h in hits if not h.endswith(UNREAD))
        if known:
            return {**question, "why": "It may open or unlock " + ", ".join(called(c, k) for k in known[:5])
                    + (f" and {len(known) - 5} more" if len(known) > 5 else "") + "."}
        if hits:
            if domain == "script" and eid in trusted():
                return None
            return {**question, "trustable": domain == "script",
                    "why": "What it does can't be read from Home Assistant, so it may open or unlock something."}
        if opens.opening(eid, attrs) and not (closes_only(c, eid, now) if domain == "script" else harmless(attrs)):
            return {**question, "why": "Its name says a door, a gate or a lock."}
        return None
    if named_opening(c, unpassed(members(attrs)), {eid}) or opens.opening(eid, attrs):
        return {**question, "why": "Its name, or one in it, says a door, a gate or a lock: it may open or unlock it."}
    return None


def called(c, eid):
    """Home Assistant's name for an id in the question, the id itself when it has none (a service, an area's doors)"""
    if not opens.ENTITY.fullmatch(eid):
        return eid
    try:
        now = c.call("GET", "/api/states/" + eid)
        return name_of(now, eid) if isinstance(now, dict) else eid
    except Exception:
        return eid
