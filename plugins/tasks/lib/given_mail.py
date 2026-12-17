#!/usr/bin/env python3
"""The mails the user gave a task or a project manager (#4624): what a session on another computer may read with
mail_thread (remote_calls.py). A mail dragged from Mail into a PM's message came to it as a line it couldn't read, as a
session there had no mail tools; with all of them it could have read every mail on this computer.

- **Given by the user**: Mail's line (plugins/mail/app/refs.js: `Mail: "…" – Name, 3.12.2026 (thread:…, read it with
  mail_thread)`) in what they write to a session, answer its question, or put in a task's title or note. A line that
  was there already isn't given by an edit that leaves it there.
- **Passed on by Claude**: a session gives a task or a PM only what it was given itself, by naming it (its id) in the
  task it adds or changes, or in a message to it. So the run a PM starts reads the mail the PM was given, wherever the
  task is, and a reference Claude makes up or finds opens nothing. By what is handed on and not by project: everything
  given in a project would otherwise be open to all its sessions, and a task moved to another project to all of its.

Kept for the task (its UID) and the project's PM (its list, a new session of it too), not for a session, in Tasks'
state folder, mail-given.json: {"task:UID" | "pm:LIST": [id, …]}. This computer's and not in the task, which syncs: a
thread's id is another thread in another computer's mail. Written for work on this computer too, which doesn't need
it, as its PM may start a run there.
"""

import fcntl
import json
import os
import re

import numbering
import signal_emit
import store

GIVEN = store.STATE / "mail-given.json"
_ATOM = r'[^\s"()\\*<>@\x00-\x1f\x7f]'
ID = rf"thread:[0-9a-f]{{16}}|{_ATOM}{{1,500}}@{_ATOM}{{1,500}}|notmuch-sha1-[0-9a-f]{{40}}"     # mail's ids.py
# The line from its quoted subject to the next one or its end. The subject and the names are the sender's words, and
# may hold a reference of their own; neither can hold a ", so each line is found whole and its last reference is Mail's
LINE = re.compile(r'Mail: "[^"\n]*" – ((?:(?!Mail: ")[^\n])*)')
REF = re.compile(rf"\((?:message )?({ID}), read it with mail_thread\)")


def refs(text):
    """The ids of the mails whose lines are in the text, in order"""
    found = (REF.findall(rest) for rest in LINE.findall(text or ""))
    return list(dict.fromkeys(ids[-1] for ids in found if ids))


def of_task(task):
    return "task:" + task.get("UID")


def of_pm(lst):
    return "pm:" + lst["id"]


def holder(number="", project=""):
    """Whose a session is: a project's PM's (its list's id) or a task's (its number); "" for neither"""
    if project:
        return "pm:" + project
    try:        # by its number alone: store.find would take one for the start of another task's UID
        found = numbering.find(number) if str(number or "").isdigit() else None
    except store.NotFound:
        found = None
    return of_task(found[2]) if found else ""


def every():
    try:
        kept = json.loads(GIVEN.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return kept if isinstance(kept, dict) else {}


def held(who):
    return every().get(who, []) if who else []


def passed(text):
    """What the calling Claude session hands on in the text: of what it was given itself"""
    mine = held(holder(os.environ.get("NIGHTDRIVE_TASK", ""), os.environ.get("NIGHTDRIVE_PM", "")))
    return [i for i in mine if i in text]


def note(who, text, before=""):
    """Keeps the mails given to who (of_task, of_pm) in the text, the user's or Claude's as the caller is
    (signal_emit.by); before: what stood there already, whose mails the user doesn't give now"""
    if not text or os.environ.get("NIGHTDRIVE_RULE_JOB"):
        return          # a rule's command (config/signals): its words may be a stranger's subject, not the user's
    if signal_emit.by() == "claude":
        new = passed(text)
    else:
        old = refs(before)
        new = [i for i in refs(text) if i not in old]
    if not new:
        return
    GIVEN.parent.mkdir(parents=True, exist_ok=True)
    with open(GIVEN.with_suffix(".lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        kept = every()
        had = kept.get(who, [])
        kept[who] = had + [i for i in new if i not in had]
        if kept[who] != had:
            store.write(GIVEN, json.dumps(kept, ensure_ascii=False, indent=1) + "\n")


def words(given):
    """The strings in a question's input, a line each: what Claude wrote in it"""
    if isinstance(given, dict):
        given = list(given.values())
    if isinstance(given, list):
        return "\n".join(words(x) for x in given)
    return given if isinstance(given, str) else ""


def answered(who, ask, chosen, said):
    """The user's answer to a session's question: their own words, not a choice of Claude's that names a mail"""
    note(who, "\n".join([*chosen, said or ""]), words(ask.get("input")))
