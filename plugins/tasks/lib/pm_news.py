#!/usr/bin/env python3
"""What the user did to a project's tasks since its PM's last turn (#4370): their Done, Undone, Land and Accept plan
(#4423), and a task that came back to Needs you as the one it waited for was done (#4369). The PM didn't know of them,
and reported a task as "can be marked done" after the user had done it, or didn't start a plan's first task.

- **Quiet:** kept, not sent. The PM's next turn, whatever starts it (the user's line, a run's report), begins with
  them as one line (pm.py: start, say, message): "[Since your last turn: #4352 done, #4368 landed in dev.]". No turn
  of their own, which would cost a turn and the user's quota each time.
- **Only while the project has a PM** (pm.json's session on this computer): none is kept otherwise, and a session
  ended or another taken up drops what was kept (pm.set_session): a new one's brief tells where the project stands.
- **Hidden in the thread:** the line is Claude's, as handoff.sender's is; Companion's transcript.said_lines leaves it
  out of what the window and Companion show (HEAD, the same words).
- Claude's own done, land and undone aren't kept: a run reports them itself, and the PM knows its own.

Kept in Tasks' state folder, pm-news/LIST.jsonl, one JSON string a line, appended under a lock.
"""

import fcntl
import json
import os
import re

import store

NEWS = store.STATE / "pm-news"
LEAD = "[Since your last turn: "
# The whole line, on its own (it goes before what was written, a blank line between): transcript.NEWS matches the same
HEAD = re.compile(r"\[Since your last turn: [^\n]*\]")


def _path(lst):
    return NEWS / f"{lst['id']}.jsonl"


def _has_pm(lst):
    import pm       # here: pm imports much of Tasks, which imports this
    return bool(pm.session(lst))


def add(lst, *said):
    """Lines kept for the list's PM ("#4352 done"); nothing when the list has no PM"""
    said = [s for s in said if s]
    if not said or not _has_pm(lst):
        return
    NEWS.mkdir(parents=True, exist_ok=True)
    with open(_path(lst), "a", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.write("".join(json.dumps(s, ensure_ascii=False) + "\n" for s in said))


def take(lst):
    """What was kept, as the line that goes first in the PM's next prompt, and none kept any more; "" when none.
    Renamed away first, so what is added meanwhile waits for the turn after"""
    path = _path(lst)
    taking = path.with_suffix(".taking")
    try:
        os.replace(path, taking)
    except OSError:
        return ""
    try:
        with open(taking, encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)       # an add() that opened it before the rename writes before this reads
            said = []
            for line in f.read().splitlines():
                try:
                    s = json.loads(line)
                except ValueError:
                    continue
                if isinstance(s, str) and s.strip() and s not in said:
                    said.append(s.strip())
    finally:
        taking.unlink(missing_ok=True)
    return LEAD + "; ".join(said) + ".]" if said else ""


def before(lst, text):
    """text with what was kept before it, a blank line between"""
    news = take(lst)
    return f"{news}\n\n{text}" if news and text else news or text


def give_back(lst, news):
    """A line taken whose turn didn't come (a launch that failed, a queued message taken back): kept again, first"""
    m = HEAD.fullmatch((news or "").strip())
    if not m:
        return
    said = [s.strip() for s in news.strip()[len(LEAD):-2].split("; ") if s.strip()]
    rest = []
    try:
        rest = [json.loads(l) for l in _path(lst).read_text(encoding="utf-8").splitlines() if l.strip()]
    except (OSError, ValueError):
        pass
    drop(lst)
    add(lst, *(said + [s for s in rest if isinstance(s, str)]))


def give_back_of(sid, news):
    """give_back to the PM whose session sid is (runs.replace_queued knows only the session)"""
    import pm
    lst = pm.of_session(sid)
    if lst:
        give_back(lst, news)


def drop(lst):
    _path(lst).unlink(missing_ok=True)


def split(text):
    """(the kept line, what was written) of a prompt before() made; ("", text) of another"""
    m = HEAD.match(text or "")
    if m and text[m.end():m.end() + 2] in ("", "\n\n"):
        return m.group(0), text[m.end():].lstrip("\n")
    return "", text


def user_done(closed, freed, waited):
    """The user's Done (done.cmd_done) for the PM of each task's list: the tasks done (closed: their (list, path,
    task)), and those it let go (freed) that are back in Needs you; waited: each one's waits_for before it was let go"""
    import numbering    # here: numbering reads the store
    import track
    done_now = {numbering.number(t) for _, _, t in closed}
    for lst, _, t in closed:
        add(lst, done(numbering.number(t)))
    for lst, _, t in freed:
        n = numbering.number(t)
        if track.ready(t) and not store.is_done(t):
            add(lst, back_in_needs_you(n, [m for m in waited.get(n) or [] if m in done_now]))


# The lines, as the PM reads them

# A task without a number (none given yet) has none: add() leaves it out

def done(n):
    return f"#{n} done" if n else ""


def undone(n):
    return f"#{n} open again (Undone)" if n else ""


def landed(n, base):
    return "" if not n else f"#{n} landed in {base}" if base else f"#{n} landed"


def plan_accepted(n):
    return f"#{n} plan accepted" if n else ""


def back_in_needs_you(n, after):
    return f"#{n} back in Needs you" + (": " + ", ".join(f"#{m}" for m in after) + " done" if after else "") if n else ""
