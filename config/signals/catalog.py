"""The signal catalogue: every signal Nightdrive sends, named and described in one place (Dashboard #3747 › Luettelo).

Each owner describes its own, as tools are in mcp.json: the core in config/signals/*.json, a plugin in
plugins/<id>/signals.json (the repo's and the external ones). A file is {"signals": [entry, …]}, an entry
  {"name": "mail.new", "kind": "event", "area": "mail", "summary": "…", "data": {"from": "…"},
   "examples": ["when Matti replies"], "source": "…"}
and for some, "key": "name" (the data field that tells instances apart: the broker fills a signal's key from it) and
"coalesce_ms": 300 (a state that changes fast, as focus does: the broker passes its first value at once and then
the latest once a period, never dropping the last; #3767), and "notify": {"title": "Mail from {from}", "body":
"{subject}", "icon": "lucide:mail", "urgency": "normal", "actions": [{"label": "Open", "run": ["nightdrive", "mail",
"{thread}"]}]}: the notification Nightdrive shows for it, as a default rule the user may mute or replace
(rules_defaults.py, #3776). {field}s are the signal's. So that a source's notification looks as it did before it moved
onto the bus (#3777): "app" is the name it shows under (Mail, not Nightdrive), "tag" its stack tag (the next one with
the same tag takes its place), "desktop_entry" the app's .desktop entry, "glyph" the Lucide
name its quick task shows when "icon" is the app's own (#4518); a button with "click": true is the click on
the card rather than a button, one with "if": "field" shows only when that field is there and not empty or false; and
"when": [{field, op, value}] (rules_match's conditions) says when it shows at all ("batch le 3"). "clear": {"topic":
"mail.sent", "match": {"thread": "{thread}"}} is the signal that says it was dealt with: put off with the card's Later,
its quick task clears itself when that comes (Tasks' quick.py, #4490, #4492). "shown_by": "…"
names a source that shows the notification itself, as it lives on after it shows (Bluetooth's gains the battery, "No
internet" is taken back): still a default rule to mute or replace, but the bus doesn't show it (rules_shown.py, #3778).
"sent_on": {"on": "day.first_unlock", "run": ["today", "invite"]} is the default rule that sends it: on that other
signal, the command runs and sends this one (Today's morning invitation, #3287), muted with its notification.
name is a topic (wire.py), or a family ending in .* (user.*: scripts' own); kind event, state or request (and a
request's name ends in .request); area the Access area that may read it (config/mcp/areas.py, "signals" for the
desktop's own: power, devices, sessions, or a plugin's own id, as for its tools); data each field's meaning, as text, or {"desc": …, "area": …} for a field
more private than its signal (a window's title is screen's, a notification's body notifications'): visible() takes
it out of what Claude sees unless that area may be read. "hide_unless": {"field": F, "option": O} keeps a signal whose
field F is true from Claude unless its area's own choice O is on (Home Assistant's presence entities, Access › Home
Assistant › Presence, #3775). Rules see every field and signal. examples what a person would say (Claude reads
them to pick a signal); source what sends it, for the reader.

`nightdrive signals list` shows it, `watch` marks a topic missing from it, `plugin check` checks a plugin's file, and
catalog_test.py the core's. Claude's catalogue tool (#3755) reads the same.
"""
import glob, json, os, sys

HERE = os.path.dirname(os.path.realpath(__file__))
REPO = os.path.realpath(os.path.join(HERE, "../.."))
EXTERNAL = os.path.expanduser("~/.local/share/nightdrive/plugins")
# An external plugin added but not yet installed (bin/nightdrive's $fresh): none of its code may run, and a signal's
# sent_on is a command the bus would run (#4689)
FRESH = os.path.expanduser("~/.local/state/nightdrive/plugins-new")
# A plugin switched off (nightdrive plugins off, bin/nightdrive's $off): its signals stay listed, so rules that name them
# stay valid, but what the bus would do for it is left out, its sent_on command and its default notification (#4915)
OFF = os.path.expanduser("~/.local/state/nightdrive/plugins-off")
# What an off plugin's entries lose: each makes the bus act on the plugin's behalf (rules_defaults.py)
ACTS = ("sent_on", "notify")
KEYS = {"name", "kind", "area", "summary", "data", "examples", "source", "key", "coalesce_ms", "notify", "hide_unless",
        "sent_on"}
NOTIFY_KEYS = {"title", "body", "icon", "urgency", "actions", "app", "tag", "desktop_entry", "glyph", "when", "shown_by",
               "clear"}
BUTTON_KEYS = {"label", "run", "click", "if"}
MAX_BUTTONS = 4     # Mail's Reply, Reply with Claude, Archive and Delete; the click on the card isn't one
MAX_COALESCE_MS = 60000
NEEDED = ("name", "kind", "area", "summary")
OWN_AREA = "signals"      # the desktop's own signals, an Access area of their own (#3755)

sys.path.insert(0, HERE)
import wire  # noqa: E402


def areas():
    """The Access areas a signal may belong to: config/mcp/areas.py's, and signals."""
    sys.path.insert(0, os.path.join(REPO, "config/mcp"))
    try:
        import areas as a
        return set(a.AREAS) | {OWN_AREA}
    finally:
        sys.path.pop(0)


def area_options(area):
    """The ids of an Access area's own choices (Home Assistant's presence): hide_unless names one."""
    sys.path.insert(0, os.path.join(REPO, "config/mcp"))
    try:
        import areas as a
        return {o.get("id") for o in a.options(area)}
    finally:
        sys.path.pop(0)


def files(repo=REPO, external=EXTERNAL, fresh=FRESH):
    """[(path, owner)]: the core's files, then each plugin's signals.json, an external one's once it is installed."""
    out = [(p, "core") for p in sorted(glob.glob(os.path.join(repo, "config/signals/*.json")))]
    for base in (os.path.join(repo, "plugins"), external):
        for p in sorted(glob.glob(os.path.join(base, "*", "signals.json"))):
            owner = os.path.basename(os.path.dirname(p))
            if base == external and os.path.exists(os.path.join(fresh, owner)):
                continue
            out.append((p, owner))
    return out


def check_entry(e, known_areas):
    """What is wrong with one entry, as short texts (none when it's fine)."""
    if not isinstance(e, dict):
        return ["an entry that isn't an object"]
    out = [f"unknown key {k!r}" for k in sorted(set(e) - KEYS)]
    out += [f"no {k}" for k in NEEDED if not e.get(k)]
    name = e.get("name", "")
    family = isinstance(name, str) and name.endswith(".*")
    if name and not (wire.valid_topic(name[:-2] if family else name)):
        out.append(f"name {name!r}: lower case words joined by dots, or a family ending in .*")
    kind = e.get("kind")
    if kind and kind not in wire.KINDS:
        out.append(f"kind {kind!r}: {', '.join(wire.KINDS)}")
    if kind and isinstance(name, str) and not family and (kind == "request") != name.endswith(".request"):
        out.append("a request's name ends in .request, and only a request's")
    if e.get("area") and e["area"] not in known_areas:
        out.append(f"area {e['area']!r}: an Access area (config/mcp/areas.py), {OWN_AREA}, or the plugin's own id")
    if "summary" in e and not isinstance(e["summary"], str):
        out.append("summary: text")
    data = e.get("data", {})
    if not isinstance(data, dict) or not all(isinstance(k, str) and field_ok(v, known_areas) for k, v in data.items()):
        out.append('data: {field: what it is, or {"desc": what it is, "area": an Access area}}')
        data = {}
    if "key" in e and (not isinstance(e["key"], str) or e["key"] not in data):
        out.append("key: the name of one of its data fields")
    if "hide_unless" in e:
        h = e["hide_unless"]
        if not (isinstance(h, dict) and set(h) == {"field", "option"} and h["field"] in data
                and h["option"] in area_options(e.get("area"))):
            out.append("hide_unless: {\"field\": one of its data fields, \"option\": one of its area's own choices}")
    if "notify" in e:
        out += notify_problems(e["notify"], kind, family)
    if "sent_on" in e:
        out += sent_on_problems(e["sent_on"], kind, family)
    if "coalesce_ms" in e:
        c = e["coalesce_ms"]
        if kind != "state":
            out.append("coalesce_ms: only a state's values are coalesced")
        elif not isinstance(c, int) or isinstance(c, bool) or not 0 <= c <= MAX_COALESCE_MS:
            out.append(f"coalesce_ms: milliseconds, 0 to {MAX_COALESCE_MS}")
    ex = e.get("examples", [])
    if not isinstance(ex, list) or not all(isinstance(x, str) for x in ex):
        out.append("examples: a list of texts")
    if "source" in e and not isinstance(e["source"], str):
        out.append("source: text")
    return out


def sent_on_problems(s, kind, family):
    """The default rule that sends an event: {"on": another topic, "run": [command, args…]} (rules_defaults.py)."""
    if family or kind != "event":
        return ["sent_on: only for one event, not a state, a request or a family"]
    if not (isinstance(s, dict) and set(s) == {"on", "run"} and isinstance(s["on"], str) and wire.valid_topic(s["on"])
            and isinstance(s["run"], list) and s["run"] and all(isinstance(x, str) and x for x in s["run"])):
        return ['sent_on: {"on": a topic, "run": [command, args…]}']
    return []


def notify_problems(n, kind, family):
    """What is wrong with an entry's notification template."""
    if not isinstance(n, dict) or not isinstance(n.get("title"), str) or not n["title"].strip():
        return ["notify: {title, body, icon, urgency, actions}, a title at least"]
    out = [f"notify: unknown key {k!r}" for k in sorted(set(n) - NOTIFY_KEYS)]
    if kind == "request" or family:
        out.append("notify: only for one event or state, not a request or a family")
    for k in ("body", "icon", "app", "tag", "desktop_entry", "glyph", "shown_by"):
        if k in n and not isinstance(n[k], str):
            out.append(f"notify: {k} is text")
    if n.get("urgency", "normal") not in ("low", "normal", "critical"):
        out.append("notify: urgency low, normal or critical")
    buttons = n.get("actions", [])
    if not isinstance(buttons, list) or not all(button_ok(b) for b in buttons) or len(
            [b for b in buttons if not b.get("click")]) > MAX_BUTTONS or len(
            [b for b in buttons if b.get("click") and "if" not in b]) > 1:
        out.append(f'notify: actions are at most {MAX_BUTTONS} {{"label": …, "run": [command, args…]}} (and "if": '
                   '"field"), and one with "click": true (more with "if")')
    if "clear" in n and not clear_ok(n["clear"]):
        out.append('notify: clear is {"topic": "…", "match": {"field": "text"}}')
    if "when" in n:
        import rules_match
        if not isinstance(n["when"], list):
            out.append("notify: when is a list of conditions")
        else:
            out += [f"notify: {p}" for c in n["when"] for p in rules_match.condition_problems(c, "when")]
    return out


def clear_ok(c):
    return (isinstance(c, dict) and set(c) <= {"topic", "match"} and isinstance(c.get("topic"), str) and c["topic"]
            and isinstance(c.get("match", {}), dict) and all(isinstance(v, str) for v in c.get("match", {}).values()))


def button_ok(b):
    return (isinstance(b, dict) and {"label", "run"} <= set(b) <= BUTTON_KEYS and isinstance(b["label"], str)
            and b["label"] and isinstance(b["run"], list) and b["run"] and all(isinstance(w, str) and w for w in b["run"])
            and isinstance(b.get("click", False), bool) and isinstance(b.get("if", "x"), str) and b.get("if", "x"))


def field_ok(v, known_areas):
    """A data field's description: text, or {desc: text, area: a known area}."""
    if isinstance(v, str):
        return True
    return (isinstance(v, dict) and set(v) <= {"desc", "area"} and isinstance(v.get("desc"), str)
            and v.get("area") in known_areas)


def check_file(path, known_areas=None):
    """[(name or None, problem)] for one file: it parses, its entries are sound, no name twice."""
    known_areas = known_areas if known_areas is not None else areas()
    if os.path.basename(path) == "signals.json":
        # A plugin's own area is its id, as for its tools in mcp.json (keep-awake's keep_awake, #3758)
        known_areas = set(known_areas) | {os.path.basename(os.path.dirname(os.path.realpath(path)))}
    try:
        with open(path) as f:
            doc = json.load(f)
    except (OSError, ValueError) as e:
        return [(None, f"doesn't parse: {e}")]
    entries = doc.get("signals") if isinstance(doc, dict) else None
    if not isinstance(entries, list):
        return [(None, 'a catalogue file is {"signals": [entry, …]}')]
    out, seen = [], set()
    for e in entries:
        name = e.get("name") if isinstance(e, dict) else None
        out += [(name, p) for p in check_entry(e, known_areas)]
        if name in seen:
            out.append((name, "named twice"))
        seen.add(name)
    return out


def load(repo=REPO, external=EXTERNAL, fresh=FRESH, off=OFF):
    """(entries, problems): every sound entry, each with its owner, sorted by name; a bad file or entry is left out
    and told in problems as "path: name: problem", so one plugin's mistake doesn't hide the rest. A plugin that is off
    keeps its entries without ACTS (#4915)."""
    known = areas()
    entries, problems, owner_of = [], [], {}
    for path, owner in files(repo, external, fresh):
        switched_off = owner != "core" and os.path.exists(os.path.join(off, owner))
        bad = check_file(path, known)
        problems += [f"{path}: {n or '-'}: {p}" for n, p in bad]
        if any(n is None for n, _ in bad):
            continue
        broken = {n for n, _ in bad}
        for e in json.load(open(path))["signals"]:
            if e["name"] in broken:
                continue
            if e["name"] in owner_of:
                problems.append(f"{path}: {e['name']}: also in {owner_of[e['name']]}'s catalogue")
                continue
            owner_of[e["name"]] = owner
            if switched_off:
                e = {k: v for k, v in e.items() if k not in ACTS}
            entries.append({"data": {}, "examples": [], "source": "", **e, "owner": owner})
    entries.sort(key=lambda e: e["name"])
    return entries, problems


def known_matcher(entries):
    """topic → bool: in the catalogue, by name or by family (user.* covers user.anything)."""
    names = {e["name"] for e in entries}
    families = tuple(n[:-1] for n in names if n.endswith(".*"))     # "user."
    return lambda t: t in names or t.startswith(families)


def describe(field):
    """A data field's description as text, whichever form the catalogue gives it in."""
    return field if isinstance(field, str) else field.get("desc", "")


class Index:
    """Topic → its entry, by name or by family (user.* for user.anything): what the broker and visible() look up for
    every signal, so a dict lookup and, for the few families, a prefix test."""

    def __init__(self, entries):
        self.names = {e["name"]: e for e in entries if not e["name"].endswith(".*")}
        self.families = [(e["name"][:-1], e) for e in entries if e["name"].endswith(".*")]

    def get(self, topic):
        e = self.names.get(topic)
        if e is not None:
            return e
        for prefix, e in self.families:
            if topic.startswith(prefix):
                return e
        return None


def visible(msg, allowed, index, option=None):
    """The signal as Claude may see it, or None: None when its area may not be read (a topic missing from the
    catalogue counts as the desktop's own, signals), or when its hide_unless field is true and option(area, choice)
    isn't (#3775), else a copy without the data fields whose own area may not be (#3767). allowed is the set of areas
    Access lets Claude read; signals_recent (#3755) calls this."""
    e = index.get(msg.get("t", ""))
    if (e["area"] if e else OWN_AREA) not in allowed:
        return None
    h = e.get("hide_unless") if e else None
    if h and (msg.get("data") or {}).get(h["field"]) is True and not (option and option(e["area"], h["option"])):
        return None
    fields = e.get("data", {}) if e else {}
    hidden = [k for k, v in fields.items() if isinstance(v, dict) and v.get("area") not in allowed]
    if not hidden or not any(k in msg.get("data", {}) for k in hidden):
        return msg
    return {**msg, "data": {k: v for k, v in msg["data"].items() if k not in hidden}}
