#!/usr/bin/env python3
"""The tools of Nightdrive's MCP server: the core's (config/mcp/tools/*.json) and those of the plugins that are
installed and on (plugins/<id>/mcp.json), filtered by the user's Access (access.py). The format is plugins/README.md ›
Tools for Claude: mcp.json.

This is server.py's tool provider: list() and call(name, arguments). The files are read again on each call, so a
plugin turned on or off, or an Access change, applies without restarting the server. A file or tool that breaks the
format is left out with a line in the log; `python3 registry.py` shows what is listed, what is hidden and why.

Each tool belongs to one right of its area (Tool.right: read, modify or delete; #1831), and Access gives that right
Allow, Ask or No. No hides the tool; Ask, and an act tool always, runs it only once the user allows the call on the card.
A change Access allows asks too once its area has had many in a minute, and a call the user just refused isn't shown
to them again at once (pace.py, #1882).
So does a call whose `asks_if` command says yes though Access allows the tool (asks): one that reaches further than
its right says, sound to a speaker on the network or an event into a calendar others see (#1887). One that prints
`first KEY` asks only until the user allows a call for KEY once (an event into a calendar Claude hasn't added to yet,
#1929): allowed.py remembers it, and a refusal or a timeout remembers nothing. An act tool may have one too, which only
`first KEY` lets past the card, and only while Access allows its right (open_address: once per site, #1981).
A read tool with `asks_once` asks once for all that its command names the same: Mail's own Claude reads for one message
of the user's on one Allow, and the next message asks again (reads, #5133). `needs` names another right of its area
without which a tool isn't there (Mail's proposals to archive, where Modify is No).
An area's own choices (access.Access.options, #1830) go to the tool too (Tool.keep): what one that is off takes away
isn't in its schema, and its command gets them all to keep to, and another area's too when its mcp.json names that
area in `options_from` (the latest notifications keep to Mail's blocked list: a notification would tell what it hides).
A call that stays inside the folders the user lets the area's tools use freely (Notes' folders, #6069) runs whatever
the area's right says, No too: the tool's `within` says where it reaches (free_folders.py).
What a read tool gives passes through mask.py on its way to Claude (#1789): the fields its mcp.json names in `mask`,
unless its area's choice `secrets` is on.

The steps of phase 3 slot in as modules beside this one, found by name:
    confirm.ask(tool, arguments) -> bool     the card that allows a call (MCP 5, #1766). Without it, what asks is
                                             refused: nothing runs unasked that the user wanted to be asked about
    undo.before(tool, arguments) -> dict     the state a change tool's call will change, read first (MCP 6, #1767)
    undo.offer(tool, arguments, result, state)  the log entry and the notification that undo the call
"""

import importlib
import json
import os
import re
import sys
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import access  # noqa: E402  (after the path above)
import allowed  # noqa: E402
import free_folders  # noqa: E402
import grants  # noqa: E402
import hub_profile  # noqa: E402
import mask  # noqa: E402
import pace  # noqa: E402
import run  # noqa: E402
from run import ToolError  # noqa: E402,F401  (server.py takes both errors from here)

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CORE = HERE / "tools"
# id<TAB>folder of each plugin that is installed and on, written by `nightdrive plugins installed` (plugin-parts). In
# ~/.local/state, not ~/.cache (#1950): what it lists gives the server its tools
ACTIVE = Path.home() / ".local/state/nightdrive/plugins.d/active"
# Where an external plugin's folder is (`nightdrive plugins add`): the only place a listed folder outside this checkout
# may be, so a line written there by something else can't bring in the tools of a folder anywhere else
EXTERNAL = Path.home() / ".local/share/nightdrive/plugins"

NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
ENV = re.compile(r"NIGHTDRIVE_[A-Z0-9_]{1,60}")   # a tool's `env`: only Nightdrive's own variables
ONLY = "NIGHTDRIVE_MCP_ONLY"                     # only(): the names of the tools, with commas between
CLASSES = ("read", "change", "act")
HINTS = {  # MCP's annotations, from the class: what Claude Code shows and decides by
    "read": {"readOnlyHint": True, "destructiveHint": False},
    "change": {"readOnlyHint": False, "destructiveHint": False},
    "act": {"readOnlyHint": False, "destructiveHint": True},
}


class UnknownTool(Exception):
    """No tool by that name, or not one the user's Access lets Claude see."""


class Tool:
    def __init__(self, spec, folder, source):
        self.spec = spec          # the definition as its file has it
        self.name = spec["name"]
        self.cls = spec["class"]
        self.area = spec["area"]
        # The right of its area it needs: a read is Read, what removes something Delete, every other change Modify
        self.right = "delete" if spec.get("deletes") else "read" if self.cls == "read" else "modify"
        self.dir = folder         # where its command runs: the plugin's folder, config/mcp for the core's
        self.source = source      # the file, for the log
        self.options = {}         # its area's own choices as Access has them now: {id: on}
        self.free = []            # the folders of its area it uses without asking, when its right asks or says No
        self.inside = None        # for a call let through as inside them: the folders its command keeps to
        self.options_from = {}    # the choices of the other areas it names in options_from: {area: {id: on}}

    def keep(self, options):
        """Its area's own choices: its command gets them (run.environment), and the values that one that is off takes
        away (its mcp.json `options`) go from its schema, so Claude isn't offered them and run.check refuses them.
        The spec is this load's own copy, read from its file a moment ago."""
        self.options = options
        for option, props in self.spec.get("options", {}).items():
            if options.get(option):
                continue
            for prop, values in props.items():
                schema = self.spec["inputSchema"]["properties"][prop]
                schema["enum"] = [v for v in schema["enum"] if v not in values]

    def listing(self):
        """The tool as tools/list shows it."""
        out = {"name": self.name}
        if self.spec.get("title"):
            out["title"] = self.spec["title"]
        out["description"] = self.spec["description"]
        if self.free:
            out["description"] += (" A call that stays inside these folders and those in them runs without asking the "
                                   f"user: {free_folders.names(self.free)}.")
        out["inputSchema"] = run.limited(self.spec["inputSchema"])
        out["annotations"] = {**self.spec.get("annotations", {}), **HINTS[self.cls]}
        return out


def is_template(value, nested=False):
    """A command template: a non-empty list of strings, and lists of strings one level down (the optional groups)."""
    return isinstance(value, list) and bool(value) and all(
        isinstance(v, str) or (not nested and is_template(v, nested=True)) for v in value)


LIMITS = ("minLength", "maxLength", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "minItems", "maxItems")


def limits_problem(prop):
    """What is wrong with the limits run.check keeps an argument to: numbers, and a pattern Python can compile."""
    if not isinstance(prop, dict):
        return None
    for key in LIMITS:
        if key in prop and (isinstance(prop[key], bool) or not isinstance(prop[key], (int, float))):
            return f"{key} must be a number"
    if "pattern" in prop:
        try:
            re.compile(prop["pattern"])
        except (re.error, TypeError):
            return "pattern must be a regular expression"
    return None


def problem(spec, plugin, external=False):
    """What is wrong with one tool's definition, in a few words; None when nothing is. external: a plugin from outside
    this repository, whose tools stay in its own area."""
    if not isinstance(spec, dict):
        return "a tool that isn't an object"
    name = spec.get("name")
    if not isinstance(name, str) or not NAME.match(name):
        return f"name {name!r}: a-z, 0-9 and _, at most 64, starting with a letter"
    prefix = plugin.replace("-", "_") + "_" if plugin else ""
    if not name.startswith(prefix):
        return f"{name}: a plugin's tool names start with its id ({prefix}…)"
    if not isinstance(spec.get("description"), str) or not spec["description"].strip():
        return f"{name}: no description"
    schema = spec.get("inputSchema")
    if not isinstance(schema, dict) or schema.get("type") != "object" or not isinstance(schema.get("properties", {}), dict):
        return f"{name}: inputSchema must be an object schema"
    for prop, sub in schema.get("properties", {}).items():
        wrong = limits_problem(sub) or limits_problem(sub.get("items") if isinstance(sub, dict) else None)
        if wrong:
            return f"{name}: {prop}: {wrong}"
    if not is_template(spec.get("command")):
        return f"{name}: command must be a list of strings (and lists of them)"
    if spec.get("class") not in CLASSES:
        return f"{name}: class must be read, change or act"
    area = spec.get("area")
    # A string first: a list or object as the area raised TypeError in `in` and took every tool down (#4731)
    if not isinstance(area, str) or area not in access.AREAS and area != plugin:
        return f"{name}: unknown area {area!r} (Access's rows, or the plugin's id)"
    # Not Nightdrive's own row (read even on Strict) nor Mail's: Access would show its tools there, under rules the
    # user set for another's (#1865). Its own id only, and not one that is a row of Access already
    if external and (area != plugin or area in access.AREAS):
        return f"{name}: a plugin from outside Nightdrive keeps its tools in its own area ({plugin!r})"
    options = spec.get("options", {})
    if not isinstance(options, dict):
        return f"{name}: options must be an object"
    known = [o["id"] for o in access.areas.options(area) if not o.get("list")]   # a list takes no values away
    for option, props in options.items():
        if option not in known:
            return f"{name}: its area has no on-or-off option {option!r}" + (f" ({', '.join(known)})" if known else "")
        if not isinstance(props, dict) or not all(
                isinstance(v, list) and isinstance(schema.get("properties", {}).get(p), dict)
                and isinstance(schema["properties"][p].get("enum"), list) for p, v in props.items()):
            return f"{name}: options.{option} must give, per argument with an enum, the values it takes away"
    if "within" in spec and (not is_template(spec["within"]) or run.placeholders(spec["within"]) or spec["class"] == "act"
                             or not any(o.get("free") for o in access.areas.options(area))):
        return f"{name}: within is a list of strings with no argument in it, for a read or change in an area with folders to use freely"
    others = spec.get("options_from", [])
    if not isinstance(others, list) or not all(isinstance(a, str) and access.areas.options(a) for a in others):
        return f"{name}: options_from must list areas that have choices of their own"
    if "mask_by" in spec and (spec["mask_by"] not in others or not any(
            o["id"] == "secrets" for o in access.areas.options(spec["mask_by"]))):
        return f"{name}: mask_by must be an area in its options_from that has the choice secrets"
    if "card" in spec and not is_template(spec["card"]):
        return f"{name}: card must be a list of strings (and lists of them)"
    unknown = run.placeholders(spec.get("card") or []) - set(schema.get("properties", {}))
    if unknown:
        return f"{name}: {', '.join(sorted(unknown))} in its card isn't in inputSchema"
    if "asks_if" in spec and (spec["class"] == "read" or not is_template(spec["asks_if"])):
        return f"{name}: asks_if is a change or act tool's, a list of strings (and lists of them)"
    if "asks_once" in spec and (spec["class"] != "read" or not is_template(spec["asks_once"])
                                or run.placeholders(spec["asks_once"])):
        return f"{name}: asks_once is a read tool's, a list of strings with no argument in it"
    if spec.get("needs", "modify") not in ("read", "modify", "delete"):
        return f"{name}: needs must be read, modify or delete"
    if not isinstance(spec.get("first_note", ""), str) or "first_note" in spec and "asks_if" not in spec:
        return f"{name}: first_note is a string, for a tool with asks_if"
    unknown = run.placeholders(spec.get("asks_if") or []) - set(schema.get("properties", {}))
    if unknown:
        return f"{name}: {', '.join(sorted(unknown))} in its asks_if isn't in inputSchema"
    if not isinstance(spec.get("deletes", False), bool):
        return f"{name}: deletes must be true or false"
    if spec.get("deletes") and spec["class"] == "read":
        return f"{name}: a read tool can't delete"
    stdin = spec.get("stdin")
    if stdin is not None and not isinstance(stdin, str):
        return f"{name}: stdin must be \"json\" or a string"
    unknown = run.placeholders(spec["command"]) | (run.placeholders(stdin) if stdin and stdin != "json" else set())
    unknown -= set(schema.get("properties", {}))
    if unknown:
        return f"{name}: {', '.join(sorted(unknown))} in its command isn't in inputSchema"
    if spec["class"] == "change" and not is_template(spec.get("undo")):
        return f"{name}: a change tool needs undo (the command that undoes it); one that can't be undone is act"
    given = spec.get("undo_stdin")
    if given is not None and (spec["class"] != "change" or not isinstance(given, str) or not run.placeholders(given)):
        return f"{name}: undo_stdin is a change tool's, a string with a {{name}} in it (\"{{step}}\")"
    if not isinstance(spec.get("in_rules", True), bool):
        return f"{name}: in_rules must be true or false"
    if not isinstance(spec.get("stops_on_cancel", False), bool):
        return f"{name}: stops_on_cancel must be true or false"
    if not isinstance(spec.get("undo_asks", False), bool):
        return f"{name}: undo_asks must be true or false"
    if "before" in spec and not is_template(spec["before"]):
        return f"{name}: before must be a list of strings (and lists of them)"
    unknown = run.placeholders(spec.get("before") or []) - set(schema.get("properties", {}))
    if unknown:
        return f"{name}: {', '.join(sorted(unknown))} in its before isn't in inputSchema"
    if not isinstance(spec.get("notice", ""), str):
        return f"{name}: notice must be a string"
    many = spec.get("notice_many")
    if many is not None and (spec["class"] != "change" or not isinstance(many, str)
                             or run.placeholders(many) != {"count"}):
        return f"{name}: notice_many is a change tool's line for several of its changes, with {{count}} and no other name"
    if not isinstance(spec.get("notify", True), bool) or "notify" in spec and spec["class"] != "change":
        return f"{name}: notify is a change tool's, true or false"
    paths = spec.get("mask", [])
    if not isinstance(paths, list) or not all(isinstance(p, str) and p.strip(".") for p in paths):
        return f"{name}: mask must be a list of fields of its output (\"messages.text\")"
    reply = spec.get("reply", [])
    if not isinstance(reply, list) or not all(isinstance(f, str) and f for f in reply):
        return f"{name}: reply must be a list of fields of its output (\"id\", \"title\")"
    if not isinstance(spec.get("image", ""), str):
        return f"{name}: image must be the name of a field in its output"
    if "env" in spec and not (isinstance(spec["env"], str) and ENV.fullmatch(spec["env"])):
        return f"{name}: env must name one NIGHTDRIVE_… variable"
    timeout = spec.get("timeout", run.TIMEOUT)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout <= run.TIMEOUT_MAX:
        return f"{name}: timeout must be 1–{run.TIMEOUT_MAX} seconds"
    if not isinstance(spec.get("annotations", {}), dict):
        return f"{name}: annotations must be an object"
    return None


def only():
    """The tools this server is for alone, named by whoever started it (an app's own conversation: Home's has those of
    its pages, plugins/tasks/lib/only_tools.py, #5070), or None for all. Set and empty is none, not all. It only takes
    away: what Access hides or asks about stays so."""
    given = os.environ.get(ONLY)
    return None if given is None else {n.strip() for n in given.split(",")}


def here(tool):
    """Whether a tool is this server's: one with `env` only where that variable is set (ask_attachment on Ask
    Claude's server, which names the conversation's attachments with it; #4439), no other session's; and one of only's."""
    if only() is not None and tool.name not in only():
        return False
    return not tool.spec.get("env") or bool(os.environ.get(tool.spec["env"]))


def read_file(path, folder, plugin):
    """One file's tools, and the problems of those it left out."""
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        return [], [f"{path}: can't be read ({e})"]
    if not isinstance(data, dict) or not isinstance(data.get("tools"), list):
        return [], [f"{path}: must be an object with a list \"tools\""]
    tools, problems = [], []
    external = plugin is not None and Path(folder).resolve().parent != REPO / "plugins"
    for spec in data["tools"]:
        # Whatever a broken definition trips in the checks leaves that tool out with a line, never tools/list and
        # every call with it (#4731)
        try:
            why = problem(spec, plugin, external=external)
            tool = None if why else Tool(spec, folder, path)
        except Exception as e:   # noqa: BLE001
            why = f"can't be checked ({type(e).__name__}: {e})"
        if why:
            problems.append(f"{path}: {why}: left out")
        else:
            tools.append(tool)
    return tools, problems


def plugin_folders(active=ACTIVE, external=EXTERNAL):
    """(id, folder) of each plugin that is installed and on. This checkout's folder when it has the plugin, so a
    worktree's server reads the worktree's mcp.json; else the one listed when it is the external plugin's own,
    external/<id>. A line that names any other folder, or an id that isn't a folder's name, is left out."""
    try:
        lines = Path(active).read_text().splitlines()
    except OSError:
        return []  # plugins installed hasn't run: no plugins yet
    out = []
    for line in lines:
        pid, _, listed = line.partition("\t")
        if not pid or "/" in pid or pid.startswith("."):
            continue
        own = REPO / "plugins" / pid
        if own.is_dir():
            out.append((pid, own))
        elif listed and Path(listed) == Path(external) / pid:
            out.append((pid, Path(listed)))
    return out


def all_tools(core=CORE, active=ACTIVE):
    """All the tools by name, the core's first (a plugin can't take a core tool's name), and the problems. Also
    claude_rules.py's: which commands Access keeps back."""
    sources = [(p, HERE, None) for p in sorted(Path(core).glob("*.json"))]
    sources += [(d / "mcp.json", d, pid) for pid, d in plugin_folders(active) if (d / "mcp.json").is_file()]
    tools, problems = {}, []
    for path, folder, plugin in sources:
        found, wrong = read_file(path, folder, plugin)
        problems += wrong
        for tool in found:
            if tool.name in tools:
                problems.append(f"{path}: {tool.name} is {tools[tool.name].source}'s already: left out")
            else:
                tools[tool.name] = tool
    return tools, problems


def optional(module):
    """A phase 3 module (confirm, undo) if it is there yet; an error inside one isn't hidden."""
    try:
        return importlib.import_module(module)
    except ModuleNotFoundError as e:
        if e.name != module:
            raise
        return None


def asks(tool, arguments):
    """Whether a call asks on the card though Access allows its tool, by its asks_if command: (ask, key). yes asks,
    no doesn't (an act tool's asks all the same: it has consequences); `first KEY` asks until the user has allowed this
    tool for KEY once, and key is what to remember when they allow this call (None otherwise). One that fails, or says
    anything else, stops the call before anything runs, with its message."""
    out, err, status = run.execute(tool, run.expand(tool.spec["asks_if"], arguments), None, run.timeout_of(tool))
    if status != 0:
        why = (err.strip() or out.strip() or f"exit status {status}")[-run.MESSAGE_MAX:]
        raise ToolError(f"{tool.name} wasn't run: {why}")
    said = out.strip()
    if said in ("yes", "no"):
        return said == "yes" or tool.cls == "act", None
    word, _, key = said.partition(" ")
    if word != "first" or not allowed.KEY.fullmatch(key):
        raise ToolError(f"{tool.name} wasn't run: its asks_if command didn't say yes, no or first KEY.")
    if allowed.has(tool.name, key):
        return False, None
    return True, key


def once_key(tool):
    """What one answer on the card covers, by the tool's asks_once command: one line, "" for this call alone. One that
    fails stops the call, as the user's answer mustn't be taken for something else."""
    out, err, status = run.execute(tool, run.expand(tool.spec["asks_once"], {}), None, run.timeout_of(tool))
    key = out.strip()
    if status != 0 or "\n" in key:
        raise ToolError(f"{tool.name} wasn't run: {(err.strip() or key or f'exit status {status}')[-run.MESSAGE_MAX:]}")
    return key


@contextmanager
def first_time(tool, key):
    """The card says that allowing this call allows the next ones for key too (the user must know what Allow does):
    the tool's first_note, with {key} in it, else a general line; the tool's own note is back after."""
    if key is None:
        yield
        return
    note = tool.spec.get("card_note")
    said = tool.spec.get("first_note") or "Once you allow it, Claude does this for {key} without asking from now on."
    said = said.replace("{key}", key)
    tool.spec["card_note"] = f"{note} {said}" if note else said
    try:
        yield
    finally:
        if note is None:
            tool.spec.pop("card_note", None)
        else:
            tool.spec["card_note"] = note


def allowed_once(tool, key):
    """The user allowed a first-time call: the next ones for key run without the card. A file that can't be written
    only means the card again next time, so the call goes on."""
    if key is not None:
        try:
            allowed.remember(tool.name, key)
        except (OSError, ValueError) as e:
            print(f"nightdrive mcp: {tool.name}: couldn't remember {key!r}: {e}", file=sys.stderr, flush=True)


class Registry:
    def __init__(self, core=CORE, active=ACTIVE, access_file=access.FILE, log=None):
        self.core, self.active, self.access_file = Path(core), Path(active), access_file
        self.log = log or (lambda text: print(f"nightdrive mcp: {text}", file=sys.stderr, flush=True))
        self.logged = set()   # problems already in the log: it's read on every call
        # On the Hub (hub.py) no one answers a card: what would ask is refused there with why
        self.confirm = hub_profile.NoCard if hub_profile.active() else optional("confirm")
        self.undo = optional("undo")
        self.pace = pace.Pace()   # how much Claude changed unasked, and what the user refused on the card (#1882)
        self.answered = {}    # area → (asks_once's key, whether the user allowed it): the last one asked about
        self.rules = None     # the Access that visible() last read: call() decides by the same one it listed by
        # What the user allowed on access_request's card for this session or one call (grants.py, #5554): the rights
        # visible() opened by them, {"area.right": "once" | "session"}, and what is still off, {area: [rights]}
        self.grants = grants.Grants()
        self.opened, self.off = {}, {}

    def load(self):
        if hub_profile.active():   # the Hub's fixed list, whatever plugins this home has on (#4420)
            return hub_profile.load()
        return all_tools(self.core, self.active)

    def visible(self):
        """The tools the user's Access lets Claude see, by name."""
        tools, problems = self.load()
        rules = access.load(self.access_file)
        for text in problems + ([rules.problem] if rules.problem else []):
            if text not in self.logged:
                self.logged.add(text)
                self.log(text)
        self.opened = {} if hub_profile.active() else grants.widen(rules, self.grants.now())
        self.off = grants.off(tools, rules, here)
        self.rules = rules
        for t in tools.values():
            if t.spec.get("within") and rules.value(t.area, t.right) != "allow":
                t.free = rules.free(t.area)
        # One at No is there all the same for the folders it uses freely: call() refuses what isn't inside them
        shown = {n: t for n, t in tools.items() if (t.free or rules.decide(t.cls, t.area, t.right) != "no") and here(t)
                 and ("needs" not in t.spec or rules.value(t.area, t.spec["needs"]) != "no")}
        for t in shown.values():
            t.keep(rules.options(t.area))
            t.options_from = {a: rules.options(a) for a in t.spec.get("options_from", [])}
        return shown

    def list(self):
        shown = [t.listing() for t in self.visible().values()]
        # access_request only while something it could ask for is off (grants.py)
        return shown + ([grants.listing(self.off)] if self.off else [])

    def off_line(self):
        """The instructions' line on what Access has at No (grants.py), "" when nothing is."""
        self.visible()
        return grants.off_line(self.off, {a: self.rules.free(a) for a in self.off})

    def call(self, name, arguments):
        if name == grants.NAME:   # also unlisted: on the Hub, or what was off then, it answers why
            return grants.request(self, arguments, self.confirm, here)
        tool = self.visible().get(name)
        if tool is None:
            raise UnknownTool(name)
        run.check(tool, arguments)
        argv, stdin = run.prepare(tool, arguments)   # a value its command refuses (#1930) is refused before a card asks about it
        once = self.opened.get(grants.key(tool.area, tool.right)) == "once"
        decision, tool.inside, enters = free_folders.weigh(tool, self.rules, tool.right, argv, stdin, always=once)
        if decision == "no":
            raise ToolError(f"{name} wasn't run: " + (enters or f"it reaches outside {free_folders.names(tool.free)}, the "
                            "only folders the user lets you use there.") + f" Access has the rest of "
                            f"{access.areas.name(tool.area)} at No; {grants.NAME} asks the user for it.")
        if enters:
            tool.spec["card_note"] = " ".join(filter(None, [tool.spec.get("card_note"), enters]))
        if once and not tool.inside:
            # This call is the one the user allowed: whatever comes of it, the right is off again after
            self.grants.use_once(tool.area, tool.right)
        tool.said = None   # what a card said is this call's alone (confirm.facts sets it)
        first = None
        # Only while Access allows the right: an act tool's decision is ask then too, and its asks_if may let a call
        # the user allowed once for its key past the card (#1981); Ask in Access asks every time
        if tool.spec.get("asks_if") and self.rules.value(tool.area, tool.right) == "allow":
            ask, first = asks(tool, arguments)
            decision = "ask" if ask else "allow"
        paced, once = self.pace.due(tool, decision), ""
        if decision == "ask" and tool.spec.get("asks_once"):
            once = once_key(tool)
            asked, allowed_it = self.answered.get(tool.area, ("", False))
            if once and asked == once:
                if not allowed_it:
                    raise ToolError(f"{name} wasn't run: the user didn't allow reading for this message. Don't try it "
                                    "another way; answer with what you know, or say that you couldn't read.")
                decision = "allow"
        if decision == "ask" or paced:
            if self.confirm is None:
                raise ToolError(f"{name} wasn't run: the user's Access asks before it, and this version doesn't "
                                "have Nightdrive's confirmation card.")
            self.pace.check(tool, arguments)
            with self.pace.noted(tool, paced), first_time(tool, first):
                ok = self.confirm.ask(tool, arguments)
            if once:
                self.answered[tool.area] = (once, bool(ok))
            if not ok:
                self.pace.refused(tool, arguments)
                raise ToolError(f"The user didn't allow {name} on screen, so it wasn't run. Don't try it another way.")
            if ok == "rest" and paced:   # Allow all: only a card the pace showed offers it (#3224)
                self.pace.grant(tool)
            allowed_once(tool, first)
        self.pace.ran(tool)
        undoable = tool.cls == "change" and self.undo is not None
        state = self.undo.before(tool, arguments) if undoable else None  # ToolError: nothing is changed
        # By its own area's choice, or that of the area whose text it gives (notes_open: the note on show is Notes')
        whose = tool.options_from.get(tool.spec["mask_by"], {}) if "mask_by" in tool.spec else tool.options
        masked = tool.spec.get("mask") and not whose.get("secrets")
        try:
            answer = run.run(tool, arguments)
        except ToolError as e:
            # A failure's message is the command's stderr (or stdout), up to run.MESSAGE_MAX characters: a mail or a
            # note it quotes in it is the same text its output would be, so it is masked the same way (#1930)
            raise ToolError(mask.mask(str(e))) if masked else e
        if masked:
            answer = mask.answer(answer, tool.spec["mask"])
        if undoable:
            try:
                self.undo.offer(tool, arguments, answer, state)
            except Exception as e:  # the change is made: a notice that fails mustn't turn it into an error
                self.log(f"{name}: undo notice failed: {e!r}")
        # Only now: undo and the notice above read the whole output
        return run.finish(answer, tool.spec.get("reply"))


def main():
    """What the server would give now: `--json` the tools/list result, else a line per tool and the problems."""
    reg = Registry()
    if "--json" in sys.argv[1:]:
        json.dump({"tools": reg.list()}, sys.stdout, ensure_ascii=False, indent=2)
        print()
        return
    reg.log = lambda text: print(f"left out: {text}")
    shown = reg.visible()
    tools, _ = reg.load()
    rules = access.load(reg.access_file)
    for name, tool in tools.items():
        decision = rules.decide(tool.cls, tool.area, tool.right)
        state = {"allow": "listed", "ask": "listed, asks on screen"}.get(decision, "hidden (Access: No)")
        if not here(tool):
            state = f"hidden ({ONLY})" if only() is not None and name not in only() else f"hidden (no {tool.spec['env']})"
        source = Path(tool.source)
        source = source.relative_to(REPO) if REPO in source.parents else source
        print(f"{name:28} {tool.cls:7} {tool.area:15} {tool.right:7} {state:24} {source}")
    if not tools:
        print("No tools.")


if __name__ == "__main__":
    main()
