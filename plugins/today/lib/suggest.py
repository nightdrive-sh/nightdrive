"""Claude's suggestions for a light day (#3287, Jari 5.12.): when few tasks are due, Claude picks a few things worth doing
today from the open tasks that have no day, or a later one, and says why. Once a day, kept in a file the window reads;
tokens only on a light day.

What Claude gets is in the prompt, not tools: the day's events and tasks, Needs you, and up to CANDIDATES open tasks
(title, list, type, priority, due, a short start of the note). No tools at all (`--tools ""`, no MCP server), so
nothing it reads can make it act. Each part only as Settings › Claude › Access lets Claude read it (tasks, calendar):
without Tasks there is nothing to suggest from. Mail stays out: its subjects are private, and Access' blocked mail
can't be honoured here.

The answer is JSON, [{task, title, why}], checked against the candidates: a number that isn't one is dropped.
"""
import datetime
import fcntl
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import gather  # noqa: E402
import settings  # noqa: E402

MODEL = "sonnet"       # enough to weigh a list of tasks, and quick; the user's own model isn't needed for this
TIMEOUT = 180          # s for Claude's answer
CANDIDATES = 80        # open tasks Claude chooses from: those without a day first, then the nearest
NOTE_CHARS = 160
MOST = 5               # suggestions at most
ACCESS = os.path.realpath(os.path.join(HERE, "../../../config/mcp/access.py"))


def cache_dir():
    return os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "nightdrive", "today")


def cache_path(day):
    return os.path.join(cache_dir(), f"suggestions-{day}.json")


def read(day):
    try:
        with open(cache_path(day)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write(day, data):
    os.makedirs(cache_dir(), exist_ok=True)
    tmp = cache_path(day) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, cache_path(day))
    # Yesterday's are no use: keep the folder to today's
    for name in os.listdir(cache_dir()):
        if name.startswith("suggestions-") and name != os.path.basename(cache_path(day)):
            try:
                os.remove(os.path.join(cache_dir(), name))
            except OSError:
                pass


def allowed(area):
    """Whether Access lets Claude read AREA without asking: anything but a clear allow (ask, no, a broken file) is no,
    as nobody is there to answer a card."""
    try:
        p = subprocess.run([sys.executable, "-I", ACCESS, "value", area, "read"], capture_output=True, text=True,
                           timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return p.returncode == 0 and p.stdout.strip() == "allow"


def light(g, few=None):
    """A light day: fewer than `few` tasks due today or overdue (Settings: today.json's few). Tasks that couldn't be
    read (`tasks list` failed or was slow) aren't none: no light day then, so no tokens on what may be a heavy one,
    and no "failed" kept for the whole day (#4796)."""
    few = settings.read()["few"] if few is None else few
    return ("tasks" in g.get("sources", []) and "tasks" not in g.get("errors", {})
            and len(g.get("tasks") or []) < few)


def candidates(day):
    """Open tasks not due by today, those without a day first, then by due; Needs you's left out (they show anyway)."""
    p = subprocess.run(["tasks", "list", "--view", "open", "--json", "--note-chars", str(NOTE_CHARS)],
                       env=gather.env(), capture_output=True, text=True, timeout=gather.TIMEOUT)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip() or "tasks list failed")
    rows = []
    for t in json.loads(p.stdout).get("tasks", []):
        due = (t.get("due") or "")[:10]
        if (due and due <= day) or gather.needs_state(t):
            continue
        rows.append({"task": t.get("number"), "title": t.get("title", ""), "list": t.get("list", ""),
                     "kind": t.get("kind") or "", "priority": t.get("priority") or "", "due": due,
                     "note": " ".join((t.get("note") or "").split())[:NOTE_CHARS]})
    rows.sort(key=lambda r: (r["priority"] != "high", r["due"] != "", r["due"]))
    return rows[:CANDIDATES]


def prompt(g, cands, cal):
    day = datetime.date.fromisoformat(g["date"])
    parts = {
        "today": f"{day.strftime('%A')} {g['date']}, now {g['now'][11:]}",
        "events_today": [{k: e[k] for k in ("title", "start", "end", "all_day")} for e in g.get("events") or []]
                        if cal else "not shown to you",
        "tasks_due_today_or_overdue": [{k: t[k] for k in ("number", "title", "list", "due")} for t in g.get("tasks") or []],
        "needs_the_user": [{k: t[k] for k in ("number", "title", "state")} for t in g.get("needs") or []],
        "open_tasks_to_choose_from": cands,
    }
    return (
        "The user's day is light: few tasks are due. Suggest at most " + str(MOST) + " things worth doing today, "
        "chosen from open_tasks_to_choose_from (by their task number), fitting around today's events. Prefer what is "
        "important, has waited long or is due soon, and a mix of small and larger. Don't suggest what is already due "
        "today or needs the user. Write each title short, and why in one short sentence, in the language the tasks "
        "are written in. Answer with JSON only, no prose: "
        '{"suggestions": [{"task": NUMBER, "title": "...", "why": "..."}]}\n\n'
        + json.dumps(parts, ensure_ascii=False))


def ask_claude(text):
    # Where it is installed, else its installer's place (as config/hub/ask/install.py finds it)
    claude = shutil.which("claude") or os.path.expanduser("~/.local/bin/claude")
    argv = [claude, "-p", text, "--model", MODEL, "--restricted", "--tools", "", "--strict-mcp-config",
            "--permission-mode", "dontAsk", "--no-session-persistence", "--output-format", "json"]
    p = subprocess.run(argv, capture_output=True, text=True, timeout=TIMEOUT, cwd=os.path.expanduser("~"),
                       stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout).strip()[-300:] or f"claude exit {p.returncode}")
    out = json.loads(p.stdout)
    if out.get("is_error"):
        raise RuntimeError(str(out.get("result", "Claude failed"))[:300])
    return out.get("result", "")


def parse(answer, cands):
    """Claude's JSON (in a code fence or not) → the suggestions whose task is a candidate, at most MOST."""
    s = answer.strip()
    start, end = s.find("{"), s.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON in Claude's answer")
    data = json.loads(s[start:end + 1])
    by = {c["task"]: c for c in cands}
    out = []
    for x in data.get("suggestions", []) if isinstance(data, dict) else []:
        if not isinstance(x, dict) or x.get("task") not in by:
            continue
        c = by[x["task"]]
        out.append({"task": c["task"], "title": str(x.get("title") or c["title"])[:200],
                    "why": str(x.get("why") or "")[:300], "task_title": c["title"], "list": c["list"],
                    "due": c["due"]})
    return out[:MOST]


def suggest(force=False, g=None, ask=ask_claude):
    """→ {date, state: ready | not-light | off | no-access | failed, suggestions, error}, written for the day."""
    g = g or gather.gather(only={"events", "tasks", "needs"})
    day = g["date"]
    os.makedirs(cache_dir(), exist_ok=True)
    # One at a time: the invitation's run and the window opened meanwhile wait for one answer, not ask twice
    with open(os.path.join(cache_dir(), "suggest.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        kept = None if force else read(day)
        return kept or made(g, day, force, ask)


def made(g, day, force, ask):
    base = {"date": day, "made": datetime.datetime.now().isoformat(timespec="seconds"), "suggestions": []}
    if not settings.read()["suggest"]:
        return {**base, "state": "off"}
    if not force and not light(g):
        return {**base, "state": "not-light"}
    if not allowed("tasks"):
        return write_and(day, {**base, "state": "no-access",
                               "error": "Settings › Claude › Access doesn't let Claude read Tasks"})
    try:
        cands = candidates(day)
        if not cands:
            return write_and(day, {**base, "state": "ready"})
        found = parse(ask(prompt(g, cands, allowed("calendar"))), cands)
        return write_and(day, {**base, "state": "ready", "suggestions": found})
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as e:
        return write_and(day, {**base, "state": "failed", "error": str(e) or type(e).__name__})


def write_and(day, data):
    try:
        write(day, data)
    except OSError:
        pass
    return data
