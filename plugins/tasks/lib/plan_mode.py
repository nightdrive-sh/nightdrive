"""Create plan's permission mode (#3973): plan until the user approves the plan, then the mode a Do task turn has.

Claude Code in plan mode asks before anything that changes something, and in a turn inside Tasks every such question
is an Allow/Deny card (permit.py). Two things that must not ask:
- after the plan is approved (ExitPlanMode allowed on the page), the rest of the session: the turn goes on in the
  do mode (setMode in permit.py's answer), and the spec says do, so its later turns and work.last_mode do too;
- the plan itself written to the task's note, which the PLAN prompt asks for: `tasks edit N --note…` or tasks_edit
  on the session's own task, changing only the note, is let through in any mode.

Standard library only, as turn.py and permit.py: they run with the user manager's environment.
"""

import json
import os
import shlex
from pathlib import Path

EXIT = "ExitPlanMode"
# The permission mode of a Do task turn: auto, as the user's terminal sessions (Jari 29.11.). A test asks for another
# (manual: everything is asked, to see Allow and Deny) through the spec's environment
DO_MODE = "auto"
MODE_ENV = "NIGHTDRIVE_TASKS_PERMISSION_MODE"
# The note's fields: the only ones a plan's own note edit may give, by the CLI and by Nightdrive's MCP tool
NOTE_FLAGS = ("--note", "--note-file", "--note-append")
NOTE_KEYS = ("note", "note_append")
EDIT_TOOL = "mcp__nightdrive__tasks_edit"
# A shell command is let through only when it is the one command: nothing run inside it or after it
SHELL_RISKY = ("$(", "`", "<(", ">(")


def do_mode(spec):
    return (spec.get("env") or {}).get(MODE_ENV) or DO_MODE


def approved(spec_path):
    """The plan approved: the spec's mode do from now on (atomically, as the window reads it), and the permission
    mode the running turn switches to. None when the session isn't planning (nothing to switch)"""
    path = Path(spec_path)
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if spec.get("mode") != "plan":
        return None
    spec["mode"] = "do"
    tmp = path.with_suffix(".plan.tmp")
    tmp.write_text(json.dumps(spec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return do_mode(spec)


def own_note(tool, given, number):
    """True when the tool call only changes the note of task number (the session's own)"""
    if not number:
        return False
    if tool == EDIT_TOOL:
        keys = set(given) - {"id"}
        return bool(keys) and keys <= set(NOTE_KEYS) and same(given.get("id"), number)
    if tool == "Bash":
        return own_note_command(str(given.get("command") or ""), number)
    return False


def own_note_command(command, number):
    if any(s in command for s in SHELL_RISKY):
        return False
    try:
        lex = shlex.shlex(command, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        lex.whitespace = " \t"            # an unquoted newline starts another command: it stays in a word, and fails
        words = list(lex)
    except ValueError:
        return False
    if words[:2] != ["tasks", "edit"]:
        return False
    ids, flags, rest = [], 0, iter(words[2:])
    for w in rest:
        if w == "--":
            ids += list(rest)
            break
        name = w.split("=", 1)[0]
        if name in NOTE_FLAGS:
            # Its value: in the same word after =, else the next one (a flag at the end without one isn't a call)
            if "=" not in w and next(rest, None) is None:
                return False
            flags += 1
        elif not w or w.startswith("-") or set(w) <= set(";&|<>()"):
            return False                   # another option, or a shell operator outside quotes
        else:
            ids.append(w)
    return flags > 0 and len(ids) == 1 and same(ids[0], number)


def same(ref, number):
    return str(ref or "").strip().lstrip("#") == str(number)
