#!/usr/bin/env python3
"""`tasks action` (#5012): a project's actions listed, run, added, changed and removed. Claude's tools run it too
(../mcp.json): --card, --asks and --undo are theirs."""

import json
import os

import action_gate
import action_log
import action_new
import action_state
import action_store
import build
import folders
import handoff
import own_list
import remote
import store

RUNS = "Runs"           # the card's rows: what allowing it would do
TELLS = "Tells Claude"
WHERE = "In"


def project(a):
    if a.project:
        return store.find_list(a.project)
    mine = own_list.of_caller()
    if not mine:
        raise ValueError("Which project? tasks action PROJECT …")
    return store.find_list(mine)


# A session on another computer (remote_calls.py)

def there(x, lst, host):
    """Whether an action runs on host"""
    where = remote.parse(action_state.folder(x, lst)) if lst or x["dir"] else None
    return bool(where) and where[0] == host


def may(lst, *actions):
    """A session on another computer sets and runs only what runs on that computer (#5024): never a command that a
    click would run on this one. Nor does it see the others, whose last lines may hold anything (listing)"""
    host = handoff.asked_from()
    for x in actions if host else ():
        if x and not there(x, lst, host):
            raise ValueError(f"{x['name']} doesn't run on {host}: a session there sets and runs only actions that do, "
                             "in a project whose folder is there.")


def seen(actions, lists):
    host = handoff.asked_from()
    return [x for x in actions if there(x, lists.get(x["list"]), host)] if host else actions


# Listing

def listing(a):
    loaded = store.load()
    if a.project:
        lst = store.find_list(a.project)
        rows = [action_state.row(x, lst, loaded)
                for x in seen(action_state.of_project(lst, loaded), {lst["id"]: lst})]
        return {"project": lst["name"], "actions": rows} if a.json else text(rows) or \
            f"{lst['name']} has no actions: tasks action {lst['name']!r} --add NAME --cmd CMD."
    lists = {l["id"]: l for l in store.lists()}
    rows = [action_state.row(x, lists.get(x["list"]), loaded) for x in seen(action_store.load(), lists)
            if x["kind"] == action_store.BUILD or x["list"] in lists]
    return {"actions": rows} if a.json else text(rows, True) or "No actions: tasks action PROJECT --add NAME --cmd CMD."


def said(r):
    """How one stands, in a few words"""
    new = f"{len(r['new'])} new" if r.get("new") else ""
    last = r["last"]
    at = build.shown(last["at"]) if last and last["at"] else ""
    if r["running"]:
        how = "waits for your answer" if r.get("asks") else f"running since {build.shown(r['running']['at'])[11:]}"
        how += f" (#{r['number']})" if r.get("number") else ""
    elif not last:
        how = "" if new else "not run yet"
    elif last.get("lost"):
        how = f"cut off {at}"
    elif last["ok"] is None:
        how = f"#{r['number']}, {at}"
    else:
        how = f"ok {at}" if last["ok"] else f"failed {at} (exit {last['code']})" + (f": {r['log']}" if r["log"] else "")
    return ", ".join(x for x in (new, how) if x)


def text(rows, projects=False):
    out, head = [], None
    for r in sorted(rows, key=lambda r: ((r["project"] or r.get("repo", "")).lower() if projects else "",
                                         r["group"].lower())):
        under = " · ".join(x for x in ((r["project"] or r.get("repo", "")) if projects else "", r["group"]) if x)
        if under != head and (under or head):
            out += ([""] if out else []) + ([under] if under else [])
        head = under
        marks = [r["kind"]] * (r["kind"] != action_store.COMMAND) + ["asks first"] * r["confirm"]
        out.append("  " + r["name"] + (f" ({', '.join(marks)})" if marks else "") + f"  {said(r)}")
    return "\n".join(out)


# Changes

def given(a, was, lst):
    """The action the options make of was (a new one's defaults, or the one changed)"""
    new = dict(was)
    if a.cmd is not None and a.ask is not None:
        raise ValueError("An action is either a command (--cmd) or Claude's instruction (--ask).")
    if a.ask is not None or a.terminal:
        new["show_result"] = False      # neither has one, unless it is asked for here: then checked says so
    if a.ask is not None:
        if was["kind"] == action_store.BUILD:
            raise ValueError("A build runs its command.")
        new.update(kind=action_store.CLAUDE, instruction=a.ask, terminal=False)
    if a.cmd is not None:
        new.update(command=a.cmd, kind=was["kind"] if was["kind"] == action_store.BUILD else action_store.COMMAND)
    for k in ("group", "icon", "confirm", "terminal", "show_result"):
        if getattr(a, k) is not None:
            new[k] = getattr(a, k)
    if a.name is not None:
        new["name"] = a.name
    if a.dir is not None:
        if was["kind"] == action_store.BUILD:
            raise ValueError("A build runs in its repo's checkout.")
        if a.dir != was["dir"]:
            new["dir"] = action_store.folder(a.dir, folders.folder(lst))
    new = action_store.checked(new)
    # A name kept isn't asked about: two repos' builds may be called alike (TestFlight), and each is changed by its id
    for x in action_state.of_project(lst) if a.add is not None or new["name"] != was["name"] else []:
        if x["id"] != new["id"] and x["name"].lower() == new["name"].lower():
            raise ValueError(f"{lst['name']} has an action called {x['name']} already: --edit changes it.")
    return new


def named(a, lst):
    """(was, name) for --add (None), --edit, or --set: the one so called, else a new one"""
    if a.add is not None:
        return None, a.add
    ref = a.edit if a.edit is not None else a.set
    try:
        return action_state.find(lst, ref), ref
    except ValueError:
        if a.edit is not None or any(x["name"].lower() == ref.lower() for x in action_state.of_project(lst)):
            raise
        return None, ref


def wanted(a, lst):
    """(was, new) of --add, --edit or --set"""
    was, name = named(a, lst)
    base = was or action_store.whole({"kind": action_store.COMMAND, "id": action_store.new_id(), "list": lst["id"], "name": name})
    new = given(a, base, lst)
    may(lst, was, new)
    if handoff.asked_from() and any(new[k] != base[k] for k in ("command", "instruction", "dir")):
        # What a session there made runs there, also once the project's folder is moved here or to another computer
        new["dir"] = new["dir"] or folders.folder(lst)
    return was, new


def change(a, lst):
    was, new = wanted(a, lst)
    if was:
        action_gate.keep(was, new)
    far = remote.parse(new["dir"])
    if far and not (was and was["dir"] == new["dir"]):      # its full path there, or ValueError: no such folder
        new["dir"] = remote.join(far[0], remote.check(new["dir"])["dir"])
    new, token = action_store.put(new, was)
    r = action_state.row(new, lst, store.load())
    return dict(r, undo=token, made=was is None) if a.json else f"{'Changed' if was else 'Added'}: {new['name']}"


def remove(a, lst):
    action = action_state.find(lst, a.remove)
    may(lst, action)
    action_gate.keep(action, None)
    if action_state.row(action, lst, store.load())["running"]:
        raise ValueError(f"{action['name']} runs now: remove it once it has ended.")
    token = action_store.remove(action)
    action_state.forget(action)
    return {"removed": action["name"], "project": lst["name"], "undo": token} if a.json else f"Removed: {action['name']}"


def run(a, lst):
    action = action_state.find(lst, a.run)
    may(lst, action)
    as_shown(action, lst, a.shown)
    action_gate.ask(action, a.yes, a.json)
    action_state.start(action, lst)
    r = action_state.row(action, lst, store.load())
    if a.json:
        return r
    return f"{action['name']} started" + (f": #{r['number']}" if r.get("number") else
                                          f", its output in {r['log']}" if r["log"] else "")


# Claude's card

def facts(action, lst):
    out = {TELLS: action["instruction"]} if action["kind"] == action_store.CLAUDE else {RUNS: action["command"]}
    return {**out, WHERE: action_state.folder(action, lst) or "(the project has no folder here)"}


def as_shown(action, lst, window=None):
    """The run Claude's card allowed, or the window's question showed (--shown), is the one that starts: refused when
    the action was changed under it"""
    try:
        shown = json.loads(os.environ.get("NIGHTDRIVE_MCP_CARD") or window or "{}")
    except ValueError:
        shown = {}
    now = facts(action, lst)
    if isinstance(shown, dict) and any(k in (RUNS, TELLS, WHERE) and now.get(k) != v for k, v in shown.items()):
        raise ValueError(f"{action['name']} was changed meanwhile: it wasn't run.")


def card(a, lst):
    """What the card of a run, a change or a removal shows besides the call's own arguments"""
    host = handoff.asked_from()
    return {**({"Asked by": f"A session on {host}"} if host else {}), **card_rows(a, lst)}


def card_rows(a, lst):
    if a.run is not None:
        action = action_state.find(lst, a.run)
        may(lst, action)
        out = {"Project": lst["name"], "Action": action["name"], **facts(action, lst)}
        if action["kind"] == action_store.BUILD:
            new = build.status(action["checkout"], action)["new"]
            out["Takes in"] = ", ".join(f"#{t['number']}" for t in new) or "nothing new"
        return out
    if a.remove is not None:
        action = action_state.find(lst, a.remove)
        return {"Project": lst["name"], "Action": action["name"], **facts(action, lst)}
    was, new = wanted(a, lst)
    out = {"Project": lst["name"], "Change": f"{was['name']} changed" if was else "A new action", **facts(new, lst)}
    if was and facts(was, lst) != facts(new, lst):
        out["Was"] = was["command"] or was["instruction"]
    if was and was["confirm"] and not new["confirm"]:
        out["Asks first"] = "no longer"
    return out


def asks(a, lst):
    """Claude's change asks on screen when it changes what a click on the action would do, or drops its question"""
    was, new = wanted(a, lst)
    quiet = was and all(was[k] == new[k] for k in was if k not in ("group", "icon", "confirm", "show_result")) \
        and not (was["confirm"] and not new["confirm"])
    return "no" if quiet else "yes"


def logged(a):
    """(action, project) of --log. Without a project, an action's id: the window's, which has it from a notification"""
    if not a.project and not handoff.asked_from():
        action = action_store.by_id(a.log)
        if action:
            return action, next((l for l in store.lists() if l["id"] == action["list"]), None)
        if action_store.ID.fullmatch(a.log):        # its notification was left till after
            raise ValueError("That action has been removed, and its output with it.")
    lst = project(a)
    return action_state.find(lst, a.log), lst


def log(a):
    r = action_state.row(*logged(a), store.load())
    if not r["log"]:
        raise ValueError(f"{r['name']} keeps no log" + (f": tasks thread {r['number']}." if r.get("number") else "."))
    if a.json:
        # Just started: its runner hasn't begun the log, which has the last run's still
        early = r["running"] and not r["running"].get("pid")
        said, cut = ("", False) if early else action_log.read(r["log"], r["command"])
        return {**r, "output": said, "cut": cut}
    try:
        with open(r["log"], encoding="utf-8", errors="replace") as f:
            return f.read().rstrip("\n")
    except FileNotFoundError:
        raise ValueError(f"{r['name']} hasn't been run yet.") from None


def cmd_action(a):
    if a.undo is not None:
        was, now, _ = action_store.read_token(a.undo)
        if now:
            action_gate.keep(now, was)
        out = action_store.undo(a.undo)
        return {"restored": out["name"]} if a.json else f"Put back as it was: {out['name']}"
    changes = [x for x in (a.add, a.edit, a.set) if x is not None]
    if len(changes) + sum(x is not None for x in (a.run, a.remove, a.log)) + a.new > 1:
        raise ValueError("One thing at a time: --new, --add, --edit, --run, --remove or --log.")
    if a.new:
        r = action_new.start(project(a))
        return r if a.json else f"Claude plans it with you: #{r['number']}"
    if changes or a.run is not None or a.remove is not None:
        lst = project(a)
        if a.card:
            return card(a, lst)
        if a.asks:
            return asks(a, lst)
        return change(a, lst) if changes else run(a, lst) if a.run is not None else remove(a, lst)
    if a.log is not None:
        return log(a)
    if any(getattr(a, k) is not None for k in ("name", "cmd", "ask", "dir", "group", "icon", "confirm", "terminal",
                                        "show_result")):
        raise ValueError("Which action? --add NAME makes one, --edit NAME changes one.")
    return listing(a)


def add_commands(command):
    import argparse
    c = command("action", cmd_action)
    c.add_argument("--new", action="store_true", help="a new action planned with Claude, on a task of its own")
    c.add_argument("--add", metavar="NAME", help="a new action: --cmd or --ask, and the rest")
    c.add_argument("--edit", metavar="NAME", help="change one: what is given of --name, --cmd, --ask and the rest")
    c.add_argument("--set", metavar="NAME", help="--edit the one so called, else --add it")
    c.add_argument("--run", metavar="NAME", help="run it, in the background")
    c.add_argument("--remove", metavar="NAME")
    c.add_argument("--log", metavar="NAME", help="its last run's output")
    c.add_argument("--name", help="with --edit: its new name")
    c.add_argument("--cmd", help="its command, run with bash")
    c.add_argument("--ask", metavar="TEXT", help="Claude's instruction, in a command's place: a session carries it out")
    c.add_argument("--dir", help="the folder it runs in (default, and with \"\": the project's)")
    c.add_argument("--group", help="the menu's section it goes under")
    c.add_argument("--icon", help="a Lucide icon's name")
    yes_no = argparse.BooleanOptionalAction
    c.add_argument("--confirm", action=yes_no, default=None, help="ask before every run")
    c.add_argument("--terminal", action=yes_no, default=None, help="run it in a terminal window")
    c.add_argument("--show-result", action=yes_no, default=None, help="what it prints is what it is run for: Tasks opens it when it ends")
    c.add_argument("--yes", action="store_true", help="with --run: one that asks first, without asking")
    c.add_argument("--card", action="store_true", help=argparse.SUPPRESS)
    c.add_argument("--shown", help=argparse.SUPPRESS)
    c.add_argument("--asks", action="store_true", help=argparse.SUPPRESS)
    c.add_argument("--undo", help=argparse.SUPPRESS)
    c.add_argument("project", nargs="?", default="")
