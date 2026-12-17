"""Claude's changes in a row as one notification (#3223). Seven tasks_add calls used to give seven rows with an Undo
each; now the changes one conversation makes in one area close together share a row, "Added 7 tasks", which updates
as they come and whose Undo undoes them all. The log keeps every change apart (changes.py), so recent_changes and
undo_change see and undo each one as before.

Which changes go together is changes.py's (changes.batch_for, under the log's lock): an entry's `batch` is the id of
its batch's first entry, the row's id. This module is the row: its text, and what its buttons run.
"""

import changes
from run import ToolError

LISTED = 4   # notices the row's body lists, newest last; the rest are "and N more"
LINE_MAX = 32   # characters of a line in the row (its title, each of its body's): one line of a card, not two (#3890)


def line(text, tail=""):
    """A notice cut to one line of the card, its end an ellipsis, and the tail after it ("(2×)")."""
    room = LINE_MAX - len(tail)
    return (text if len(text) <= room else text[:room - 1].rstrip() + "…") + tail


def grouped(members):
    """The batch's notices, each once in the order it first came, with how many times: the same task changed twice
    is one line, "(2×)", not two the same (#3890)."""
    counts = {}
    for m in members:
        counts[m["notice"]] = counts.get(m["notice"], 0) + 1
    return list(counts.items())


def summary(members):
    """The row's line for these changes: one (or the same one again) is its own notice; more of one tool say it with
    the tool's `notice_many` ("Added {count} tasks"), else how many changes in which area ("3 changes in Tasks"). The
    area's name, not the tools': a batch may mix them (a task added, another marked done). Counted as the body lists
    them, so a task changed twice is one."""
    notices = grouped(members)
    if len(notices) == 1:
        return line(notices[0][0])
    count = str(len(notices))
    many = members[-1].get("many")
    if isinstance(many, str) and "{count}" in many and len({m.get("tool") for m in members}) == 1:
        return many.replace("{count}", count)
    import areas   # only now: a single change needs no names
    return f"{count} changes in {areas.name(members[-1].get('area') or 'nightdrive')}"


def listing(members):
    """The row's body for a batch: what each change was, the last few, so the user sees what Undo takes back."""
    notices = grouped(members)
    if len(notices) < 2:
        # One change (or the same one again): the title is its notice, cut; the body has it whole once
        whole = notices[0][0] if notices and len(notices[0][0]) > LINE_MAX else ""
        return "\n".join(filter(None, [whole, f"({len(members)} changes)" if len(members) > 1 else ""]))
    lines = [line(n, f" ({times}×)" if times > 1 else "") for n, times in notices[-LISTED:]]
    if len(notices) > LISTED:
        lines.insert(0, f"…and {len(notices) - LISTED} more")
    return "\n".join(lines)


def row(members):
    """(summary, body, action) of the batch's row as its changes stand: Undo for those still in place, else
    "Undid: …" with Redo. One Claude undid by itself (undo_change) leaves the rest's Undo, and says so."""
    done = [m for m in members if m["state"] == "done"]
    if not done:
        return f"Undid: {summary(members)}", listing(members), "redo"
    body = listing(done)
    if len(done) < len(members):
        body = "\n".join(filter(None, [body, f"({len(members) - len(done)} undone already)"]))
    return summary(done), body, "undo"


def targets(members, action):
    """The entries a button runs on, in the order that puts things back: an undo newest first (the volume set
    three times goes back to where it was before the first), a redo oldest first."""
    if action == "undo":
        return [m for m in reversed(members) if m["state"] == "done"]
    return [m for m in members if m["state"] == "undone"]


def perform(lead, action, one):
    """Undo or redo the batch: one(entry_id, action) on each target (undo.perform, with its cards and checks).
    The first that fails stops it with its ToolError; those before it stay undone, and Try again runs the rest."""
    todo = targets(changes.batch(lead), action)
    if not todo:
        raise ToolError(f"Change {lead}: nothing left to {action}.")
    for entry in todo:
        one(entry["id"], action)


def ids(members):
    """The batch's change ids as the retired row names them: "change 5", "changes 5–11"."""
    first, last = members[0]["id"], members[-1]["id"]
    return f"change {first}" if first == last else f"changes {first}–{last}"
