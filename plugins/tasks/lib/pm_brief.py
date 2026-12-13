"""Where a project stands, for a new project manager's session (pm.py, #3940): a new session knows nothing of the one
before it, and the user starts one when the old account's limit is reached, mid-work. So its first turn comes with a
short account of the project, made from the tasks themselves (their sessions, what waits for the user, what is due)
and the previous session's last reply, with its transcript for the rest.

It goes into the session's system prompt, kept with its settings (runs.remember), not into the conversation: the
pane's thread shows what the user wrote first, and the account, dated, stays the same on every turn: each
gives the whole system prompt again (system_prompt.py), and one that changed would be read uncached."""

from datetime import datetime

import ics
import numbering
import order
import runs
import store
import track
import when
import work

OPEN_MAX = 25           # the other open tasks named; the rest are a count (`tasks list` has them)
TITLE_CHARS = 100
LAST_CHARS = 2000       # of the previous session's last reply


def cut(text, most):
    text = " ".join(text.split())
    return text if len(text) <= most else text[:most - 1] + "…"


def line(n, task, more=""):
    return f"- #{n} {cut(task.get('SUMMARY') or '(no title)', TITLE_CHARS)}" + (f": {more}" if more else "")


def tasks_part(lst, now):
    """Running and started sessions, what waits for the user, what is due or late, then the other open ones in the
    user's order (top-level, with the number of tasks inside each)"""
    rows = sorted(((t, numbering.number(t)) for _, _, t in store.load(lst) if not store.is_done(t)),
                  key=lambda r: (order.rank(r[0]), order.key(r[0])))
    inside = {}
    for t, _ in rows:
        if work.parent(t):
            inside[work.parent(t)] = inside.get(work.parent(t), 0) + 1
    running, started, waiting, due, named = [], [], [], [], set()
    for t, n in rows:
        sid = t.get(work.SESSION)
        if sid and runs.running(sid):
            running.append(line(n, t, "asks the user in its thread" if runs.asking(sid) else "a turn runs"))
        elif sid:
            started.append(line(n, t, cut(work.last_line(t), 160) or "nothing said yet"))
        if track.waiting(t):
            waiting.append(line(n, t, cut(track.waiting(t), 200)))
        at = t.time("DUE")
        is_due = at is not None and (at <= now.date() if ics.is_date(at) else at <= now)
        if is_due:
            due.append(line(n, t, when.label(at, now)))
        if sid or track.waiting(t) or is_due:
            named.add(t.get("UID"))     # named above: not again among the others
    rest = [(t, n) for t, n in rows if not work.parent(t) and t.get("UID") not in named]
    out = []
    for title, part in (("Running inside Tasks", running), ("Started (a session, no turn running)", started),
                        ("Waiting for the user", waiting), ("Due today or late", due)):
        if part:
            out.append(f"{title}:\n" + "\n".join(part))
    if rest:
        shown = [line(n, t, f"{inside[t.get('UID')]} tasks inside" if inside.get(t.get("UID")) else "")
                 for t, n in rest[:OPEN_MAX]]
        more = f" (the first {OPEN_MAX} of {len(rest)}, in the user's order)" if len(rest) > OPEN_MAX else ""
        out.append(f"Other open tasks{more}:\n" + "\n".join(shown))
    return out or ["No open tasks."]


def previous_part(sid, ended):
    """The previous session's last reply and where its transcript is; [] without one"""
    path = work.transcript(sid) if sid else None
    if not path:
        return []
    said = [l["text"] for l in work.reader().whole(path) if l["role"] == "assistant" and l["kind"] == "text"]
    last = said[-1].strip() if said else ""
    if len(last) > LAST_CHARS:
        last = last[:LAST_CHARS] + "…"
    head = f"The previous project manager's session (ended {ended})" if ended else "The previous project manager's session"
    return [f"{head}: its transcript is {path}; read it when you need what was decided there."
            + (f" Its last reply:\n\n{last}" if last else "")]


def brief(lst, previous="", ended=""):
    now = datetime.now().replace(second=0, microsecond=0)
    parts = [f"Where {lst['name']} stood when this session began ({now:%Y-%m-%d %H:%M}), from its tasks. It is a "
             "snapshot: `tasks list` and `tasks show N` have them as they are now."]
    return "\n\n".join(parts + tasks_part(lst, now) + previous_part(previous, ended))
