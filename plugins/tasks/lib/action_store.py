#!/usr/bin/env python3
"""A project's actions (#5011, #5012): what it needs run by hand (build the app, publish the website to staging, to
production), kept on this computer alone, as a project's folder is: a command holds this machine's paths.

    actions.json (~/.config/nightdrive/tasks): {actions: [ACTION, …], builds_moved: [checkout, …]}

in the menu's order. An ACTION:
    id        its own, for its log, its state and a rename
    list      its project (list id); "" for a build, which shows in the projects whose tasks land in its repo
    kind      command: run with bash in the background (action_run.py), or in a terminal (terminal: true)
              claude: an instruction a Claude session of its own carries out (action_claude.py)
              build: a repo's build (build.py, #4393), which takes in the tasks landed since the last one
    name, command (claude: instruction), dir ("" for the project's folder; HOST:PATH on another computer), group (the menu's section), icon (Lucide)
    confirm   asked before every run, whoever starts it (action_gate.py): a deploy to production
    show_result       what it printed is what it was run for (a list, a report): Tasks opens it when it ends (#5050)
    checkout, log     a build's: its repo, and the file its output goes to ("" for build.py's own)

This file keeps them: the file, what may be in it, and each change's undo. How one stands is action_state.py's.

Builds had a file of their own until #5012, builds.json. Each of its builds is moved in once (builds_moved says which
were, so one removed since doesn't come back), and the file is left as it was: an older Tasks still reads it.
"""

import json
import os
import re
import secrets
from pathlib import Path

import remote
import store

CONFIG = store.CONFIG / "actions.json"
BUILDS = store.CONFIG / "builds.json"       # the builds before #5012
COMMAND, CLAUDE, BUILD = KINDS = ("command", "claude", "build")
NAME_MAX = 60
GROUP_MAX = 40
ICON = re.compile(r"[a-z0-9][a-z0-9-]{0,47}")
ID = re.compile(r"[0-9a-f]{8}")     # new_id's
TEXTS = ("id", "list", "name", "command", "instruction", "dir", "group", "icon", "checkout", "log")
SWITCHES = ("confirm", "terminal", "show_result")


# The file

def peek(path):
    """A file's object for a look, {} for none or a broken one: a change reads it with store.read_json, which stops"""
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def known(a):
    return isinstance(a, dict) and bool(a.get("id")) and a.get("kind") in KINDS


def rows(data):
    got = data.get("actions")
    return [a for a in got if known(a)] if isinstance(got, list) else []


def every_row(data):
    """The file's list for a change to it, with what this Tasks doesn't know (a newer one's kind, an entry written by
    hand) in its place: it is written back as it was"""
    got = data.get("actions", [])
    if not isinstance(got, list):
        raise ValueError(f"{CONFIG} is broken: nothing was changed. Mend it, or move it away to start it again.")
    return list(got)


def place(every, aid):
    """Where in every an action is, None when it isn't"""
    return next((i for i, a in enumerate(every) if known(a) and a["id"] == aid), None)


def whole(a):
    """An action with every field there"""
    return {"kind": a["kind"], **{k: str(a.get(k) or "") for k in TEXTS}, **{k: bool(a.get(k)) for k in SWITCHES}}


def load():
    """Every action on this computer, the builds of before moved in"""
    data = peek(CONFIG)
    if unmoved(data):
        try:
            data = move_builds()
        except (OSError, ValueError):
            pass        # a broken actions.json, or no room: left as it is, and tried again at the next look
    return [whole(a) for a in rows(data)]


def unmoved(data):
    """{checkout: build} of builds.json's not moved in yet"""
    had = data.get("builds_moved")
    had = had if isinstance(had, list) else []
    return {top: b for top, b in peek(BUILDS).items()
            if isinstance(b, dict) and b.get("command") and top not in had}


@store.locked()
def move_builds():
    data = store.read_json(CONFIG)
    every = every_row(data)
    for top, b in unmoved(data).items():
        if not any(known(a) and a["kind"] == BUILD and a.get("checkout") == top for a in every):
            every.append(build_of(top, str(b.get("name") or Path(top).name), b["command"], str(b.get("log") or "")))
        data["builds_moved"] = [*(data.get("builds_moved") or []), top]
    return save(data, every)


def save(data, every):
    data = {**data, "actions": every}
    store.write(CONFIG, json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    return data


def new_id():
    return secrets.token_hex(4)


def by_id(aid):
    return next((a for a in load() if a["id"] == aid), None)


# The builds (build.py's)

def build_of(top, name, command, log):
    return whole({"id": new_id(), "kind": BUILD, "name": name, "command": command, "checkout": top, "log": log})


def builds():
    """{checkout: its build's action}"""
    return {a["checkout"]: a for a in load() if a["kind"] == BUILD and a["checkout"]}


def put_build(top, name, command, log):
    """A repo's build made, or changed with the rest of its action kept"""
    load()      # the old file's moved in first, or it would come in beside this one
    with store.locked():
        data = store.read_json(CONFIG)
        every = every_row(data)
        mine = next((a for a in every if known(a) and a["kind"] == BUILD and a.get("checkout") == top), None)
        if mine:
            mine.update(name=name, command=command, log=log)
        else:
            every.append(build_of(top, name, command, log))
        save(data, every)


# What may be in one

def checked(a):
    """The action as it may be kept, or ValueError saying what is wrong"""
    a = whole(a)
    for k in ("name", "group", "icon"):
        a[k] = " ".join(a[k].split())
    for k in ("command", "instruction", "dir"):
        a[k] = a[k].strip()
    if not a["name"] or len(a["name"]) > NAME_MAX:
        raise ValueError(f"An action needs a name, at most {NAME_MAX} characters.")
    if len(a["group"]) > GROUP_MAX:
        raise ValueError(f"A group is at most {GROUP_MAX} characters.")
    if a["icon"] and not ICON.fullmatch(a["icon"]):
        raise ValueError(f"No icon {a['icon']!r}: a Lucide icon's name (rocket, globe).")
    if a["kind"] == CLAUDE:
        a["command"] = ""
        if not a["instruction"]:
            raise ValueError("A Claude action needs its instruction (--ask 'Publish to staging and check the page').")
        if a["terminal"]:
            raise ValueError("Only a command runs in a terminal: a Claude action has a session.")
        if a["show_result"]:
            raise ValueError("Only a command has a result to show: a Claude action's report is on its task.")
    else:
        a["instruction"] = ""
        if not a["command"]:
            raise ValueError("An action needs its command (--cmd 'make deploy'), or Claude's instruction (--ask TEXT).")
        if a["kind"] == BUILD and a["terminal"]:
            raise ValueError("A build runs in the background.")
        if a["terminal"] and a["show_result"]:
            raise ValueError("One run in a terminal has its result there: --show-result is for one run in the background.")
    return a


def folder(given, base):
    """An action's folder as it is kept: "" for the project's, else a whole path (a relative one is in the project's).
    In a project whose folder is on another computer it is one there: HOST:PATH, which the caller looks at"""
    given = (given or "").strip()
    if not given or remote.parse(given):
        return given
    there = remote.parse(base)
    if there:
        host, path = there
        return remote.join(host, given if given.startswith("~") else os.path.normpath(os.path.join(path, given)))
    full = os.path.expanduser(given)
    if not os.path.isabs(full):
        if not base:
            raise ValueError(f"{given} isn't a whole path, and the project has no folder on this computer.")
        full = os.path.join(base, full)
    if not os.path.isdir(full):
        raise ValueError(f"No such folder: {given}")
    return os.path.normpath(full)


# Changes, each answering the action and the token its undo takes

def token(was, now, at):
    return json.dumps({"was": was, "now": now, "at": at}, ensure_ascii=False)


def put(action, was=None):
    """An action kept: new (was None), or in the place of was, as it was read. Returns (action, undo token)"""
    action = checked(action)
    with store.locked():
        data = store.read_json(CONFIG)
        every = every_row(data)
        at = place(every, action["id"])
        if was is not None and (at is None or whole(every[at]) != was):
            raise ValueError(f"{was['name']} was changed meanwhile: look at it again.")
        at = len(every) if at is None else at
        every[at:at + 1] = [action]
        save(data, every)
    return action, token(was, action, at)


def remove(action):
    """Returns the undo token"""
    with store.locked():
        data = store.read_json(CONFIG)
        every = every_row(data)
        at = place(every, action["id"])
        if at is None:
            raise ValueError(f"{action['name']} is gone already.")
        del every[at]
        save(data, every)
    return token(action, None, at)


def read_token(text):
    """(was, now, at) of a change"""
    try:
        t = json.loads(text)
        was, now, at = (checked(t["was"]) if t["was"] else None), (whole(t["now"]) if t["now"] else None), int(t["at"])
        if not (was or now)["id"] or was and now and was["id"] != now["id"]:
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ValueError("That isn't an action's undo.") from None
    return was, now, at


def undo(text):
    """A change taken back: the action as it was before. Refused when it isn't as the change left it"""
    was, now, at = read_token(text)
    aid = (was or now)["id"]
    with store.locked():
        data = store.read_json(CONFIG)
        every = every_row(data)
        i = place(every, aid)
        if (whole(every[i]) if i is not None else None) != now:
            raise ValueError("The action has changed since, so the undo would lose that: nothing was changed.")
        if i is None:
            every.insert(max(0, at), was)
        else:
            every[i:i + 1] = [was] if was else []
        save(data, every)
    return was or now
