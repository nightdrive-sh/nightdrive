"""Mail's watches as rules (Dashboard #3763): each mail_watch is one rule in Nightdrive's rules.json, on mail.new.

    {"id": "mail-<watch id>", "app": "mail", "row": {id, query, sexp, prompt, to, created, deadline},
     "on": "mail.new", "if": [{"field": "watches", "op": "contains", "value": "mail-<watch id>"}],
     "do": [run `watch.py fire ID`], "once": true, "expires": deadline, "on_expire": [run `watch.py fire ID --timeout`]}

A notmuch query can't be said in a rule's field comparisons, and Access › Mail's blocked mail must stay out of it, so
the sender resolves it: signal_emit.py asks notmuch which watches each new message matches (matching(), the watch's
s-expression with the blocked mail left out) and puts their rule ids in mail.new's `watches`. A watch fires only on
mail announced after it began: the sender announces a message once, so mail that was there already never wakes it.

Once and only once: the rule is a row (rules_rows.py), so the runner claims it out of the file after the unlock and
before it acts, for its waking and its time-out alike: whichever is first acts, the other finds it gone. With the bus
down the sender starts the runner itself (run_here), and the claim still keeps it to one.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIGNALS = HERE.parents[2] / "config" / "signals"
sys.path.insert(0, str(SIGNALS))

import rules_rows  # noqa: E402
import rules_store  # noqa: E402

APP = "mail"
WATCH = HERE / "watch.py"
RUNNER = SIGNALS / "actions.py"


def rule_id(wid):
    return rules_rows.rule_id(APP, wid)


def fire_argv(wid, timeout=False):
    """What the rule runs: watch.py's fire, which writes the message from the row and the signal (NIGHTDRIVE_RULE,
    NIGHTDRIVE_SIGNAL). Not -I: watch.py imports its neighbours."""
    return ["python3", str(WATCH), "fire", wid] + (["--timeout"] if timeout else [])


def as_rule(row):
    rid = rule_id(row["id"])
    r = {"id": rid, "app": APP, "row": row, "on": "mail.new",
         "if": [{"field": "watches", "op": "contains", "value": rid}],
         "do": [{"type": "run", "argv": fire_argv(row["id"])}], "once": True, "by": "claude",
         "label": ("Mail watch: " + row["query"])[:rules_store.LABEL_MAX], "created": row["created"]}
    if row.get("deadline"):
        r["expires"] = row["deadline"]
        r["on_expire"] = [{"type": "run", "argv": fire_argv(row["id"], timeout=True)}]
    return r


def rules(now=None):
    """The watches' rules waiting now: not past their time-out (its runner has it), nor fired and waiting for the
    unlock (marked by the claim)."""
    now = time.time() if now is None else now
    return [r for r in rules_store.read() if r.get("app") == APP and r["row"].get("state") != "unlock"
            and (r.get("expires") is None or r["expires"] > now)]


def matching(mids, waiting=None, notmuch=None):
    """{message id: [rule ids]}: which watches each of these new messages wakes. One notmuch search per watch, and
    none with no watches or no news: the hook runs inside the fetch's lock."""
    waiting = rules() if waiting is None else waiting
    if not mids or not waiting:
        return {}
    import ids
    if notmuch is None:
        def notmuch(*args):
            return subprocess.run(["notmuch", *args], capture_output=True, text=True, check=True).stdout
    out = {}
    for r in waiting:
        try:
            found = notmuch("search", "--output=messages", "--query=sexp",
                            f"(and {r['row']['sexp']} {ids.messages(mids)})").split()
        except (subprocess.CalledProcessError, OSError) as e:
            print(f"mail watch {r['row']['id']}: {e}", file=sys.stderr)
            continue
        for m in found:
            out.setdefault(m.removeprefix("id:"), []).append(r["id"])
    return out


def signal(data):
    return {"v": 1, "t": "mail.new", "kind": "event", "src": "mail", "ts": time.time(), "data": data,
            "key": data.get("id", "")}


def run_here(rule, data):
    """The rule's runner started here, for a match the bus didn't take (it isn't running). In a unit of its own: the
    hook's service ends with the fetch, and the runner may wait for the unlock."""
    job = json.dumps({"rule": rule, "signal": signal(data), "why": "fired"}, ensure_ascii=False)
    argv = [sys.executable, "-I", str(RUNNER)]
    if shutil.which("systemd-run") and not os.environ.get("NIGHTDRIVE_RULES_DIRECT"):
        argv = ["systemd-run", "--user", "--quiet", "--collect", "--unit",
                f"nightdrive-rule-{rule['id']}-{os.urandom(3).hex()}", "--description",
                "Nightdrive rule: " + rule.get("label", rule["id"]), f"--setenv=NIGHTDRIVE_RULE_JOB={job}", "--", *argv]
    subprocess.Popen(argv, env={**os.environ, "NIGHTDRIVE_RULE_JOB": job}, stdin=subprocess.DEVNULL,
                     start_new_session=True)
