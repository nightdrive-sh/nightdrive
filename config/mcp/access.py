#!/usr/bin/env python3
"""What the user lets Claude use: Settings › Claude › Access, read by Nightdrive's MCP server (plan: Dashboard #1761,
the model #1831).

~/.config/nightdrive/claude-access.json (Settings' Access page and Welcome write it, through this file only):
    {"version": 2, "level": "normal", "areas": {"mail": {"read": "allow"}, "software": {"modify": "no"}},
     "options": {"home-assistant": {"unlock": true}}}
level    strict, normal or open (levels.py): what every area's rights are to begin with
areas    the user's own: per area, read / modify / delete, each allow, ask or no. Only what differs from the level is
         written, so a right put back to the level's value follows the level again
options  the user's own of an area's own choices (areas.options: Home Assistant's locks, #1830), true or false, the
         same way. What can't be read is off: these only ever allow more. A list choice (the apps whose windows Claude
         sees without asking, #1832) is a list of window classes: {"screen": {"apps": ["kitty"]}}; levels leave it
         empty, but for the folders Claude can use (#1849), whose whole list is written once it differs from the
         level's. A list that hides (Mail's blocked senders, #1789) keeps what of it can be read, and closes the area's
         Read until it is fixed
bound    which folder each entry of a list of folders is (bound.py, #6069): {"notes": {"folders": {"Shared": "INODE:MADE"}}}.
         An entry without it, or whose folder is another one now, allows nothing
granted  the rights Claude's card turned on for good ({"home-assistant": ["modify"]}, grants.py, #5554), so the
         Access page can say so; kept until the user sets that right or a level, and only while it isn't No
A tool belongs to one right of its area (registry.Tool.right). No: it isn't listed and can't be called. Ask: it runs
only after the user allows that call on Nightdrive's card. Allow: it runs (a change with Undo). A tool with
consequences (class act) is at most Ask. The server reads this file on every tools/list and tools/call, so a change
applies at once.

Version 1 (until #1831: a row per area off, read or change, and act on or off) is read as version 2 and written as
such on the next change: off → all No; read → Modify and Delete No, and reading follows the level (Normal asks for
the private areas); change → the level's; act is gone, the card's Ask is built in.

    access.py                                  what applies, as JSON (Settings' Access page and the launcher read it)
    access.py level strict|normal|open         a level: your own values go back to it
    access.py set AREA read|modify|delete allow|ask|no
    access.py value AREA read|modify|delete    what applies to one right: allow, ask or no (ask-claude: the web)
    access.py free AREA                        the folders its tools use without asking, as a JSON list (Notes' window)
    access.py option AREA OPTION on|off
    access.py option AREA OPTION add|remove VALUE      a list choice
    access.py allowed                          what the user allowed once for good, a tool and its key a line (#1929)
    access.py forget TOOL [KEY]                forget that (without KEY, all of the tool's): the card asks again
"""

import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

import allowed  # noqa: E402  (after the path above)
import areas  # noqa: E402
import bound  # noqa: E402
import filelock  # noqa: E402
from areas import AREAS, RIGHTS  # noqa: E402,F401  (registry.py checks a tool's area against AREAS)
from levels import LEVELS, VALUES, option_preset, preset  # noqa: E402

FILE = Path.home() / ".config/nightdrive/claude-access.json"
VERSION = 2
# Without a file: Normal, since installing the server for Claude Code (`nightdrive mcp install`, Welcome's or Access's
# switch) is already the user's choice. A file that can't be read gives Strict: a typo mustn't open everything.
UNCHOSEN = "normal"
BROKEN = "strict"
# `nightdrive mcp install`'s note of what it added (register.py's STATE). Install writes the file, so once it has run
# a missing file is one taken away (a sync, a clean-up, a command), and that is Strict too, not Normal (#1885)
INSTALL_STATE = Path.home() / ".local/state/nightdrive/mcp-install.json"
AREA_ID = re.compile(r"[a-z][a-z0-9-]{0,63}")
# Where a file that couldn't be read as written is kept before a change replaces it (#4734): what the user wrote stays
BROKEN_COPY = ".broken"
LIST_ITEM = re.compile(r"[^\x00-\x1f\x7f]{1,200}")   # a list's entry without a pattern of its own: one line of text


def list_item(option):
    """The pattern of one entry of a list choice (areas.py's `item`), else one line of text."""
    return re.compile(option["item"]) if option.get("item") else LIST_ITEM


def option_default(level, area, option):
    """What a level gives one of an area's own choices: on or off, or a list's entries (empty unless the level fills
    it: the folders Claude can use)."""
    known = next((o for o in areas.options(area) if o["id"] == option), {})
    value = option_preset(level, area, option)
    if known.get("list"):
        return value if isinstance(value, list) else []
    return value


class Access:
    def __init__(self, level=UNCHOSEN, own=None, problem=None, own_options=None, granted=None, bound_to=None):
        self.level = level
        self.granted = granted or {}  # {area: [right]}: turned on by Always on Claude's card (#5554)
        # "area.read" closed by load because a list that hides can't be read whole: not the user's No, so Claude's
        # card (grants.py) can't open it
        self.held = set()
        self.own = own or {}          # {area: {right: value}}: the user's, apart from the level
        self.own_options = own_options or {}   # {area: {option: bool}}: the same for the areas' own choices
        self.bound_to = bound_to or {}   # {area: {option: {item: identity}}}: which folder each entry is (bound.py)
        self.there = {}               # live()'s answers: each looks at the disk
        self.problem = problem        # why the file wasn't used as such, for the log

    def preset(self, area, right):
        return preset(self.level, area, right)

    def value(self, area, right):
        """The right's value as set: the user's own, else the level's. One the right can't have (Ask for the web's
        Read, written by hand) is No: nothing could ask, and what can't be done mustn't open more."""
        value = self.own.get(area, {}).get(right) or self.preset(area, right)
        return value if value in areas.choices(area, right) else "no"

    def decide(self, cls, area, right):
        """allow, ask or no for a call of a tool of this class and right in this area. A tool with consequences
        never runs without the card."""
        value = self.value(area, right)
        return "ask" if value == "allow" and cls == "act" else value

    def option(self, area, option):
        """Whether one of an area's own choices is on (a list: what is on it): the user's, else the level's."""
        own = self.own_options.get(area, {}).get(option)
        return own if own is not None else option_default(self.level, area, option)

    def options(self, area):
        """All of an area's own choices as {id: bool}: what its tools' commands get (run.environment)."""
        return {o["id"]: (self.live if o.get("bound") else self.option)(area, o["id"]) for o in areas.options(area)}

    def live(self, area, option):
        """The entries of a list of folders that still are the folders the user picked (bound.py)."""
        if (area, option) not in self.there:
            kind = next(o["bound"] for o in areas.options(area) if o["id"] == option)
            known = self.bound_to.get(area, {}).get(option, {})
            self.there[area, option] = [i for i in self.option(area, option)
                                        if known.get(i) and bound.identity(kind, i) == known[i]]
        return self.there[area, option]

    def free(self, area):
        """The folders the area's tools use without asking (free_folders.py), [] when it has no such choice."""
        return next((self.live(area, o["id"]) for o in areas.options(area) if o.get("free")), [])

    def summary(self, tools=()):
        """What applies now, for Settings' Access page and the launcher: every area that has tools, with its rights, and
        each right's tools; a right without tools isn't there. tools: registry's Tool objects (the installed ones)."""
        by_area = {}
        for t in list(tools) + builtin_tools():
            by_area.setdefault(t.area, {}).setdefault(t.right, []).append(t)
        names = [a for a in AREAS if a in by_area] + sorted(a for a in by_area if a not in AREAS)
        rows = []
        for a in names:
            rights = {}
            for r in RIGHTS:
                found = by_area[a].get(r)
                if not found:
                    continue
                consequential = all(t.cls == "act" for t in found)
                # Where every tool asks anyway, Allow shows as the Ask it is
                shown = (lambda v: "ask" if consequential and v == "allow" else v)
                rights[r] = {
                    "value": shown(self.value(a, r)), "preset": shown(self.preset(a, r)),
                    "own": shown(self.value(a, r)) != shown(self.preset(a, r)),
                    "granted": r in self.granted.get(a, []) and self.value(a, r) != "no",
                    # Allow isn't offered where every tool asks anyway: it would say something that isn't so
                    "choices": ["ask", "no"] if consequential else list(areas.choices(a, r)),
                    "words": areas.words(a, r),
                    # Where it doesn't ask though the right does, or says No (free_folders.py)
                    "free": self.free(a) if self.value(a, r) != "allow" and any(t.spec.get("within") for t in found)
                    else [],
                    "tools": [{"name": t.name, "title": t.spec.get("title") or t.name,
                               "asks": t.cls == "act", "undo": t.cls == "change"} for t in found],
                }
            options = [{**o, "value": self.option(a, o["id"]), "preset": option_default(self.level, a, o["id"]),
                        "own": self.option(a, o["id"]) != option_default(self.level, a, o["id"]),
                        **({"stale": [i for i in self.option(a, o["id"]) if i not in self.live(a, o["id"])]}
                           if o.get("bound") else {})}
                       for o in areas.options(a)]
            rows.append({"id": a, "name": areas.name(a), "glyph": areas.glyph(a), "rights": rights,
                         "options": options})
        # The title's count is the rows' dots (#4734): not an Ask that shows as the level's (every tool asks
        # anyway), nor a value of an area or right without tools, which nothing shows and nothing applies to
        # A list that hides has its dot but isn't counted: a new level keeps it (set_level, #4736), so it doesn't make
        # the level Custom; kept is their count, for the window's question
        own = sum(r["own"] for row in rows for r in row["rights"].values()) + \
            sum(o["own"] for row in rows for o in row["options"] if not o.get("hides"))
        kept = sum(o["own"] for row in rows for o in row["options"] if o.get("hides"))
        # custom: a level the user has changed shows as Custom, not as that level (#1902); level stays the one it's from
        return {"file": str(FILE), "chosen": FILE.exists(), "level": self.level, "levels": list(LEVELS),
                "own": own, "kept": kept, "custom": own > 0, "areas": rows, **({"problem": self.problem} if self.problem else {})}


def builtin_tools():
    """Claude Code's own tools an area's right turns on (the web's WebSearch and WebFetch), shaped as registry's
    Tool objects for the summary: they read, and neither ask nor undo."""
    return [SimpleNamespace(area=a, right=r, cls="read", name=t["name"], spec={"title": t["title"]})
            for a in AREAS for r in RIGHTS for t in areas.builtin(a, r)]


def from_v1(data, path):
    """A version 1 file's rows as version 2's own values (see the docstring); what can't be read closes its area."""
    own, bad = {}, []
    rows = data.get("areas", {})
    for name, value in (rows.items() if isinstance(rows, dict) else []):
        if value == "change":
            continue
        if value not in ("off", "read"):
            bad.append(name)
        closed = ("modify", "delete") if value == "read" else RIGHTS
        own[name] = {r: "no" for r in closed}
    # The picture of a window was Apps and files' until it got a row of its own
    if "apps-files" in own and "read" in own["apps-files"]:
        own["screen"] = {"read": "no"}
    problem = f"{path}: unknown value for {', '.join(bad)}: off" if bad else None
    return own, problem


def installed():
    """Whether `nightdrive mcp install` has put the server or its rule in place; a note that can't be read says yes."""
    try:
        state = json.loads(INSTALL_STATE.read_text())
    except FileNotFoundError:
        return False
    except (OSError, ValueError):
        return True
    return not isinstance(state, dict) or bool(state.get("server") or state.get("rule"))


def load(path=None):
    if os.environ.get("NIGHTDRIVE_MCP_HUB") == "1":   # the Hub's fixed level, not a file (hub_profile.py, #4420)
        import hub_profile
        return hub_profile.rules()
    path = FILE if path is None else path   # FILE when called, not when defined: tests point it elsewhere
    try:
        data = json.loads(Path(path).read_text())
    except FileNotFoundError:
        if Path(path) == FILE and installed():
            return Access(BROKEN, problem=f"{path} is missing: Strict until you choose a level")
        return Access()
    except (OSError, ValueError) as e:
        return Access(BROKEN, problem=f"{path} can't be read ({e}): Strict until it's fixed")
    if not isinstance(data, dict):
        return Access(BROKEN, problem=f"{path} isn't a JSON object: Strict until it's fixed")
    level = data.get("level", UNCHOSEN)
    if level not in LEVELS:
        return Access(BROKEN, problem=f"{path}: unknown level {level!r}: Strict until it's fixed")
    version = data.get("version", 1)
    if version == 1:
        own, problem = from_v1(data, path)
        return Access(level, own, problem)
    if version != VERSION:
        return Access(BROKEN, problem=f"{path}: version {version!r} is newer than this Nightdrive: Strict until "
                                      "it's updated")
    own, bad = {}, []
    rows = data.get("areas", {})
    for name, rights in (rows.items() if isinstance(rows, dict) else []):
        if not isinstance(rights, dict):
            own[name] = {r: "no" for r in RIGHTS}   # what we can't read closes its area rather than opening it
            bad.append(name)
            continue
        for right, value in rights.items():
            if right not in RIGHTS:
                bad.append(f"{name}.{right}")
            elif value in VALUES:
                own.setdefault(name, {})[right] = value
            else:
                own.setdefault(name, {})[right] = "no"
                bad.append(f"{name}.{right}")
    own_options, held = {}, set()
    rows = data.get("options", {})
    for name, chosen in (rows.items() if isinstance(rows, dict) else []):
        lists = {o["id"]: o for o in areas.options(name) if o.get("list")}
        for option, value in (chosen.items() if isinstance(chosen, dict) else []):
            if option in lists:
                known = lists[option]
                pattern = list_item(known)
                items = value if isinstance(value, list) else []
                kept = [v for v in items if isinstance(v, str) and pattern.fullmatch(v)]
                ok = isinstance(value, list) and len(kept) == len(value)
                if known.get("hides"):
                    # A list that hides keeps what can be read, and as an entry lost would show what it hid, the
                    # area's Read is closed until the list is fixed
                    own_options.setdefault(name, {})[option] = kept
                    if not ok:
                        own.setdefault(name, {})["read"] = "no"
                        held.add(f"{name}.read")
                else:
                    # A list that lets more through is empty when it can't be read
                    own_options.setdefault(name, {})[option] = value if ok else []
                if not ok:
                    bad.append(f"{name}.{option}")
            elif isinstance(value, bool):
                own_options.setdefault(name, {})[option] = value
            else:
                own_options.setdefault(name, {})[option] = False   # off: an option only ever allows more
                bad.append(f"{name}.{option}")
        if not isinstance(chosen, dict):
            own_options[name] = {o["id"]: [] if o.get("list") else False for o in areas.options(name)}
            if any(o.get("hides") for o in areas.options(name)):
                own.setdefault(name, {})["read"] = "no"
                held.add(f"{name}.read")
            bad.append(name)
    problem = f"{path}: unknown value for {', '.join(bad)}: No" if bad else None
    granted = {}
    rows = data.get("granted", {})
    for name, rights in (rows.items() if isinstance(rows, dict) else []):
        kept = [r for r in rights if r in RIGHTS] if isinstance(rights, list) else []
        if kept:   # only a note for the window: one that can't be read is left out, opening nothing
            granted[name] = kept
    rules = Access(level, own, problem, own_options, granted, bindings(data.get("bound")))
    rules.held = held
    return rules


def bindings(rows):
    """The file's `bound`, only what has its shape: an entry left out allows nothing until it is ticked again."""
    def table(value):
        return value if isinstance(value, dict) else {}
    return {area: {option: {i: v for i, v in table(entries).items() if isinstance(v, str)}
                   for option, entries in table(options).items()} for area, options in table(rows).items()}


def save(data, path=None):
    """Atomic (a temporary file renamed over it): the server may read it at any moment"""
    path = Path(FILE if path is None else path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".claude-access.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def write(now, path=None):
    """The file from an Access, as version 2 with only what differs from the level. A broken or missing file starts
    from its level (Strict, Normal), not from nothing."""
    data = {"version": VERSION, "level": now.level}
    own = {}
    for area, rights in sorted(now.own.items()):
        kept = {r: v for r, v in rights.items() if v != now.preset(area, r)}
        if kept:
            own[area] = {r: kept[r] for r in RIGHTS if r in kept}
    if own:
        data["areas"] = own
    options = {}
    for area, chosen in sorted(now.own_options.items()):
        kept = {o: v for o, v in sorted(chosen.items()) if v != option_default(now.level, area, o)}
        if kept:
            options[area] = kept
    if options:
        data["options"] = options
    ids = {area: {o: {i: v for i, v in now.bound_to.get(area, {}).get(o, {}).items() if i in items}
                  for o, items in chosen.items() if o in now.bound_to.get(area, {})} for area, chosen in options.items()}
    ids = {area: rows for area, rows in ids.items() if any(rows.values())}
    if ids:
        data["bound"] = ids
    granted = {a: [r for r in RIGHTS if r in rs and now.value(a, r) != "no"]
               for a, rs in sorted(now.granted.items())}
    granted = {a: rs for a, rs in granted.items() if rs}
    if granted:
        data["granted"] = granted
    save(data, path)


def keep_broken(path):
    """A copy of a file that couldn't be read as written, beside it, before a change replaces it: the path, or None."""
    copy = path.with_name(path.name + BROKEN_COPY)
    if copy.exists():   # an earlier one is what the user wrote before: kept too
        copy = copy.with_name(f"{copy.name}-{time.strftime('%Y%m%d-%H%M%S')}")
    try:
        shutil.copy2(path, copy)
    except FileNotFoundError:
        return None
    return copy


def change(edit, path=FILE):
    """Read, edit and write the file as one step: no other writer's change between the read and the write is lost
    (filelock, #4734). A file that couldn't be read as written (broken, a newer version, a value unknown) is copied
    to .broken first, as the change writes over it what was read of it. edit(Access) gives the Access to write.
    Returns the copy's path when one was made."""
    path = Path(path)
    with filelock.held(path):
        now = load(path)
        kept = keep_broken(path) if now.problem else None
        write(edit(now), path)
    return kept


def set_level(level, path=FILE):
    if level not in LEVELS:
        raise ValueError(f"unknown level {level!r}: {', '.join(LEVELS)}")

    def edit(now):
        # A list that hides (Mail's blocked senders, the apps whose notifications Claude doesn't see) stays as the
        # user made it, with what the new level hides besides: going back to the level's would show Claude what they
        # hid (#4736)
        hidden, closed = {}, {}
        unread = set(re.findall(r"[\w-]+(?:\.[\w-]+)?", now.problem.split(": unknown value for ", 1)[-1])) \
            if now.problem and ": unknown value for " in now.problem else set()
        for area, chosen in now.own_options.items():
            for o in areas.options(area):
                if o.get("hides") and isinstance(chosen.get(o["id"]), list):
                    own = chosen[o["id"]]
                    hidden.setdefault(area, {})[o["id"]] = own + [
                        i for i in option_default(level, area, o["id"]) if i.lower() not in {x.lower() for x in own}]
                    # A list that couldn't be read whole keeps the area's Read closed, as load closed it: what its
                    # lost entries hid stays hidden
                    if {area, f"{area}.{o['id']}"} & unread:
                        closed[area] = {"read": "no"}
        return Access(level, own=closed, own_options=hidden)
    return change(edit, path)


def set_value(area, right, value, path=FILE):
    if not AREA_ID.fullmatch(area):
        raise ValueError(f"not an area: {area!r}")
    if right not in RIGHTS:
        raise ValueError(f"unknown right {right!r}: {', '.join(RIGHTS)}")
    if value not in VALUES:
        raise ValueError(f"unknown value {value!r}: {', '.join(VALUES)}")
    if value not in areas.choices(area, right):
        raise ValueError(f"{area} {right} is {' or '.join(areas.choices(area, right))}: Claude Code can't ask about "
                         "its own tools in the background")

    def edit(now):
        # An Ask where the level's Allow shows as Ask (every tool asks anyway) is kept as the user's: a tool that
        # doesn't ask, added to the right later, then asks too. summary() doesn't count it, as it has no dot (#4734)
        now.own.setdefault(area, {})[right] = value
        forget_grant(now, area, right)   # the user's own choice now
        return now
    return change(edit, path)


def forget_grant(now, area, right):
    rights = [r for r in now.granted.get(area, []) if r != right]
    if rights:
        now.granted[area] = rights
    else:
        now.granted.pop(area, None)


def grant(area, right, path=FILE):
    """Always on Claude's card (grants.py, #5554): a right at No becomes Allow (Ask where it can't be Allow), marked
    as the card's so Settings' Access page can tell the user, who takes it back there."""
    if right not in RIGHTS:
        raise ValueError(f"unknown right {right!r}: {', '.join(RIGHTS)}")
    value = "allow" if "allow" in areas.choices(area, right) else "ask"

    def edit(now):
        if now.value(area, right) == "no" and f"{area}.{right}" not in now.held:
            now.own.setdefault(area, {})[right] = value
            now.granted.setdefault(area, [])
            if right not in now.granted[area]:
                now.granted[area].append(right)
        return now
    return change(edit, path)


def set_option(area, option, value, item=None, path=FILE):
    """One of an area's own choices on or off; a list's item added or removed (any case, so kitty and Kitty are one)."""
    known = {o["id"]: o for o in areas.options(area)}
    if option not in known:
        raise ValueError(f"{area} has no option {option!r}" + (f": {', '.join(known)}" if known else ""))
    if known[option].get("list"):
        if value not in ("add", "remove") or item is None:
            raise ValueError(f"{area} {option} is a list: add VALUE, remove VALUE")
        item = item.strip()
        if not list_item(known[option]).fullmatch(item):
            raise ValueError(f"not {known[option].get('item_words', 'an entry')}: {item!r}")

        kind, made = known[option].get("bound"), None
        if kind and value == "add" and (made := bound.identity(kind, item)) is None:
            raise ValueError(f"there's no folder {item} in {bound.ROOTS[kind]()} (a link isn't one)")

        def edit(now):
            # Folders are told apart by case, as the disk does: Work and work are two
            kept = [v for v in now.option(area, option) if (v != item if kind else v.lower() != item.lower())]
            if kind:
                ids = now.bound_to.setdefault(area, {}).setdefault(option, {})
                ids.pop(item, None)
                if made:
                    ids[item] = made
            now.own_options.setdefault(area, {})[option] = kept + ([item] if value == "add" else [])
            return now
    else:
        if value not in ("on", "off") or item is not None:
            raise ValueError(f"unknown value {value!r}: on, off")

        def edit(now):
            now.own_options.setdefault(area, {})[option] = value == "on"
            return now
    return change(edit, path)


def installed_tools():
    """The tools of the core and the installed plugins (registry.py knows them); none if it can't say."""
    try:
        from registry import Registry
        return list(Registry().load()[0].values())
    except Exception:  # the window still shows the levels without them
        return []


# The commands that change the file, by word and length
WRITES = {("level", 2): set_level, ("set", 4): set_value, ("option", 4): set_option, ("option", 5): set_option}


def main(argv):
    usage = ("usage: access.py [level strict|normal|open | set AREA read|modify|delete allow|ask|no | "
             "value AREA read|modify|delete | free AREA | option AREA OPTION on|off | option AREA LIST add|remove VALUE | "
             "allowed | forget TOOL [KEY]]")
    try:
        if not argv:
            json.dump(load().summary(installed_tools()), sys.stdout, ensure_ascii=False, indent=2)
            print()
        elif (argv[0], len(argv)) in WRITES:
            kept = WRITES[argv[0], len(argv)](*argv[1:])
            if kept:   # on stderr, so Settings' Access page shows it too (Store.qml)
                print(f"access: the file couldn't be read as written; it is kept as {kept}", file=sys.stderr)
        elif argv[0] == "value" and len(argv) == 3 and argv[2] in RIGHTS:
            print(load().value(*argv[1:]))
        elif argv[0] == "free" and len(argv) == 2:
            print(json.dumps(load().free(argv[1]), ensure_ascii=False))
        elif argv[0] == "allowed" and len(argv) == 1:
            print("\n".join(allowed.lines()) or "Nothing allowed for good: every first-time call asks.")
        elif argv[0] == "forget" and len(argv) in (2, 3):
            gone = allowed.forget(*argv[1:])
            print(f"Forgot {gone}: the card asks again." if gone else "Nothing to forget.")
        else:
            print(usage, file=sys.stderr)
            return 2
    except (ValueError, OSError) as e:
        print(f"access: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
