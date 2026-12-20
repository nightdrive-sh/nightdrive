"""The command under an app's own Claude (ClaudeChat.qml): what every app's `chat` shares (#5131). The conversation is
Tasks' machinery (`tasks chat`, plugins/tasks/lib/chat.py); an app gives it a key, a folder, a name, rules and limits.

    <app> chat can                              {can, why}: whether there is a Claude to talk to (ClaudeChat.look)
    <app> chat ACTION [OPTION…] [-- TEXT…]      tasks chat ACTION: show, say, stop, permit, new; say's own options are
                                                the app's (Home: --room, Notes: --note), taken out with take()
    <app> chat paste [--json] [-- FILE…]        a picture pasted (⌘V) or files dropped into the field (#5528): Tasks'
    <app> chat unpaste [--json] -- PATH…        paste and unpaste (plugins/tasks/lib/paste.py), kept in Tasks' own
                                                folder for the app (paste_command); the kit's ClaudeChat pasteArgs

What the app adds in a conversation (a print, a note) it tells with added(): a card in the thread where it happened
(ClaudeItemCard, #5469), from what the app did, not from what Claude remembers to write. begun() says whether a
conversation has a session yet (Forge resumes another one where a print has none of its own, #5475).

Only functions: each app raises its own error where one is needed. An app's lib adds this folder to the END of its
sys.path, as names here (drafts.py, region.py) are some apps' own too.
"""

import os
import sys

TASKS_CLI = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "plugins", "tasks", "lib", "cli.py")
ACTIONS = ("show", "say", "stop", "permit", "new")
PASTES = ("paste", "unpaste")


def claude():
    """Claude Code as Tasks starts it (runs.CLAUDE)"""
    return os.environ.get("NIGHTDRIVE_CLAUDE") or os.path.expanduser("~/.local/bin/claude")


def why_not(app):
    """Why the app has no Claude to talk to, in words for its window; "" when it has"""
    if not os.path.isfile(TASKS_CLI):
        return f"Claude in {app} runs through Nightdrive Tasks, which isn't here."
    if not os.access(claude(), os.X_OK):
        return "Claude Code isn't installed on this computer."
    return ""


def can(app):
    why = why_not(app)
    return {"can": not why, "why": why}


def split(rest):
    """(options, words): what is before -- and what the user wrote after it, which is never read as an option"""
    cut = rest.index("--") if "--" in rest else len(rest)
    return rest[:cut], rest[cut + 1:]


def take(options, name):
    """(the value of --name=VALUE or "", the options without it): an option of the app's own, which Tasks doesn't know"""
    start = f"--{name}="
    return (next((o[len(start):] for o in options if o.startswith(start)), ""),
            [o for o in options if not o.startswith(start)])


def command(options, action, key, words):
    """tasks chat's command line: options before the action and the key, the words after --"""
    return [sys.executable, TASKS_CLI, "chat", *options, action, key, "--", *words]


PICTURES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp")     # what message_pictures.py gives a Claude with no Read


def paste_command(app, action, rest, pictures_only=False):
    """Tasks' paste or unpaste for the app's field (ClaudePaste.qml): what is pasted is kept in Tasks' folder of pasted
    files under "chat-<app>", whatever place the field names, so it is never a task's attachment. Only the user's:
    refused to a conversation's own commands (NIGHTDRIVE_CHAT), which would have the clipboard. pictures_only: files
    given that aren't pictures are refused"""
    if action not in PASTES:
        raise ValueError("chat takes " + ", ".join(PASTES))
    if os.environ.get("NIGHTDRIVE_CHAT"):
        raise ValueError("what goes with a message is the user's to paste, in the app's window")
    options, files = split(rest)
    # A conversation with no Read (Forge's beside the models) is given the pictures alone: another file would be a path
    # it can't open. A picture from the clipboard is always one; files copied there aren't checked, as they aren't known yet
    others = [os.path.basename(f) for f in files if not f.lower().endswith(PICTURES)] if pictures_only and action == "paste" else []
    if others:
        raise ValueError("Claude here sees pictures only, not " + ", ".join(others))
    if any(o not in ("--json", "--list") and not options[i - 1:i] == ["--list"] for i, o in enumerate(options)):
        raise ValueError(action + " takes --json and the files after --")
    where = ["--list", "chat-" + app.lower()] if action == "paste" else []
    return [sys.executable, TASKS_CLI, action, *(["--json"] if "--json" in options else []), *where, "--", *files]


def added(key, things):
    """things [(ref, title)], the app's own refs, onto the conversation's thread as one card (tasks chat added). Only a
    card: False when it couldn't be (no session yet, no Tasks), and what was added stays added all the same"""
    import subprocess
    pairs = [str(x) for ref, title in things for x in (ref, title)]
    if not pairs or why_not("it"):
        return False
    try:
        done = subprocess.run(command([], "added", key, pairs), capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError, ValueError):     # ValueError: a NUL in a title, which argv can't hold
        return False
    return done.returncode == 0


def added_here(key, things):
    """added() from a tool, only where it runs in that conversation (its environment's NIGHTDRIVE_CHAT is key, #5471):
    the same tool called by another Claude (a terminal's, Ask Claude) has no thread of the app's to show it in"""
    if os.environ.get("NIGHTDRIVE_CHAT", "") != key:
        return False
    return added(key, things)


def begun(key):
    """Whether the conversation has a session (a line was written in it and it wasn't ended with new): None when
    Tasks can't be asked, which a caller takes as not known, never as empty"""
    import json
    import subprocess
    if why_not("it"):
        return None
    try:
        done = subprocess.run(command(["--json"], "list", key, []), capture_output=True, text=True, timeout=30)
        return any(c.get("key") == key for c in json.loads(done.stdout)["chats"]) if done.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError):
        return None


def become(argv):
    """tasks chat in this process's place: its output and exit status are the command's"""
    sys.stdout.flush()
    os.execv(argv[0], argv)
