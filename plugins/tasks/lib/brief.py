"""The short form of `tasks list --json --brief` (tasks_list's brief, #4717): an overview of a big list for a project
manager. The whole row (cli.row) carries some 600 characters besides its note (ids, the session's uuid, the last line
whole and the one before it, dates, order, seen, outside …), so a project's 160 open tasks came to over 100 000
characters with no note at all, past what Claude Code takes from a tool: it put the answer in a file and the PM
couldn't read its own list.

A short row keeps what shows where a task stands, what waits for the user (Needs you) and what runs:

    number, title (cut), list (when the listing has more than one), parent (its number), due, priority, kind, waiting,
    ready, plan_ready, accepted, waits_for, steps (the open steps' texts), land (the Land button's word: its branch
    waits), uncommitted (how many files wait for a commit), run (its session inside Tasks: working, asks, permission,
    queued; background when its turn ended and Claude goes on by itself once an agent or a command it left running
    ends; replied when its reply isn't read yet, failed, stopped), last (its last line, cut)

Only what is set: false, empty and none are left out, so a task with nothing going on is its number, title and due.
The number names it to every other tool (tasks_get, tasks_edit, tasks_done …), so the row has no id. Nor overdue: due
and the answer's now tell it (a day before today, or a time past now), and it cost 16 characters on each late task, a
list's share growing by itself each day (#5476)."""

import background_work

TITLE_CHARS = 80        # most titles whole (the PM's list: 82 on average); tasks_get has a long one whole
LAST_CHARS = 100        # the last line's start: enough to tell what the session did or asks
STEP_CHARS = 80         # each open step's text


def cut(text, most):
    text = " ".join((text or "").split())
    if most is None or len(text) <= most:
        return text
    return text[:most].rstrip() + "…" if most > 0 else ""


def run_state(st, seen_mark, goes_on=False):
    """A session's state inside Tasks (runs.state) in a word, "" when there's nothing to tell: a turn running
    (working, or waiting on the user: asks, permission), a message queued for it, or how its last turn ended. A reply
    the user has read (seen.py's mark after its end) is no longer news, as in the window's Needs you (Status.js)."""
    if not st:
        return ""
    if st.get("running"):
        ask = st.get("ask")
        return "working" if not ask else "asks" if ask.get("tool") == "AskUserQuestion" else "permission"
    if st.get("queued"):
        return "queued"
    status = st.get("status")
    if status == "error":
        return "failed"
    if status == "cancelled":
        return "stopped"
    if goes_on:
        return "background"
    if status == "done":
        read = seen_mark and (seen_mark.get("at") or 0) >= (st.get("at") or 0)
        return "" if read else "replied"
    return ""


def goes_on(r, st):
    """Whether Claude goes on by itself, as the window's row has it (Status.state's background)"""
    return bool(st and st.get("waits")) and not background_work.FINISHED.match(r.get("last") or "") \
        and not any(r.get(k) for k in ("waiting", "ready", "plan_ready", "to_land"))


def row(r, numbers, states, last_chars=LAST_CHARS, with_list=True):
    """A cli.row() cut to its short form. numbers: {uid: number} to name the parent by; states: states_of()"""
    st = states.get(r.get("session") or "") if r.get("session") else None
    parent = r.get("parent") or ""
    out = {
        "number": r.get("number"),
        "title": cut(r.get("title"), TITLE_CHARS),
        "list": r.get("list") if with_list else "",
        "parent": numbers.get(parent, parent) if parent else "",
        "due": r.get("due") or "",
        "priority": r.get("priority"),
        "kind": r.get("kind"),
        "done": r.get("done"),
        "waiting": r.get("waiting"),
        "ready": r.get("ready"),
        "plan_ready": r.get("plan_ready"),
        "accepted": r.get("accepted"),
        "waits_for": r.get("waits_for"),
        "steps": [cut(s["text"], STEP_CHARS) for s in r.get("steps") or [] if not s.get("done")],
        "land": r.get("land_word") if r.get("to_land") else "",
        "uncommitted": (r.get("uncommitted") or {}).get("count") or 0,
        "run": run_state(st, r.get("seen"), goes_on(r, st)),
        "last": cut(r.get("last") or "", last_chars),
    }
    return {k: v for k, v in out.items() if v not in (None, "", False, [], 0) or k == "number"}


def states_of(full):
    """runs.state() of each session the rows name that has run inside Tasks (its SID.json): not runs.every(), which
    reads every session there ever was"""
    import runs
    sids = {r["session"] for r in full if r.get("session")}
    return {sid: runs.state(sid) for sid in sids if runs.files(sid)["spec"].exists()}


def rows(full, loaded, states, last_chars=None, with_list=True):
    """Every row in its short form. loaded: store.load()'s (list, path, task) for the parents' numbers; a parent in
    another list than the one listed is looked up (once each)"""
    import numbering
    import store
    numbers = {t.get("UID"): numbering.number(t) for _, _, t in loaded}
    for uid in {r.get("parent") for r in full} - set(numbers) - {"", None}:
        try:
            numbers[uid] = numbering.number(store.find(uid)[2])
        except store.NotFound:
            pass
    most = LAST_CHARS if last_chars is None else max(0, last_chars)
    return [row(r, numbers, states, most, with_list) for r in full]


class Compact(dict):
    """An answer cli.py prints on one line, without the indent: a big list's overview, its size what matters"""


def answer(now, view, lst, lists, full, loaded, last_chars=None):
    """list --json --brief's answer: cli.cmd_list's, with the lists as name and open count, and the rows short"""
    return Compact(now=now.strftime("%Y-%m-%dT%H:%M"), view=view, list=lst["name"] if lst else None,
                   lists=[{"name": l["name"], "open": l["open"]} for l in lists], count=len(full),
                   tasks=rows(full, loaded, states_of(full), last_chars, not lst))
