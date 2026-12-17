"""Create plan's permission mode (#3973): plan until the user approves the plan, then the mode a Do task turn has.

Claude Code in plan mode asks before anything that changes something, and in a turn inside Tasks every such question
is an Allow/Deny card (permit.py). What must not ask:
- the plan itself written to the task's note, which the PLAN prompt asks for: `tasks edit N --note…` or tasks_edit
  on the session's own task, changing only the note, is let through in any mode; and so are the tasks the plan is
  split into, added inside the session's own task (`tasks add --parent N …`, tasks_add with parent N);
- ExitPlanMode in a task's plan (#4243): Tasks has its own approval, the plan in the note, then Accept plan (a plan
  split into tasks) or Do task, so a card to approve it beside them only waited (#3513, #4245). It is answered no
  without a card, telling Claude where the plan goes instead (NOT_HERE); the session stays in plan mode until Do task;
- after a plan is approved with ExitPlanMode elsewhere (a session with no task of its own), the rest of the session:
  the turn goes on in the do mode (setMode in permit.py's answer), and the spec says do, so its later turns and
  work.last_mode do too.

Standard library only, as turn.py and permit.py: they run with the user manager's environment.
"""

import json
import os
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
ADD_TOOL = "mcp__nightdrive__tasks_add"
# A child task's flags that take a value; any other option makes the command one that asks
ADD_FLAGS = ("--parent", "--note", "--note-file", "--kind", "--due")
NOT_HERE = ("Not here: in Tasks a plan isn't approved with ExitPlanMode. Write the plan as task #{n}'s note (`tasks "
            "edit {n} --note-file FILE`; your plan file will do), split big work into tasks inside it (`tasks add "
            "--parent {n} --note \"what done looks like\" TITLE`), say in your reply that the plan is ready and end "
            "your turn. The user approves it on the task's page: Accept plan for a plan split into tasks, Do task for "
            "one session; until then this session stays in plan mode.")
# Tasks' command as a session may spell it: its name, or the link link.sh makes (~ as the shell gives it, or written out)
TASKS_COMMANDS = ("tasks", "~/.local/bin/tasks", str(Path.home() / ".local/bin/tasks"))
# What a word may have outside quotes, besides letters and digits (any language's). A list of what is safe, not of what
# is dangerous: an operator, a newline, a comment, an expansion or a glob is whatever isn't here, and asks (#4701)
PLAIN = frozenset("_-./,:+@%=~")
# What a backslash escapes inside double quotes; before anything else it is itself
DOUBLE_ESCAPES = '$`"\\'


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


def exit_here(tool, number):
    """ExitPlanMode in a task's own session: Tasks' Accept plan and Do task approve it, not a card"""
    return tool == EXIT and bool(number)


def own_child(tool, given, number):
    """True when the tool call only adds a task inside task number (the plan split into tasks)"""
    if not number:
        return False
    if tool == ADD_TOOL:
        return same(given.get("parent"), number)
    if tool != "Bash":
        return False
    words = shell_words(str(given.get("command") or ""))
    if not words or not tasks_command(words, "add"):
        return False
    parent, title, rest = None, [], iter(words[2:])
    for w in rest:
        if w == "--":
            title += list(rest)
            break
        name = w.split("=", 1)[0]
        if name in ADD_FLAGS:
            value = w.split("=", 1)[1] if "=" in w else next(rest, None)
            if value is None:
                return False
            if name == "--parent":
                parent = value
        elif not w or w.startswith("-"):
            return False
        else:
            title.append(w)
    return bool(title) and parent is not None and same(parent, number)


def shell_words(command):
    """The command's words as the shell gives them, when it is one command with nothing run inside or after it and
    nothing expanded; else None. Read here and not with shlex, which tells neither a quoted ; from an operator nor
    bash's comments from a # inside a word: a second command passed as a title or a note (#4701)"""
    words, word = [], None                 # word: None between words, "" in one that is empty so far ('')
    text = command.strip(" \t\n")
    if "\0" in text:
        return None
    i, end = 0, len(text)
    while i < end:
        c = text[i]
        i += 1
        if c in " \t":
            if word is not None:
                words.append(word)
            word = None
            continue
        if c == "'":
            close = text.find("'", i)
            if close < 0:
                return None
            got, i = text[i:close], close + 1
        elif c == '"':
            got, i = double_quoted(text, i)
            if got is None:
                return None
        elif c == "\\":
            # One visible character or a space taken as it is ('it'\''s'); a continued line asks
            got, i = text[i:i + 1], i + 1
            if not " " <= got <= "~":
                return None
        elif c.isalnum() or c in PLAIN:
            got = c
        else:
            return None
        word = (word or "") + got
    if word is not None:
        words.append(word)
    return words


def double_quoted(text, i):
    """The text from i to the closing double quote and the place after it; (None, i) when it isn't closed or the shell
    would expand something in it. Every $ counts, not only $(: ${x@P} runs what x says"""
    got = ""
    while i < len(text):
        c = text[i]
        i += 1
        if c == '"':
            return got, i
        if c in "$`":
            return None, i
        if c == "\\" and i < len(text) and text[i] in DOUBLE_ESCAPES + "\n":
            c = "" if text[i] == "\n" else text[i]
            i += 1
        got += c
    return None, i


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


def tasks_command(words, sub):
    """Whether the words run Tasks' command's sub: `tasks`, or it by the path it is linked at, as Claude writes it where
    a shell may not have ~/.local/bin in its PATH (#4956: `~/.local/bin/tasks edit N --note-append …` asked)"""
    return len(words) >= 2 and words[0] in TASKS_COMMANDS and words[1] == sub


def own_note_command(command, number):
    words = shell_words(command)
    if not words or not tasks_command(words, "edit"):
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
        elif not w or w.startswith("-"):
            return False                   # another option
        else:
            ids.append(w)
    return flags > 0 and len(ids) == 1 and same(ids[0], number)


def same(ref, number):
    return str(ref or "").strip().lstrip("#") == str(number)
