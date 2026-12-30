"""What Claude runs in the background, as Tasks shows it (#6345): the agents and commands of a session, from Claude Code's
background_tasks_changed ({task_id, task_type: local_agent or local_bash, description, start_time ms}). Between turns
turn.py keeps them in SID.hold, while a turn runs in SID.works (on this computer only: a mirror has no SID.works).

waits() is whether a session whose turn has ended goes on by itself: Claude Code starts a turn of its own as such a work
ends, so the user has nothing to do until then. The window (app/Status.js) and Companion take the answer from runs.state,
the sessions bar from runs_bar.py: one rule, looked at with every poll, as the window's own `now` isn't a clock."""

import json
import re
import time

import track

# A local server never ends, and nothing tells it from a command whose result Claude waits for. So commands alone keep
# a task out of Needs you only until the youngest has run this long; an agent always ends, and has no limit
COMMAND_MS = 30 * 60 * 1000
TEXT = 80               # characters: a command without a description has its whole script as one
FINISHED = re.compile(r"[*_\s]*✅")     # Status.js's DONE: a reply that signs off isn't one that waits


def shown(tasks):
    """Claude Code's tasks as the window has them: [{agent, text (one line, cut), at (its start, ms; 0 unknown)}]"""
    out = []
    for t in tasks if isinstance(tasks, list) else []:
        if not isinstance(t, dict):
            continue
        lines = [l.strip() for l in str(t.get("description") or "").splitlines() if l.strip()]
        text = lines[0] if lines else str(t.get("task_id") or "")
        at = t.get("start_time")
        out.append({"agent": "agent" in str(t.get("task_type") or ""),
                    "text": text if len(text) <= TEXT and len(lines) < 2 else text[:TEXT].rstrip() + "…",
                    "at": int(at) if isinstance(at, (int, float)) and at > 0 else 0})
    return out


def read(path):
    """SID.works' tasks, [] when there are none"""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def limit(works):
    """When commands alone stop holding the task (ms): 0 for no limit (an agent runs) and for nothing running. A
    command whose start isn't known holds nothing: better in Needs you for nothing than out of it for good"""
    if not works or any(w["agent"] for w in works):
        return 0
    return max(w["at"] for w in works) + COMMAND_MS


def waits(works, now=None):
    if not works:
        return False
    end = limit(works)
    return not end or (time.time() * 1000 if now is None else now) < end


def words(works):
    """"Waiting for an agent and 2 commands", as the window says it (app/Background.js), for the bar's rows"""
    agents = sum(1 for w in works if w["agent"])
    count = lambda n, one, many: [] if not n else [one if n == 1 else f"{n} {many}"]
    return "Waiting for " + " and ".join(count(agents, "an agent", "agents")
                                         + count(len(works) - agents, "a command", "commands"))


def goes_on(st, task=None, last="", plan_ready=False):
    """Whether a run at rest is Claude's still, not the user's, for the sessions bar (runs_bar.py) and a list's short
    rows (brief.py): Status.state's background. A task that waits for the user, is Ready or has a plan does so whatever
    runs. A branch with commits to land isn't looked at (git, on each of the bar's polls): Needs you has it with its Land
    from the first commit on, but the bar calls the user only once Claude has ended"""
    return bool(st.get("waits")) and not st["running"] and not FINISHED.match(last or "") and not plan_ready \
        and (task is None or not (track.waiting(task) or track.ready(task)))
