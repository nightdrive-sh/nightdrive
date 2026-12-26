#!/usr/bin/env python3
"""Claude asks for what Access keeps from it (#5554). A right the user set to No in Settings › Claude › Access hides
its tools, so they don't fill Claude's context; the server's instructions name what is off instead (off_line), and one
tool, access_request(area, right, why), asks the user on Nightdrive's card (confirm.py) with four answers:

    Allow once      the next call of a tool of that right runs (an act tool still shows its own card), then it is No
                    again: within ONCE_TTL seconds, or not at all
    This session    the right is allowed for this Claude session: Claude Code's session id
                    (CLAUDE_CODE_SESSION_ID, which it gives the server), so an Ask Claude conversation, whose every turn
                    is a server of its own, keeps it across turns, and a resumed one too until SESSION_DAYS unused;
                    without one, while this server runs
    Always          Access's right becomes Allow (Ask where it can't be Allow), marked as allowed on Claude's card so the
                    Access page shows it and the user can take it back (access.grant)
    Deny            nothing changes, and Claude is told not to try another way; the same request is refused without
                    a card for DENY_HOLD seconds

A grant opens the right as Allow would: the tools are listed (server.py tells the client, tools/list_changed), and a
read or change runs without the card, while an act tool (sending, devices) still asks on its own card, as it does under
Allow. Nothing here loosens what Ask asks about or what an area's own choices (Home Assistant's unlock) keep back.
On the Hub no one is at the screen to answer, so a request is refused there with why (hub_profile).

STATE holds the session grants and the pending once grants by session id, pruned after SESSION_DAYS without use.
"""

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import access  # noqa: E402  (after the path above)
import areas  # noqa: E402
import filelock  # noqa: E402
import hub_profile  # noqa: E402
from run import ToolError  # noqa: E402

NAME = "access_request"
STATE = Path.home() / ".local/state/nightdrive/claude-grants.json"
ONCE_TTL = 600         # seconds a once grant waits for its call
DENY_HOLD = 600        # seconds a Deny holds: the same request is refused without a card meanwhile
SESSION_DAYS = 7       # a session's grants are forgotten this long after their last use
WHY_MAX = 500
SESSION_ENV = "CLAUDE_CODE_SESSION_ID"

# What the card's answers mean, as Claude is told and the card's note says
ANSWERS = {True: "once", "session": "session", "always": "always"}


def session():
    """This Claude session's id, or None (then grants live in this server alone)."""
    sid = os.environ.get(SESSION_ENV, "").strip()
    return sid if sid and len(sid) <= 100 and "/" not in sid else None


def key(area, right):
    return f"{area}.{right}"


class Grants:
    """The session and once grants of this server's Claude session."""

    def __init__(self, state=None):
        self.state = Path(state) if state else None   # None: STATE when used (tests point it elsewhere)
        self.memory = {"session": {}, "once": {}, "denied": {}}   # without a session id

    def path(self):
        return self.state or STATE

    def read(self):
        try:
            data = json.loads(self.path().read_text())
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def mine(self, data):
        """This session's entry of the file's data, {"session": {key: at}, "once": {key: at}}, made when missing."""
        entry = data.setdefault(session(), {})
        for k in ("session", "once", "denied"):
            if not isinstance(entry.get(k), dict):
                entry[k] = {}
        return entry

    def edit(self, change):
        """change(entry) on this session's grants, written back as one step; in memory without a session id."""
        if session() is None:
            change(self.memory)
            return
        path = self.path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with filelock.held(path):
            data = self.read()
            change(self.mine(data))
            data[session()]["at"] = time.time()
            old = time.time() - SESSION_DAYS * 86400
            data = {s: e for s, e in data.items() if isinstance(e, dict) and e.get("at", 0) >= old}
            tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(data, indent=1))
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)

    def now(self):
        """{key: "session" | "once"} granted to this session now (a once grant past ONCE_TTL is gone)."""
        entry = self.memory if session() is None else self.mine(self.read())
        out = {k: "once" for k, at in entry["once"].items()
               if isinstance(at, (int, float)) and time.time() - at < ONCE_TTL}
        out.update({k: "session" for k in entry["session"]})
        return out

    def add(self, area, right, how):
        def change(entry):
            entry["session" if how == "session" else "once"][key(area, right)] = time.time()
        self.edit(change)

    def deny(self, area, right):
        self.edit(lambda entry: entry["denied"].__setitem__(key(area, right), time.time()))

    def denied(self, area, right):
        """Whether the user said no to this a moment ago (DENY_HOLD): the card isn't shown again for it."""
        entry = self.memory if session() is None else self.mine(self.read())
        at = entry["denied"].get(key(area, right))
        return isinstance(at, (int, float)) and time.time() - at < DENY_HOLD

    def use_once(self, area, right):
        """A once grant's call came: it is No again after it."""
        self.edit(lambda entry: entry["once"].pop(key(area, right), None))


def widen(rules, granted):
    """The Access with the granted rights that it has at No opened, as Allow would (Ask where the right can't be
    Allow): {key: how} of those it opened. A right Access already allows or asks about is left as it is."""
    opened = {}
    for k, how in granted.items():
        area, _, right = k.partition(".")
        if right in access.RIGHTS and rules.value(area, right) == "no" and k not in rules.held:
            choices = areas.choices(area, right)
            rules.own.setdefault(area, {})[right] = "allow" if "allow" in choices else "ask"
            opened[k] = how
    return opened


def needed(tool):
    """The rights a tool needs to be listed: its own, and its `needs` (Mail's proposals, read tools that need Modify)."""
    return {tool.right, tool.spec.get("needs", tool.right)}


def off(tools, rules, here):
    """{area: [rights]} Access has at No though tools of theirs are installed here, in Access's order. A right Access
    holds closed itself (a hiding list that can't be read whole closes Read: access.load) isn't the user's No, and
    isn't offered."""
    found = {}
    for t in tools.values():
        if not here(t):
            continue
        for r in needed(t):
            if rules.value(t.area, r) == "no" and key(t.area, r) not in rules.held:
                found.setdefault(t.area, set()).add(r)
    order = list(access.AREAS)
    return {a: [r for r in access.RIGHTS if r in found[a]]
            for a in sorted(found, key=lambda a: (order.index(a) if a in order else len(order), a))}


def off_line(found, free=None):
    """The instructions' line on what is off, short: Claude knows to ask rather than say it can't. free: the folders an
    area's tools use all the same, {area: [folders]} (free_folders.py)."""
    if not found:
        return ""
    listed = "; ".join(f"{a} ({areas.name(a)}): {', '.join(rs)}" for a, rs in found.items())
    but = "".join(f" Those of {areas.name(a)} are listed, but for these folders alone: {', '.join(fs)}."
                  for a, fs in (free or {}).items() if a in found and fs)
    return (f"Off in Access now, so their tools aren't listed: {listed}.{but} When the user asks for something only one of "
            f"these could do, call {NAME} with its area and right and why in a sentence in the user's language; don't "
            "say you can't. Don't ask for one just in case.")


def listing(found):
    """access_request as tools/list shows it: its area an enum of those that are off now."""
    names = sorted(found) or ["nightdrive"]
    return {
        "name": NAME,
        "title": "Ask for access",
        "description": (
            "Ask the user on screen to allow an area's right that Settings › Claude › Access has at No (the "
            "instructions name them). They choose once (your next call there), this session, or always (Access "
            "changes), or say no. Once allowed, the right's tools are listed and you can go on at once. Only for what "
            "the user asked for; a no is their answer."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "area": {"type": "string", "enum": names, "title": "Area"},
                "right": {"type": "string", "enum": list(access.RIGHTS), "title": "Right",
                          "description": "read: see it; modify: change it or act in it (send, devices); delete"},
                "why": {"type": "string", "maxLength": WHY_MAX, "title": "Why",
                        "description": "What you would do with it, in a sentence in the user's language"},
            },
            "required": ["area", "right", "why"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
    }


class Card:
    """What confirm.ask shows: shaped as a registry Tool, with `grant` for the card's four answers."""

    def __init__(self, area, right, tools, why):
        self.name, self.area, self.right, self.cls = NAME, area, right, "change"
        rname = {"read": "Read", "modify": "Modify", "delete": "Delete"}[right]
        self.spec = {
            "title": rname,   # the card's line under the heading: "Home Assistant · Modify"
            "inputSchema": {"type": "object", "properties": {
                "why": {"title": "Why"}, "can": {"title": "Claude then"}, "tools": {"title": "Tools"}}},
        }
        self.arguments = {"why": why, "can": f"Claude {areas.words(area, right) or rname.lower()}.",
                          "tools": [t.spec.get("title") or t.name for t in tools]}
        asks = any(t.cls == "act" for t in tools)
        self.grant = {
            "heading": f"Claude asks for access to {areas.name(area)}",
            "note": (f"Access has its {rname} at No. Once: for Claude's next call. This session: while this "
                     f"conversation with Claude goes on, resumed too (forgotten after a week unused). Always: Access's {rname} becomes Allow, as in Settings › Claude "
                     "› Access." + (" Sending and devices still ask on their own card." if asks else "")),
            "glyph": areas.glyph(area),
        }
        self.options = {}


def request(reg, arguments, confirm, here):
    """access_request's call: the card, then the grant. Its answer for Claude as tools/call's result. here: whether a
    tool is this server's (registry.here)."""
    area, right, why = arguments.get("area"), arguments.get("right"), arguments.get("why")
    if not isinstance(why, str) or not why.strip() or len(why) > WHY_MAX:
        raise ToolError(f"{NAME} needs why: a sentence, at most {WHY_MAX} characters.")
    if right not in access.RIGHTS:
        raise ToolError(f"{NAME}: right is read, modify or delete.")
    if hub_profile.active():
        raise ToolError("Nothing more can be allowed here: this is the Hub, answering while the user's computer is "
                        "off, and no one is at its screen to answer a card. Tell the user it is off in Settings › "
                        "Claude › Access on their computer, and that they can allow it there.")
    tools, _ = reg.load()
    rules = access.load(reg.access_file)
    mine = [t for t in tools.values() if t.area == area and right in needed(t) and here(t)]
    if not mine:
        raise ToolError(f"{NAME}: {area} has no tools for {right} here.")
    if key(area, right) in rules.held:
        raise ToolError(f"{areas.name(area)}'s {right} is closed because a list in Access that hides things from you "
                        "can't be read whole. Tell the user to fix it in Settings › Claude › Access; it can't be "
                        "allowed from here.")
    if key(area, right) in reg.grants.now() or rules.value(area, right) != "no":
        return text(f"{areas.name(area)}'s {right} is allowed already: its tools are listed. Go on.")
    if reg.grants.denied(area, right):
        raise ToolError(f"The user said no to {areas.name(area)}'s {right} a moment ago: it stays off. Don't ask "
                        "again; tell them it is off in Settings › Claude › Access.")
    if confirm is None:
        raise ToolError(f"{NAME}: this version doesn't have Nightdrive's confirmation card.")
    card = Card(area, right, mine, why.strip())
    said = confirm.ask(card, card.arguments)
    how = ANSWERS.get(said)
    if how is None:
        reg.grants.deny(area, right)
        raise ToolError(f"The user didn't allow {areas.name(area)}'s {right}: it stays off. Don't try it another way; "
                        "tell them you couldn't, and that Settings › Claude › Access is where it is turned on.")
    if how == "always":
        access.grant(area, right, reg.access_file)
    else:
        reg.grants.add(area, right, how)
    shown = reg.visible()   # what the grant lists: not a tool whose other right (needs) is still No
    names = ", ".join(t.name for t in mine if t.name in shown) or "none yet, as another right they need is off"
    said = {"once": "for your next call of one of its tools only; after it, it is off again",
            "session": "for the rest of this session",
            "always": "from now on: Access has it now"}[how]
    return text(f"The user allowed {areas.name(area)}'s {right} {said}. Its tools are listed now: {names}.")


def text(said):
    return {"content": [{"type": "text", "text": said}]}
