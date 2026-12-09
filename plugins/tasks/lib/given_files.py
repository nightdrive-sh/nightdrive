#!/usr/bin/env python3
"""The files the user gave a task or a project manager (#4702): what remote_files.carry may copy to the host of a
session on another computer. carry copied every file a message named on a line of its own ("[Image: /…]", "[File:
/…]", kit/ClaudePasted.js), and the host could put any such line in what reaches it again (a message it gave back, a
tasks_message, a task's note, a question's choice): it got ~/.ssh's keys with nothing pressed.

The same rules as for mails (given_mail.py), and noted with them (user_given.py):
- **Given by the user**: such a line in what they write to a session (a picture pasted or a file dropped), answer its
  question with, or put in a task's title or note. A line that was there already isn't given by an edit that leaves
  it, nor a choice of Claude's they pick.
- **Passed on by Claude**: only a file its own task or PM was given, named in a task it adds or changes or a message.

Kept for the task (its UID) and the project's PM (its list), in Tasks' state folder, files-given.json: {"task:UID" |
"pm:LIST": [path, …]}, the newest KEPT of each. This computer's paths, so not in the task, which syncs.
"""

import fcntl
import json
import os
import re

import given_mail
import runs
import signal_emit
import store

GIVEN = store.STATE / "files-given.json"
MARK = re.compile(r"^(\s*)\[(Image|File): (/[^\]\n]+)\](\s*)$", re.M)
KEPT = 300          # paths kept for one task or PM, the newest: pasted pictures come one by one, for months


def refs(text):
    """The paths the text's file lines name, in order"""
    return list(dict.fromkeys(m.group(3) for m in MARK.finditer(text or "")))


def every():
    try:
        kept = json.loads(GIVEN.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return kept if isinstance(kept, dict) else {}


def held(who):
    got = every().get(who, []) if who else []
    return got if isinstance(got, list) else []


def of_session(sid):
    """Whose a run's session is (given_mail.holder), by its spec: a task's or a PM's"""
    try:
        spec = json.loads(runs.files(sid)["spec"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    return given_mail.holder(spec.get("number"), spec.get("project")) if isinstance(spec, dict) else ""


def note(who, text, before=""):
    """Keeps the files given to who (given_mail.of_task, of_pm) in the text, as given_mail.note keeps mails"""
    if not text or os.environ.get("NIGHTDRIVE_RULE_JOB"):
        return          # a rule's command: its words may be a stranger's, not the user's
    if signal_emit.by() == "claude":
        mine = held(given_mail.holder(os.environ.get("NIGHTDRIVE_TASK", ""), os.environ.get("NIGHTDRIVE_PM", "")))
        new = [p for p in refs(text) if p in mine]
    else:
        old = refs(before)
        new = [p for p in refs(text) if p not in old]
    if not new or not who:
        return
    GIVEN.parent.mkdir(parents=True, exist_ok=True)
    with open(GIVEN.with_suffix(".lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        kept = every()
        had = kept.get(who) if isinstance(kept.get(who), list) else []
        now = ([p for p in had if p not in new] + new)[-KEPT:]
        if now != had:
            kept[who] = now
            store.write(GIVEN, json.dumps(kept, ensure_ascii=False, indent=1) + "\n")


def answered(who, ask, chosen, said):
    """The user's answer to a session's question: their own words, not a choice of Claude's that names a file"""
    note(who, "\n".join([*chosen, said or ""]), given_mail.words(ask.get("input")))
