#!/usr/bin/env python3
"""Claude writes a reply for Nightdrive Mail (compose.py suggest and write, run by `nightmail claude-draft`): from the
thread up to the message answered, or from the selected text alone."""

import json
import os
import shutil
import subprocess

import ids
from compose import account, account_id, plain_text, signature

SUGGEST_TIMEOUT = 120  # seconds for Claude to write a reply
# Claude Code's installer puts `claude` in ~/.local/bin, which the desktop shell's PATH lacks: the Claude writes card
# runs the reply from there (nightmail claude-draft), as claude-write does
CLAUDE = shutil.which("claude") or os.path.expanduser("~/.local/bin/claude")
SIGNIN = os.path.expanduser("~/.config/hypr/scripts/claude-signin")   # the sign-in warning's notification
SUGGEST_PROMPT = """You write email replies for {name} <{address}>. You get an email thread, oldest message first.
Write {first}'s reply to the last message. Use the language of the last message. Sound like a person: short, warm, to
the point, no filler, no subject line, no quote of the thread, no placeholders unless a fact is truly missing (then
[like this]). End with the sign-off "{first}" on its own line. Output only the reply's text."""


def thread_text(msgid):
    out = subprocess.run(["notmuch", "show", "--format=json", "--entire-thread=true", "--query=sexp", ids.message(msgid)],
                         capture_output=True, text=True, check=True).stdout
    msgs = []

    def walk(node):
        for n in node:
            if isinstance(n, list) and len(n) == 2 and isinstance(n[0], dict) and "headers" in n[0]:
                msgs.append(n[0])
                walk(n[1])
            elif isinstance(n, list):
                walk(n)
    walk(json.loads(out))
    parts = []
    for m in msgs:
        h = m["headers"]
        # Quoted lines repeat earlier messages, which are in the thread already.
        body = "\n".join(l for l in plain_text(m.get("body", [])).split("\n") if not l.startswith(">")).strip()
        parts.append(f"From: {h.get('From', '')}\nDate: {h.get('Date', '')}\nSubject: {h.get('Subject', '')}\n\n{body}")
        if m["id"] == msgid:
            break
    return "\n\n---\n\n".join(parts), len(parts)


def ask_claude(acc, system, text):
    # No tools and no saved session: Claude only writes the text. --tools "" leaves out only the built-in tools, so
    # --strict-mcp-config (with no --mcp-config) keeps the user's MCP servers and claude.ai connectors away from a
    # stranger's mail too.
    cmd = [CLAUDE, "-p", "--tools", "", "--strict-mcp-config", "--no-session-persistence", "--system-prompt", system,
           "--model", acc.get("suggest-model", "sonnet")]
    done = subprocess.run(cmd, input=text, capture_output=True, text=True,
                          timeout=SUGGEST_TIMEOUT, cwd=os.path.expanduser("~"))
    signin_warning(done.stderr)
    done.check_returncode()
    return done.stdout.strip()


def signin_warning(stderr):
    """A sign-in about to end says so on stderr: Nightdrive's one notification a day, with a button to sign in (#3664)."""
    if "sign-in" in (stderr or ""):
        try:
            subprocess.run([SIGNIN, "warn"], input=stderr, text=True, capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass


def prompt(acc):
    name = acc.get("name", "")
    first = name.split()[0] if name else acc["address"].split("@")[0]
    system = SUGGEST_PROMPT.format(name=name, address=acc["address"], first=first)
    if signature(acc):
        # The signature is in the message already, below where the reply goes
        system = system.replace(f'End with the sign-off "{first}" on its own line.',
                                f"Don't sign it: no name or signature at the end, {first}'s signature follows the reply.")
    return system, first


def suggest(msgid, hint):
    """The reply, from the whole thread up to msgid (and the draft, if any)."""
    acc = account(account_id(msgid))
    system, first = prompt(acc)
    if hint:
        system += (f"\n\n{first} has drafted the reply: notes, bullet points or part of it. Write it out as the full reply, "
                   f"keeping everything it says and its tone. The draft:\n\n{hint}")
    thread, read = thread_text(msgid)
    out = ask_claude(acc, system, thread)
    return {"text": out, "read": read} if out else {"error": "Claude wrote nothing"}


def write(text, aid=None):
    """The reply from the selected text alone: the thread stays on this computer."""
    acc = account(aid)
    system, first = prompt(acc)
    # The thread part of the prompt doesn't apply: there is only the selection.
    system = system.replace("You get an email thread, oldest message first.", "").replace("the last message", "the text")
    system += (f"\n\nYou don't get the thread, only what {first} selected: notes, a draft or a part of the email. Write it "
               "out as the finished reply, keeping everything it says and its tone; if it is a message to answer, answer it.")
    out = ask_claude(acc, system, text)
    return {"text": out} if out else {"error": "Claude wrote nothing"}
