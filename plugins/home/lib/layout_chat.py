"""The conversation beside Home's pages (#5070): Claude arranges them as the user asks. It is Tasks' machinery (`tasks
chat`, plugins/tasks/lib/chat.py), as Forge's and Story's are: one conversation, kept across closing the window.

It has the three tools of the pages (mcp.json) and its questions, nothing else (--only-tools): no shell, no files, no
web, and no way to switch a device. Access holds as everywhere: what it hides from Claude, it hides here.

    nighthome chat can                                    {can, why}: whether there is a Claude to talk to
    nighthome chat paste|unpaste [--json] [-- FILE…]      a picture pasted or dropped into the field (claude_chat.
                                                          paste_command): it goes with the message, as there is no Read
    nighthome chat ACTION [--room=ID] [OPTION…] [-- TEXT…]     tasks chat ACTION: show, say, stop, permit, new.
                                                          say's --room: the page the window shows, which home_layout
                                                          tells this conversation (showing)
"""
import json
import os
import sys

import guard
from layout import Refused

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "kit"))
import claude_chat  # noqa: E402  (after the path above)

KEY = "home:pages"
TOOLS = ("home_devices", "home_layout", "home_layout_set")

SYSTEM = """You arrange the pages of Home, Nightdrive's app of the user's rooms from Home Assistant, in a conversation beside \
them in its window. The window calls such a page a group, as not all are rooms: say group to them, whatever the tools call it. They say what they want, you change the pages with home_layout_set, and they see it there at once.

1. Read home_layout before you change anything, and again for each message: the user changes the pages by hand too, and \
showing is the page they had in front of them as they wrote last, which "here" and "this page" mean. home_devices has what \
there is to put on them.
2. Do what was asked and leave the rest as it is. Change everything one request needs in one call: each call is one undo.
   A page is rows of columns of sections: home_layout_set says how to write them, with examples. Give a section row and \
column whenever the request puts things beside each other, and leave names out where they add nothing. Then read shown in the \
answer, which is where each section landed in a wide, a middle and a narrow window: if it isn't what was asked, set it right \
before you reply. Where the window as it opens shows fewer columns than they asked for, say that they come in a wider one.
   What a page can't do (heights, a section beside two rows, things on top of each other, text or pictures, more columns \
than limits says) say plainly in a line, and make or offer the nearest it can.
3. Ask with AskUserQuestion when the request leaves open what only they know, such as which lights matter most in a room or \
where the ones left out go (on the page under a section closed until opened, or off it). One round, at most three questions, \
a few likely answers each, the one you would take first. What you can tell from the names, areas and pages, decide, and say it \
in a line.
4. Reply in a line or two, in the language the user writes in, and write the sections' and pages' names in it too. Say what \
changed, by the names they see, with no ids, keys or JSON, and no tables.
5. ⌘Z in the window takes back your last change. Asked to undo, put the pages back as home_layout had them before it.
6. You can't switch, dim, lock or read anything, and nothing else on the computer either. Asked to, say so in a line: the \
pages' own controls do it, and Ask Claude (Hyper Space) can too. Opening and unlocking always ask the user, and no page can \
change that.
7. If a tool you need isn't there, the user's Access keeps it from you: Settings › Claude › Access › Home Assistant, Read \
to see the pages and Modify to change them."""


def why_not():
    return claude_chat.why_not("Home")


def folder():
    """Where it works: an empty folder of its own, as Claude Code finds a conversation by its folder"""
    path = os.path.join(guard.state_dir(), "claude")
    os.makedirs(path, exist_ok=True)
    return path


def showing_file():
    return os.path.join(guard.state_dir(), "showing")


def show_page(room):
    """Keeps which page the window shows as the user writes. Not in the rules: a line written while a turn runs goes to
    that turn, whose rules were given before it"""
    with open(showing_file(), "w", encoding="utf-8") as f:
        f.write(room)


def showing(rooms):
    """That page's id, for home_layout in this conversation alone (its server has NIGHTDRIVE_MCP_ONLY); "" in any other, and
    for a page that is gone"""
    if not os.environ.get("NIGHTDRIVE_MCP_ONLY"):
        return ""
    try:
        with open(showing_file(), encoding="utf-8") as f:
            room = f.read()
    except (OSError, ValueError):
        return ""
    return room if any(r["id"] == room for r in rooms) else ""


def argv(action, rest):
    """tasks chat's command line: OPTION… before the action and the key, TEXT… after"""
    if action not in claude_chat.ACTIONS:
        raise Refused("chat takes can, " + ", ".join(claude_chat.ACTIONS))
    why = why_not()
    if why:
        raise Refused(why)
    options, words = claude_chat.split(rest)
    room, options = claude_chat.take(options, "room")
    if action == "say":
        os.makedirs(guard.state_dir(), exist_ok=True)
        show_page(room)
        options = ["--dir", folder(), "--name", "Pages · Home", "--system", SYSTEM, "--only-tools", ",".join(TOOLS), *options]
    return claude_chat.command(options, action, KEY, words)


def main(args):
    action, rest = (args[0], args[1:]) if args else ("", [])
    if action == "can":
        print(json.dumps(claude_chat.can("Home")))
        return
    if action in claude_chat.PASTES:
        try:
            claude_chat.become(claude_chat.paste_command("Home", action, rest, pictures_only=True))
        except ValueError as e:
            raise Refused(str(e)) from None
    claude_chat.become(argv(action, rest))
