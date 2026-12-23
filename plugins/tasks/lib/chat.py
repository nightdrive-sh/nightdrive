#!/usr/bin/env python3
"""Another app's own Claude conversation (#4117): Story's, one per story, beside its text. It runs as a task's and a
project manager's do (runs.py: turn by turn, without a terminal, Allow and Deny in the app's pane), so the app gets
that machinery and the kit's ClaudeThread shows it, but it belongs to no task or project: the app names it by a KEY
of its own ("story:<the story's id>") and says where it works and what it is told.

- **Its session** is this computer's, as a project manager's: ~/.config/nightdrive/tasks/chats.json, {KEY: {session,
  earlier: [{session, ended}]}}. A conversation lives in one computer's Claude Code.
- **Its folder** (--dir) and **name** (--name) are given with each line written; the folder it began in is kept
  (runs.remember), as Claude Code finds a conversation only from there. Its folder's CLAUDE.md is read as in any
  session: the app puts what the session should know there (Story: the overview and the characters).
- **Its rules** (--system) are added to the system prompt on every turn, so the conversation begins with what the user
  wrote, and each turn has the rules given with it (system_prompt.py, #5078). A line that goes to a turn that runs,
  or to one held for its background command, finds the rules that one began with.
- **What it may not run** (--deny, a Claude Code permission rule such as "Bash(nightforge print:*)", once for each) is
  denied on every turn, auto mode or not (#4789), and its tools' environment has NIGHTDRIVE_CHAT=KEY, so a command
  can refuse what an app's conversation shouldn't do even when a rule misses its spelling.
- **What it runs without asking** (--allow RULE, once for each, #5529): its own work there, such as the app's own
  commands and `sed -i` in its folder, which Claude Code's sandbox would still ask about (a compound command is asked
  whole when one of its parts is). Only with --sandbox, which holds them to the folder whatever they are.
- **Held to its folder** (--sandbox, #4901): its commands run in Claude Code's sandbox (turn.SANDBOX), with no network
  and no socket, writing only in its folder, and an edit outside it is asked on the pane. What the rules only slow
  down (another spelling, an unset NIGHTDRIVE_CHAT, the printer's address with a key from the keyring) can't reach
  anything there. Its MCP servers are Tasks' own alone, and the tools that reach other sessions are denied: they run
  outside it. Given with every line written, as the rules are.
- **A few tools and nothing else** (--only-tools, #5070): those of Nightdrive's named, and its questions; no shell, files
  or web (only_tools.py). Given with every line written too.
- **Its pictures** pasted or dropped into the app's field are kept until it ends (chat_files.py, #5810).
- **Its account** is the one it began on (account.of_session), else the caller's.
- Not in the sessions bar (runs_bar lists a task's and a PM's runs): its app's window shows it.

    cli.py chat [--json] show KEY            its session, state and conversation ({session: ""} before one)
    cli.py chat [--json] --dir DIR --name NAME [--system TEXT] [--deny RULE]... [--sandbox [--allow RULE]... | --only-tools A,B] [--address A] [--replace OLD] say KEY TEXT
                                             the user's line: kept while a turn runs, else a turn (a new session the
                                             first time)
    cli.py chat [--json] stop KEY            cli.py chat [--json] [--answer T]... [--say T] [--request ID] permit KEY allow|session|deny
    cli.py chat [--json] new KEY             ends its session (kept among its earlier ones): the next line starts one
    cli.py chat [--json] list PREFIX         the conversations whose key begins so, and whether each runs a turn or
                                             holds commands: an app that can't trust its own record of the key (#4901)
    cli.py chat [--json] added KEY REF TITLE [REF TITLE]...
                                             what the app added in it, by its own ref (a print's id): a card in the
                                             thread where it happened (added_card.py, #5469). The app says it, as it
                                             adds (its tool, the window's accept), never Claude's words
"""

import json
import os
import time
import uuid
from datetime import datetime
from pathlib import Path

import account
import added
import chat_files
import one_run
import only_tools
import pending
import pm
import runs
import store
import work

CHATS = work.CONFIG / "chats.json"
EARLIER_MAX = 10
CHAT_VAR = "NIGHTDRIVE_CHAT"        # its key, in its tools' environment
# The card that asks the user to allow a command has its description as the title (#5530, the kit's PermitInput.js):
# Claude Code writes it in English whatever the user writes, and one who reads Finnish couldn't judge the command.
# Said after an app's own rules to a conversation with a shell (one with --only-tools has none); one given no rules
# is left Claude Code's own (system_prompt.py).
CARD_RULE = ("Write each Bash call's description in the language the user writes to you in, as a short plain sentence "
             "on what the command does: the user sees it as the title of the card that asks them to allow the call.")


def ruled(system, only=()):
    """The app's rules with CARD_RULE, for a conversation that may run commands"""
    if only or not (system or "").strip():
        return system
    return system.rstrip() + "\n\n" + CARD_RULE


def every():
    try:
        kept = json.loads(CHATS.read_text(encoding="utf-8"))
        return kept if isinstance(kept, dict) else {}
    except (OSError, ValueError):
        return {}


def entry(key):
    if not key or not key.strip():
        raise ValueError("A conversation needs its key.")
    return every().get(key) or {}


def starting(key):
    """Its start lock, as a task's and a project manager's (one_run, #4703)"""
    return one_run.locked(f"chat-{key}")


def put(key, row, ended=False):
    """The row as it is now, its files sent meanwhile (note_files) kept with it; ended: without them, as they are
    returned to be deleted"""
    with one_run.locked(CHATS.name):        # every conversation is in the one file
        kept = every()
        files = chat_files.of(kept.get(key))
        row = {k: v for k, v in row.items() if k != "pasted"}
        if files and not ended:
            row["pasted"] = files
        if row.get("session") or row.get("earlier"):
            kept[key] = row
        else:
            kept.pop(key, None)
        store.write(CHATS, json.dumps(kept, ensure_ascii=False, indent=1) + "\n")
    return files


def note_files(key, new):
    """The pasted files sent in it, deleted when it ends (chat_files.py): once they went, as a message that didn't is
    still the field's, to send again in the next conversation"""
    if not new:
        return
    with one_run.locked(CHATS.name):
        kept = every()
        row = kept.get(key) or {}
        kept[key] = dict(row, pasted=list(dict.fromkeys(chat_files.of(row) + new)))
        store.write(CHATS, json.dumps(kept, ensure_ascii=False, indent=1) + "\n")


def session(key):
    return entry(key).get("session", "")


def show(key):
    """running, ask (what the turn waits to be allowed, runs.asking), background (what it runs between turns),
    queued, status and message (the last turn's end), last (Claude's last line) and the thread"""
    sid = session(key)
    out = {"key": key, "session": sid, "earlier": len(entry(key).get("earlier", []))}
    if not sid:
        return dict(out, name="", last="", running=False, ask=None, background=[], queued=0, status="", message="",
                    thread=[])
    path = work.transcript(sid)
    said = pm.lines(sid) if path else []
    st = runs.state(sid)
    return dict(out, name=runs.settings(sid).get("name", ""), last=pm.last_line(said), running=st["running"],
                ask=st["ask"], background=st["background"], queued=st["queued"], status=st["status"],
                message=st["message"], thread=pending.lines(sid, said, path))


def place(sid, given):
    """Where it works: the folder it began in, else the one given"""
    kept = runs.settings(sid).get("dir", "") if sid else ""
    if kept and os.path.isdir(kept):
        return kept
    if not given or not os.path.isdir(given):
        raise ValueError(f"{given or 'Its folder'} isn't a folder on this computer.")
    return str(Path(given).resolve())


def config(sid):
    """The Claude account's CLAUDE_CONFIG_DIR for launch: the one the session is on, else None (the caller's)"""
    kept = account.usable(account.of_session(sid, work.transcript(sid))) if sid else ""
    return (account.env_value(kept) or "") if kept else None


def start(key, text, folder, name, system="", deny=(), sandbox=False, only=(), allow=()):
    """A turn with text; while one runs, text goes to it (already, delivered: runs.say)"""
    with starting(key):
        return _start(key, text, folder, name, system, deny, sandbox, only, allow)


def _start(key, text, folder, name, system, deny=(), sandbox=False, only=(), allow=()):
    row = entry(key)
    sid = row.get("session", "")
    if one_run.alive(sid):
        return {"key": key, "session": sid, "resumed": True, "dir": runs.settings(sid).get("dir", ""), "already": True,
                "delivered": runs.say(sid, text)}
    where = place(sid, folder)           # before a session is given: a wrong folder gets none
    name = (name or "").strip() or "Claude"
    if not sid:
        sid = str(uuid.uuid4())
        put(key, dict(row, session=sid))
    conf = config(sid)
    kept = runs.remember(sid, dir=where, name=name, config=conf or "")
    resumed = bool(work.transcript(sid))
    # What waited for a turn that never took it (a Stop) goes first, with text, as a task's run does (work.start, #4709)
    left = [] if not resumed or runs.held(sid) else runs.take_left(sid)
    said = "\n\n".join(left + [text]) if left else text
    try:
        how = runs.launch(sid, 0, kept.get("name") or name, where, "do", said, kept.get("model", ""),
                          kept.get("effort", ""), system=ruled(system, only), config=conf, deny=list(deny), sandbox=sandbox,
                          only=list(only), allow=list(allow), mcp=only_tools.servers(only, key) if only else {} if sandbox else None,
                          env={pm.COMPACT_VAR: pm.COMPACT_WINDOW, CHAT_VAR: key})
    except BaseException:
        runs.put_back(sid, left)        # its turn didn't come: they wait on
        raise
    out = {"key": key, "session": sid, "resumed": resumed, "dir": where}
    return out if how == "turn" else dict(out, already=True, delivered=how)


def say(key, text, *how, **more):
    """_say, and the files that went with it noted"""
    out = _say(key, text, *how, **more)
    note_files(key, chat_files.own(text))
    return out


def _say(key, text, folder="", name="", system="", address="", replace="", deny=(), sandbox=False, only=(), allow=()):
    """The user's line: in a running turn's queue, typed into a terminal that shows the session, else a turn.
    replace: your queued message this one takes the place of (#4052)"""
    sid = session(key)
    out = {"key": key, "replaced": False}
    if replace and sid and runs.replace_queued(sid, replace, text):
        return dict(out, session=sid, typed=False, queued=True, replaced=True)
    if not text.strip():
        raise ValueError("Claude has taken it already: it can't be taken back.")
    if sid and runs.running(sid):
        queued = runs.say(sid, text) == "queued"
        return dict(out, session=sid, typed=False, queued=queued, sent=not queued)
    if sid and address:
        import sys
        if str(work.COMPANION) not in sys.path:
            sys.path.insert(0, str(work.COMPANION))
        import control
        control.type_text(address, text, True)
        return dict(out, session=sid, typed=True, queued=False)
    if allow and not sandbox:
        # Unasked outside a sandbox, a rule's command could write anywhere
        raise ValueError("--allow goes with --sandbox.")
    out = start(key, text, folder, name, system, deny, sandbox, only, allow)
    return dict(out, typed=False, replaced=False, **runs.went(out))


def under(prefix):
    """[{key, session, running, background}] of the conversations whose key begins with prefix"""
    if not prefix.strip():
        raise ValueError("list takes the beginning of the keys.")
    out = []
    for key, row in sorted(every().items()):
        sid = row.get("session", "") if isinstance(row, dict) else ""
        if key.startswith(prefix) and sid:
            st = runs.state(sid)
            out.append({"key": key, "session": sid, "running": st["running"], "background": st["background"]})
    return out


def added_things(key, pairs):
    """REF TITLE pairs onto its session's added file (added.py), the card's place found by their time as a task's is"""
    if not pairs or len(pairs) % 2:
        raise ValueError("added takes a ref and a title for each thing.")
    sid = own(key)
    now = round(time.time(), 3)
    items = [{"ref": r, "title": t[:added.TITLE_MAX], "at": now} for r, t in zip(pairs[::2], pairs[1::2]) if r.strip()]
    for it in items:
        added.to_thread(sid, it)
    return {"key": key, "session": sid, "added": len(items)}


def own(key):
    sid = session(key)
    if not sid:
        raise ValueError("This conversation has no session yet: what you write starts one.")
    return sid


def stop(key):
    sid = own(key)
    if not (runs.running(sid) or runs.held(sid)):
        raise ValueError("Claude has no turn running.")
    runs.stop(sid)
    return {"key": key, "stopped": True}


def permit(key, allow, chosen=(), said="", request=None):
    """request: the id of the ask the card showed; refused when it asks another by now (runs.answer, #4705)"""
    sid = own(key)
    waits = runs.asking(sid) or {}
    files = chat_files.answered(waits, chosen, said)
    # Only with an answer runs.answer takes: a refused one is given again, its pictures with it
    if files and request in (None, waits.get("id")) and len(chosen) in (0, len(runs.questions(waits))):
        chat_files.with_answer(sid, files)
    ask = runs.answer(sid, allow, chosen, said, request)
    note_files(key, files)
    return {"key": key, "tool": ask["tool"], "allowed": allow}


def new(key):
    """Ends its session, kept among its earlier ones; the next line written starts another. Not while a turn runs."""
    with starting(key):
        return _new(key)


def _new(key):
    row = entry(key)
    sid = own(key)
    if one_run.alive(sid):
        raise ValueError("Claude has a turn running: Stop it first, then start a new conversation.")
    ended = datetime.now().strftime("%Y-%m-%dT%H:%M")
    earlier = [{"session": sid, "ended": ended}] + [r for r in row.get("earlier", []) if r.get("session") != sid]
    files = put(key, {"session": "", "earlier": earlier[:EARLIER_MAX]}, ended=True)
    chat_files.forget(files, every().values())
    return {"key": key, "session": sid, "ended": ended}


def cmd_chat(a):
    text = " ".join(a.text).strip()
    if a.action == "show":
        out = show(a.key)
        return out if a.json else ("\n\n".join(pending.plain(l) for l in out["thread"]) or "Nothing said yet.")
    if a.action == "stop":
        out = stop(a.key)
        return out if a.json else "Stopped."
    if a.action == "list":
        out = {"chats": under(a.key)}
        return out if a.json else ("\n".join(c["key"] + (" (running)" if c["running"] or c["background"] else "")
                                             for c in out["chats"]) or "None.")
    if a.action == "added":
        out = added_things(a.key, a.text)
        return out if a.json else f"{out['added']} added to its thread."
    if a.action == "new":
        out = new(a.key)
        return out if a.json else "Its session ended: the next line written starts a new one."
    if a.action == "permit":
        if text not in runs.ANSWERS:
            raise ValueError("permit takes allow, session or deny.")
        out = permit(a.key, runs.ANSWERS[text], a.chosen or [], a.said or "", a.request)
        return out if a.json else f"{out['tool']} " + runs.said_answer(out["allowed"])
    if not text and not a.replace:
        raise ValueError("Nothing to say.")
    out = say(a.key, text, a.dir or "", a.name or "", a.system or "", a.address or "", a.replace or "",
              a.deny or [], a.sandbox, only_tools.names(a.only_tools) if a.only_tools is not None else (), a.allow or [])
    return out if a.json else ("Changed in the queue." if out["replaced"] else "Typed in." if out["typed"]
                               else "Kept for the next turn." if out["queued"] else "Sent to the running turn." if out.get("sent")
                               else "A turn with it.")


def add_commands(command):
    c = command("chat", cmd_chat)
    c.add_argument("--dir", help="say: the folder a new session works in")
    c.add_argument("--name", help="say: the session's name")
    c.add_argument("--system", help="say: added to the system prompt on every turn")
    c.add_argument("--deny", action="append", metavar="RULE", help="say: a permission rule it may not run (#4789)")
    c.add_argument("--allow", action="append", metavar="RULE", help="say: a permission rule it runs unasked, with --sandbox (#5529)")
    c.add_argument("--sandbox", action="store_true", help="say: its commands in Claude Code's sandbox, held to its folder (#4901)")
    c.add_argument("--only-tools", metavar="NAME,NAME", help="say: nothing but these of Nightdrive's tools, and its questions (#5070)")
    c.add_argument("--address")
    c.add_argument("--replace", help="say: your queued message to change into this one (#4052)")
    c.add_argument("--answer", dest="chosen", action="append")
    c.add_argument("--say", dest="said")
    c.add_argument("--request", help="permit: the id of the ask answered, refused when it asks another (#4705)")
    c.add_argument("action", choices=("show", "say", "stop", "permit", "new", "list", "added"))
    c.add_argument("key")
    c.add_argument("text", nargs="*")
