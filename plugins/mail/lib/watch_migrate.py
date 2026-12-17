"""The mail watches of before #3763 into the rules, at the first touch (watch.py's commands, the new-mail hook).

They were kept in mail-watch.json, checked by the hook, and their time-out was a `nightdrive schedule` row to Claude.
Each one still waiting becomes a rule (watch_rules.py) with its time-out as the rule's expiry, and its schedule row is
taken out of the rules in the same lock, so the time-out comes once, from the rule. The file is renamed *.migrated
under its own lock once the rules are written; a crash between adds nothing twice (a rule already there is kept).

The first fetch after an update may bring a watch's mail before mail.new's sender has a state of its own (its first
run only takes note), so each watch is checked here once the old way (changed since it began, not in its baseline):
a match is run at once (watch_rules.run_here), claimed as any firing is.
"""
import email.utils
import fcntl
import json
import os
import subprocess
import sys
import time

import ids
import watch_rules
from watch_rules import rules_rows

def old_path():
    """Read at each call, as rules_store's paths are: a test's HOME counts."""
    return os.path.expanduser("~/.local/state/nightdrive/mail-watch.json")


def schedule_old():
    return os.path.expanduser("~/.local/state/nightdrive/schedule.json")   # schedule's own, before #3762


def notmuch(*args):
    return subprocess.run(["notmuch", *args], capture_output=True, text=True, check=True).stdout


def row_of(w):
    return {"id": w["id"], "query": w["query"], "sexp": w["sexp"], "prompt": w["prompt"], "to": w.get("to"),
            "created": w.get("created") or int(time.time()), "deadline": w.get("deadline")}


def caught_up(w):
    """The first message that came for w since the hook last looked (the old check: changed since it began, dated
    since its window, not yours or a draft, not in its baseline), or None."""
    window = ids.string(f"lastmod:{w['rev']}.. date:@{w['since']}..")
    q = f"(and {w['sexp']} (not (tag sent)) (not (tag draft)) (infix {window}))"
    base = {m.removeprefix("id:") for m in w.get("baseline", [])}
    new = [m.removeprefix("id:") for m in notmuch("search", "--output=messages", "--query=sexp", q).split()]
    new = [m for m in new if m not in base]
    return new[0] if new else None


def data_of(mid):
    """mail.new's data for a message caught up here: what the message to Claude names."""
    found = json.loads(notmuch("show", "--format=json", "--body=false", "--entire-thread=false", "--query=sexp",
                               ids.message(mid)) or "[]")
    while isinstance(found, list) and found:
        found = found[0]
    h = found.get("headers", {}) if isinstance(found, dict) else {}
    name, addr = email.utils.parseaddr(h.get("From", ""))
    thread = notmuch("search", "--output=threads", "--query=sexp", ids.message(mid)).split()
    return {"from": addr or h.get("From", ""), "name": name, "subject": h.get("Subject", ""),
            "thread": thread[0] if thread else "", "id": mid}


def run(now=None, fire=None, disarm=None):
    """Moves the old file's watches in, if there is one → the rules added. fire(rule, data) runs a caught-up match
    (default watch_rules.run_here); disarm(row id) stops a time-out row's timer (default its systemd timer)."""
    old_file = old_path()
    if not os.path.exists(old_file):
        return []
    now = time.time() if now is None else now
    with open(old_file + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not os.path.exists(old_file):     # another touch moved it while this one waited
            return []
        try:
            with open(old_file, encoding="utf-8") as f:
                old = json.load(f).get("watches", [])
        except (OSError, ValueError, AttributeError):
            old = []
        live = [w for w in old if isinstance(w, dict) and w.get("id") and w.get("sexp")
                and not (w.get("deadline") and w["deadline"] <= now)]
        caught = {}
        for w in live:                       # notmuch before the rules' lock: nothing waits on it meanwhile
            try:
                caught[w["id"]] = caught_up(w)
            except (subprocess.CalledProcessError, OSError, KeyError) as e:
                print(f"mail watch {w['id']}: {e}", file=sys.stderr)
        added, rows_gone = [], []
        with rules_rows.locked_file(legacy={"schedule": schedule_old()}) as rules:
            have = {r.get("id") for r in rules}
            for w in live:
                if w.get("timeout_row"):
                    gone = rules_rows.rule_id("schedule", w["timeout_row"])
                    rules[:] = [r for r in rules if r.get("id") != gone]
                    rows_gone.append(w["timeout_row"])
                rule = watch_rules.as_rule(row_of(w))
                if rule["id"] not in have:
                    rules.append(rule)
                    added.append(rule)
        os.replace(old_file, old_file + ".migrated")
    for rid in rows_gone:
        (disarm or default_disarm)(rid)
    for rule in added:
        mid = caught.get(rule["row"]["id"])
        if mid:
            try:
                (fire or watch_rules.run_here)(rule, data_of(mid))
            except (subprocess.CalledProcessError, OSError) as e:
                print(f"mail watch {rule['row']['id']}: {e}", file=sys.stderr)
    return added


def default_disarm(rid):
    """The old time-out row's systemd timer: its rule is gone, so it would find nothing, but it needn't wait."""
    import timers
    timers.disarm(rules_rows.unit("schedule", rid))
