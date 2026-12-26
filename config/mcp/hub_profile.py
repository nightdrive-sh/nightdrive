#!/usr/bin/env python3
"""The Hub's fixed Access: the tools Ask Claude gets on the Hub's machine while the user's computer is off (#4399,
#4420). hub.py runs the server with it; registry.py and access.py take it from here while NIGHTDRIVE_MCP_HUB=1 is in
the environment, which run.environment passes on to the commands, so undo_change (a command of its own) keeps to it too.

There the server runs without a desktop, in a home of its own that holds a copy of the user's Tasks, Notes, Inbox
and Podcasts synced from the Hub. No one is at a screen to answer a card or press Undo on a notification, and no Access file of the
user's is there to read, so the level is fixed and tight (Jari 5.12.):
    Tasks, Notes, Inbox, Podcasts   Read and Modify: Allow, a change with Undo (undo_change, recent_changes). Delete: No
    every other area        nothing: Mail, Deck, devices and the screen need the computer; no web. Podcasts' tools
                            reach the network, but only Apple's directory by words and the feeds it lists or the user
                            follows, on the public web: none takes an address, which could carry a note out (#5742)
    act tools               none, as a card is all that would stand between a note Claude read and what it does
    secrets                 always masked (levels.py's Strict: no area shows them)
What a tool may reach is a list of names (TOOLS), not a rule by class, so a tool added to Tasks later stays off here
until it is weighed and listed. Of those, the arguments that would leave something to run or a file of the machine's
in a place the user later clicks (an Inbox message's buttons and attachments, a task's step command) are taken out
(DROPPED), and every schema refuses arguments it doesn't name, as inbox_post hands its arguments to its command whole.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import access  # noqa: E402  (after the path above)

ENV = "NIGHTDRIVE_MCP_HUB"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]

# The files the tools come from, with the plugin id each is read as (None: the core's). Not plugins.d/active: the
# Hub's home has no desktop that installed plugins, and these are this checkout's own
SOURCES = (
    (HERE / "tools/inbox.json", HERE, None),
    (HERE / "tools/changes.json", HERE, None),
    (REPO / "plugins/tasks/mcp.json", REPO / "plugins/tasks", "tasks"),
    (REPO / "plugins/notes/mcp.json", REPO / "plugins/notes", "notes"),
    (REPO / "plugins/podcasts/mcp.json", REPO / "plugins/podcasts", "podcasts"),
)

AREAS = ("tasks", "notes", "inbox", "podcasts")

TOOLS = {
    # Tasks: the lists and their tasks. Not the runs, builds, landing or a project's MCP servers (the computer's
    # repositories and Claude sessions), nor attach (a file of this machine's)
    "tasks_list", "tasks_get", "tasks_add", "tasks_done", "tasks_undone", "tasks_snooze", "tasks_edit", "tasks_move",
    "tasks_list_new", "tasks_list_rename", "tasks_list_look",
    "notes_list", "notes_search", "notes_read", "notes_create", "notes_append", "notes_correct", "notes_rename", "notes_move",
    "inbox_list", "inbox_post", "inbox_update",
    # Podcasts: the library and Up Next, which the phone plays from. Not play (a computer's window), nor unsubscribe
    # (it deletes)
    "podcasts_search", "podcasts_list", "podcasts_episodes", "podcasts_subscribe", "podcasts_queue",
    # Undo, which Claude does here for the user: no notification carries the button
    "recent_changes", "undo_change",
}

DROPPED = {
    "inbox_post": ("attachments", "actions"),
    "inbox_update": ("attachments", "actions"),
    "tasks_edit": ("step_command",),
}


def active():
    return os.environ.get(ENV) == "1"


class HubAccess(access.Access):
    """Strict, with Read and Modify allowed in the Hub's areas (and Nightdrive's own, where undo_change is). Delete
    and act are No whatever is asked, which also keeps undo_change from redoing a deletion."""

    def __init__(self):
        own = {a: {"read": "allow", "modify": "allow", "delete": "no"} for a in AREAS}
        own["nightdrive"] = {"read": "allow", "modify": "allow", "delete": "no"}
        super().__init__("strict", own=own)

    def value(self, area, right):
        return "no" if right == "delete" else super().value(area, right)

    def decide(self, cls, area, right):
        return "no" if cls == "act" else super().decide(cls, area, right)


def rules():
    return HubAccess()


def tailor(tool):
    """One listed tool as the Hub runs it: its dropped arguments gone, nothing else taken, and its change logged for
    undo_change without a notification (notify false: no desktop shows one, and its helper would wait for nothing)."""
    schema = tool.spec["inputSchema"]
    props = schema.setdefault("properties", {})
    for name in DROPPED.get(tool.name, ()):
        props.pop(name, None)
    if "required" in schema:
        schema["required"] = [n for n in schema["required"] if n in props]
    schema["additionalProperties"] = False
    if tool.cls == "change":
        tool.spec["notify"] = False
    return tool


def load():
    """The Hub's tools by name and the problems, as registry.all_tools gives them: only TOOLS, and of those none that
    acts, deletes or asks (asks_if needs the card)."""
    import registry   # here: registry imports this module
    tools, problems = {}, []
    for path, folder, plugin in SOURCES:
        found, wrong = registry.read_file(path, folder, plugin)
        problems += wrong
        for tool in found:
            if tool.name not in TOOLS:
                continue
            if tool.cls == "act" or tool.right == "delete" or tool.spec.get("asks_if"):
                problems.append(f"{path}: {tool.name} acts, deletes or asks, which the Hub can't: left out")
                continue
            tools[tool.name] = tailor(tool)
    return tools, problems


class NoCard:
    """confirm's place on the Hub: a call that would ask (an area past pace.PACE changes in a minute) is refused, as no
    one is at a screen to allow it."""

    @staticmethod
    def ask(tool, arguments):
        from run import ToolError
        raise ToolError(f"{tool.name} wasn't run: you have made many changes in a minute, and on the Hub no one is at "
                        "a screen to allow more. Wait a minute, or tell the user what is left to do.")
