#!/usr/bin/env python3
"""A quick task that clears itself once its thing is dealt with (#4492): a mail put off with Later goes when you reply
in its thread. Its notification said which signal that is (x-nightdrive-clear: {topic, match}, the template's "clear",
config/signals/actions.py), and here it becomes a one-shot rule in Nightdrive's rules (rules_store.py), as Mail's
watches are: on that topic with those fields, run `tasks quick done --by auto ID`. Nothing polls.

The rule is "quick-<the quick task's id>", labelled "Quick task: TITLE" in `nightdrive rules list`. Clearing the quick
task by hand takes its rule away; the rule clearing it is gone by itself (once). Without Nightdrive's signals (a
Tasks without the desktop) a quick task just waits for its ✓.
"""

import sys
from pathlib import Path

SIGNALS = Path(__file__).resolve().parents[3] / "config" / "signals"
CLI = Path(__file__).resolve().parent / "cli.py"
LABEL = "Quick task: "


def _store():
    if str(SIGNALS) not in sys.path:
        sys.path.insert(0, str(SIGNALS))
    try:
        import rules_store
    except ImportError:
        return None
    return rules_store


def rule_id(qid):
    return "quick-" + qid


def arm(qid, title, clear):
    """The rule for a quick task with a clear: True once kept. Its problems (a topic the rules don't know) leave the
    quick task without one, never refused"""
    rs = _store()
    if rs is None or not clear or not clear.get("topic"):
        return False
    rule = {"id": rule_id(qid), "on": clear["topic"],
            "if": [{"field": k, "op": "eq", "value": v} for k, v in sorted((clear.get("match") or {}).items())],
            "do": [{"type": "run", "argv": [sys.executable, str(CLI), "quick", "done", "--by", "auto", "--", qid]}],
            "once": True, "by": "user", "label": (LABEL + title)[:rs.LABEL_MAX]}
    try:
        kept, bad = rs.add(rule)
    except (OSError, ValueError):
        return False
    if kept:
        rs.tell_bus()
    return kept is not None


def disarm(qid):
    """Its rule away, when it was cleared another way (by hand, Claude's tasks_quick_done)"""
    rs = _store()
    if rs is None:
        return False
    try:
        gone = rs.remove(rule_id(qid), why="its quick task was cleared")
    except (OSError, ValueError):
        return False
    if gone:
        rs.tell_bus()
    return bool(gone)


def armed(qid):
    rs = _store()
    return rs is not None and any(r["id"] == rule_id(qid) for r in rs.read())
