"""The command under an app's own Claude (ClaudeChat.qml): what every app's `chat` shares (#5131). The conversation is
Tasks' machinery (`tasks chat`, plugins/tasks/lib/chat.py); an app gives it a key, a folder, a name, rules and limits.

    <app> chat can                              {can, why}: whether there is a Claude to talk to (ClaudeChat.look)
    <app> chat ACTION [OPTION…] [-- TEXT…]      tasks chat ACTION: show, say, stop, permit, new; say's own options are
                                                the app's (Home: --room, Notes: --note), taken out with take()

Only functions: each app raises its own error where one is needed. An app's lib adds this folder to the END of its
sys.path, as names here (drafts.py, region.py) are some apps' own too.
"""

import os
import sys

TASKS_CLI = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "plugins", "tasks", "lib", "cli.py")
ACTIONS = ("show", "say", "stop", "permit", "new")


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


def become(argv):
    """tasks chat in this process's place: its output and exit status are the command's"""
    sys.stdout.flush()
    os.execv(argv[0], argv)
