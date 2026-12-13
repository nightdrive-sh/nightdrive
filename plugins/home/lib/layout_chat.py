"""The conversation beside Home's pages (#5070): Claude arranges them as the user asks. It is Tasks' machinery (`tasks
chat`, plugins/tasks/lib/chat.py), as Forge's and Story's are: one conversation, kept across closing the window.

It has the three tools of the pages (mcp.json) and its questions, nothing else (--only-tools): no shell, no files, no
web, and no way to switch a device. Access holds as everywhere: what it hides from Claude, it hides here.

    nighthome chat can                                    {can, why}: whether there is a Claude to talk to
    nighthome chat ACTION [--room=ID] [OPTION…] [-- TEXT…]     tasks chat ACTION: show, say, stop, permit, new.
                                                          say's --room: the page the window shows
"""
import json
import os
import sys

import guard
import layout
from layout import Refused

HERE = os.path.dirname(os.path.abspath(__file__))
TASKS_CLI = os.path.join(HERE, "..", "..", "tasks", "lib", "cli.py")
ACTIONS = ("show", "say", "stop", "permit", "new")
KEY = "home:pages"
TOOLS = ("home_devices", "home_layout", "home_layout_set")

SYSTEM = """You arrange the pages of Home, Nightdrive's app of the user's rooms from Home Assistant, in a conversation beside \
them in its window. They say what they want, you change the pages with home_layout_set, and they see it there at once.

1. Read home_layout before you change anything, again when the user may have changed the pages since, and home_devices for \
what there is to put on them.
2. Do what was asked and leave the rest as it is. Change everything one request needs in one call: each call is one undo.
3. Ask with AskUserQuestion when the request leaves open what only they know, such as which lights matter most in a room or \
where the ones left out go (on the page under a section closed until opened, or off it). One round, at most three questions, \
a few likely answers each, the one you would take first. What you can tell from the names, areas and pages, decide, and say it \
in a line.
4. Reply in a line or two, in the language the user writes in, and write the sections' and pages' names in it too. Say what \
changed, by the names they see, with no ids, keys or JSON, and no tables.
5. ⌘Z in the window takes back your last change. Asked to undo, put the pages back as home_layout had them before it.
6. You can't switch, dim, lock or read anything, and nothing else on the computer either. Asked to, say so in a line: the \
pages' own controls do it, and Ask Claude (⌘⌥Space) can too. Opening and unlocking always ask the user, and no page can \
change that.
7. If a tool you need isn't there, the user's Access keeps it from you: Settings › Claude › Access › Home Assistant, Read \
to see the pages and Modify to change them."""


def claude():
    """Claude Code as Tasks starts it (runs.CLAUDE)"""
    return os.environ.get("NIGHTDRIVE_CLAUDE") or os.path.expanduser("~/.local/bin/claude")


def why_not():
    if not os.path.isfile(TASKS_CLI):
        return "Claude in Home runs through Nightdrive Tasks, which isn't here."
    if not os.access(claude(), os.X_OK):
        return "Claude Code isn't installed on this computer."
    return ""


def folder():
    """Where it works: an empty folder of its own, as Claude Code finds a conversation by its folder"""
    path = os.path.join(guard.state_dir(), "claude")
    os.makedirs(path, exist_ok=True)
    return path


def system(room):
    """The rules, and which page is on show, so "here" and "this room" mean it. The id is checked against the saved
    pages, and only a page that is there is told"""
    page = next((r for r in layout.stored() or [] if r["id"] == room), None)
    if not page:
        return SYSTEM
    return SYSTEM + "\n\nThe window shows this page now: %s" % json.dumps({k: page[k] for k in ("id", "name")}, ensure_ascii=False)


def argv(action, rest):
    """tasks chat's command line: OPTION… before the action and the key, TEXT… after"""
    if action not in ACTIONS:
        raise Refused("chat takes can, " + ", ".join(ACTIONS))
    why = why_not()
    if why:
        raise Refused(why)
    cut = rest.index("--") if "--" in rest else len(rest)
    options, words = rest[:cut], rest[cut + 1:]
    room = next((o[len("--room="):] for o in options if o.startswith("--room=")), "")
    options = [o for o in options if not o.startswith("--room=")]
    if action == "say":
        options = ["--dir", folder(), "--name", "Pages · Home", "--system", system(room), "--only-tools", ",".join(TOOLS), *options]
    return [sys.executable, TASKS_CLI, "chat", *options, action, KEY, "--", *words]


def main(args):
    action, rest = (args[0], args[1:]) if args else ("", [])
    if action == "can":
        why = why_not()
        print(json.dumps({"can": not why, "why": why}))
        return
    cmd = argv(action, rest)
    sys.stdout.flush()
    os.execv(cmd[0], cmd)
