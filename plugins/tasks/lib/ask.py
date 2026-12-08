#!/usr/bin/env python3
"""Ask (#3918, Jari 30.11.): a ready question to Claude about a task, from the window's Ask menu (a) or Claude's
tasks_ask: is it still relevant, what is the next step, how big is it.

- **A light turn of the task's own session** (work.start's, in mode ask): Claude Code's default permission mode with
  reads allowed and file writes refused (turn.py ASK_READS, ASK_WRITES), so it looks but changes nothing by itself.
  A change it would make to the tasks (done, split, a note) is a `tasks` command, asked on the task's page with
  Allow and Deny, which is how it proposes one. The rules of the turn are added to its system prompt (SYSTEM), so
  the thread shows only the question.
- **A task without a session** gets one in its project's folder itself, no worktree (work.place's ask): the answer
  is in the task's thread, and Do task later begins the work where it belongs (work.session_of sets the Ask one aside).
- **The menu's rows** (#3980) each have a mode: ask (a question, as above), plan (Create plan: a turn in plan mode
  where the work goes, work.start's) or do (Do task's). Create plan is the first row by default; a plan or do row's
  prompt is added after work.py's PLAN or DO, which keep the task's number, title and note. Claude's tasks_ask asks
  only the ask rows; `cli.py start --question KEY` starts a plan or do row.
- **Not** while a turn of it runs (it would wait behind the work, in the work's mode) nor while a terminal shows it
  (two writers of one conversation): those are skipped, with why, and the rest asked. Several tasks at once:
  "Still relevant?" for ten old ones.

    cli.py ask [--json] --questions                    the menu's rows: [{key, title, prompt, glyph, mode}]
    cli.py ask [--json] --set-questions FILE|-          the user's own, in their order (the menu's Edit…, #3980)
    cli.py ask [--json] --reset-questions               back to the defaults
    cli.py ask [--json] (--question KEY | --text T) ID...   asks each task; skipped ones say why
"""

import json
import re
import sys

import account
import connectors
import given_mail
import handoff
import mcp_servers
import numbering
import one_run
import runs
import signal_emit
import store
import work

# The menu's rows (#3980): a question to answer, a plan to make with the user, or the work itself
ASK, PLAN, DO = "ask", "plan", "do"
MODES = (ASK, PLAN, DO)
# Create plan first (Jari 30.11., #3980: moved from the task page's bar): its prompt empty is work.py's PLAN alone
PLAN_ROW = ("plan", "Create plan", "", "lightbulb", PLAN)
# The questions, in their order (Jari 30.11.: Still relevant? and Next step?, and of the PM's proposals the four
# kept; How big? left out, #3918): key, title, prompt, glyph. {n} is the task's number. The user's own replace them
# once saved from the menu's Edit… (#3930, #3980): FILE.
QUESTIONS = [
    ("relevant", "Still relevant?", "Still relevant? Look at the git log, the code as it is now and the other tasks: "
                                    "is this done already, overtaken by something else, or no longer needed?",
     "circle-help"),
    ("next", "Next step?", "Next step? What is the smallest next step, and can it start right away?", "footprints"),
    ("done", "Already done?", "Already done? Look in the commits (by its number #{n} and by what it is about) and in "
                              "the code: has this been done already, wholly or in part?", "circle-check"),
    ("split", "Split it", "Split it: if this is big, how would you split it into tasks inside it, each a piece one "
                          "session can finish?", "split"),
    ("blocks", "What blocks it?", "What blocks it? What is missing, who has to decide something, and which task has "
                                  "to come first?", "octagon-pause"),
    ("related", "Related tasks", "Related tasks: which other tasks are about the same thing or overlap with this one, "
                                 "and should some be merged or closed?", "link"),
]
GLYPH = "message-circle-question"   # a question of the user's own
GLYPHS = {ASK: GLYPH, PLAN: "lightbulb", DO: "play"}   # a row of the user's own without one, by its mode
# This computer's, as the projects' folders are (work.CONFIG): [{key, title, prompt, glyph}], in the menu's order
FILE = work.CONFIG / "ask.json"
MAX_TITLE = 60

SYSTEM = """This turn answers a question about task #{n} of Nightdrive Tasks, asked from Tasks' Ask menu. It only \
reads: look (git log, the code, `tasks show`, `tasks list`, `tasks search`), but change no files, commit nothing, \
start no work and no other sessions. The answer goes in this thread: write to another session only when the \
question came from one, as the line before it says. Answer in a few lines, the answer itself first. A change to \
the tasks that your answer leads to (mark it done, split it into tasks inside it with `tasks add --parent {n}`, a \
line in a note, a due) you may propose by running its `tasks` command: each one asks the user with Allow and Deny \
on the task's page, so run only what you recommend, one command per change."""


def defaults():
    k, t, said, g, m = PLAN_ROW
    return [{"key": k, "title": t, "prompt": said, "glyph": g, "mode": m}] + [
        {"key": k, "title": t, "prompt": said, "glyph": g, "mode": ASK} for k, t, said, g in QUESTIONS]


def questions():
    """The menu's rows: the user's own (FILE) when saved and readable, else the defaults. A file saved before rows
    had modes (#3980) holds questions only: Create plan comes first, as it did from the page's bar."""
    try:
        own = json.loads(FILE.read_text())
        if not isinstance(own, list):
            return defaults()
        if not any(isinstance(q, dict) and "mode" in q for q in own):
            own = defaults()[:1] + [q for q in own if not (isinstance(q, dict) and q.get("key") == PLAN_ROW[0])]
        return clean(own)
    except (OSError, ValueError):
        return defaults()


def asks():
    """The rows that are questions: Claude's tasks_ask asks only these"""
    return [q for q in questions() if q["mode"] == ASK]


def row(key):
    qs = questions()
    for q in qs:
        if q["key"] == key:
            return q
    raise ValueError(f"No row {key!r} in the Ask menu: " + ", ".join(q["key"] for q in qs))


def custom():
    return FILE.exists()


def slug(title, taken):
    """A key for a new question from its title, unlike the others: "Who should review it?" is who-should-review-it"""
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:30].strip("-") or "question"
    key, i = base, 2
    while key in taken:
        key, i = f"{base}-{i}", i + 1
    return key


def clean(items):
    """The rows as they are kept: a title and a prompt each (a question's prompt is the title when left empty; a plan
    or do row's may stay empty, work.py's own then), a mode (ask when none: rows saved before #3980 are questions), a
    key unique among them (a new one gets its title's), a glyph (the default's for its key, else its mode's)"""
    known = {k: g for k, _, _, g in QUESTIONS + [PLAN_ROW[:4]]}
    out, taken = [], set()
    for q in items:
        if not isinstance(q, dict):
            raise ValueError("Each question is {title, prompt}.")
        title = " ".join(str(q.get("title") or "").split())
        mode = str(q.get("mode") or ASK)
        if mode not in MODES:
            raise ValueError(f"{title[:20]}: a row's mode is " + ", ".join(MODES) + ".")
        prompt = str(q.get("prompt") or "").strip() or (title if mode == ASK else "")
        if not title:
            raise ValueError("A row needs a title.")
        if len(title) > MAX_TITLE:
            raise ValueError(f"{title[:20]}…: a title is at most {MAX_TITLE} characters.")
        key = str(q.get("key") or "").strip()
        if not key or key in taken:
            key = slug(title, taken)
        taken.add(key)
        glyph = str(q.get("glyph") or known.get(key, GLYPHS[mode]))
        out.append({"key": key, "title": title, "prompt": prompt, "glyph": glyph, "mode": mode})
    return out


def save(items):
    """The user's questions saved in their order; [] or the defaults as they are take the file away, so a later
    change to the defaults reaches them"""
    out = clean(items)
    if not out:
        raise ValueError("Keep at least one row (--reset-questions brings the defaults back).")
    if out == defaults():
        reset()
        return out
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(FILE)
    return out


def reset():
    FILE.unlink(missing_ok=True)
    return defaults()


def text_of(key, n):
    """A question's prompt for task n: only an ask row's (a plan or do row starts work: `start --question`)"""
    qs = asks()
    for q in qs:
        if q["key"] == key:
            # {n} is the task's number; a brace of the user's own otherwise stays as it is
            return q["prompt"].replace("{n}", str(n))
    other = [q for q in questions() if q["key"] == key]
    if other:
        raise ValueError(f"{other[0]['title']} isn't a question but a {other[0]['mode']} row: "
                         f"`tasks start --question {key} N` starts it.")
    raise ValueError(f"No question {key!r}: " + ", ".join(q["key"] for q in qs))


def ask_one(ref, key="", text="", who=None):
    """The question as a turn of the task's session (a new one in its project's folder when it has none).
    who: the session that asks (handoff.caller), whose line goes before the question; None: the user."""
    _, _, task = store.find(ref)
    with one_run.starting(task):     # not beside a Do task starting at the same moment (#4336)
        return _ask_one(ref, key, text, who)


def _ask_one(ref, key, text, who):
    _, _, task = store.find(ref)
    if store.is_done(task):
        raise ValueError(f"#{numbering.number(task)} is done.")
    sid = task.get(work.SESSION)
    if one_run.alive(sid):
        raise one_run.AlreadyRunning(f"#{numbering.number(task)} is working: ask once its turn ends.")
    if sid and handoff.in_terminal(sid):
        raise ValueError(f"#{numbering.number(task)}'s session is open in a terminal: ask there.")
    task, n, sid, where, lst = work.session_of(ref, kind="ask")
    resumed = bool(work.transcript(sid))
    conf = account.choose(lst, sid, "", work.transcript(sid))     # the project's default account for a new one
    given_mail.note(given_mail.of_task(task), text)
    said = text.strip() if text else text_of(key, n)
    if who:
        handoff.not_own(who, n)
        said = handoff.sender(who) + "\n\n" + said
    if not resumed:
        said = work.brief(n, task, said)
    # A new session keeps tasks_run's model and effort, which Do task goes on with when it stays in this folder
    kept = runs.remember(sid, dir=where, model=handoff.MODEL, effort=handoff.EFFORT, asked=True, config=conf) \
        if not resumed else runs.settings(sid)
    runs.launch(sid, n, f"#{n} {task.get('SUMMARY')}"[:work.NAME_CHARS], where, "ask", said,
                kept.get("model", ""), kept.get("effort", ""), handoff.opener(who) if who else kept.get("opener", ""),
                system=SYSTEM.format(n=n) + mcp_servers.note(lst), config=account.env_value(conf) or "",
                env=connectors.env(lst), mcp=mcp_servers.servers(lst, conf, work.folder(lst)))
    return {"number": n, "session": sid, "resumed": resumed, "dir": where, "title": task.get("SUMMARY")}


def ask(refs, key="", text=""):
    """Each task asked; {asked: [{number, session, resumed, dir, title}], skipped: [{task, why}]}. A single task
    that can't be asked is an error, as the other commands' are."""
    if not key and not (text or "").strip():
        raise ValueError("Which question: --question KEY or --text TEXT.")
    if key:
        text_of(key, 0)     # an unknown key before any task is asked
    # The user's (the window, their own shell) is theirs; a Claude session's says who asks, so the answer goes back
    # to it and not to a session the turn happens to find
    who = handoff.caller() if signal_emit.by() == "claude" else None
    if who and not (who["task"] or who["pm"] or who["name"]):
        who = None          # a shell of the user's own: the question is theirs
    asked, skipped = [], []
    for ref in refs:
        try:
            asked.append(ask_one(ref, key, text, who))
        except (ValueError, store.NotFound) as e:
            if len(refs) == 1:
                raise
            skipped.append({"task": ref, "why": str(e)})
    return {"asked": asked, "skipped": skipped}


# The command, in cli.py's parser

def cmd_ask(a):
    if a.set_questions or a.reset_questions:
        if a.ids:
            raise ValueError("Set the questions or ask about tasks, not both.")
        if a.reset_questions:
            out = reset()
        else:
            src = sys.stdin.read() if a.set_questions == "-" else open(a.set_questions).read()
            out = save(json.loads(src))
        return {"questions": out, "custom": custom()} if a.json else f"{len(out)} rows" + (
            "" if custom() else " (the defaults)")
    if a.questions:
        out = questions()
        return out if a.json else "\n".join(f"{q['key']:<20} {q['mode']:<5} {q['title']}" for q in out)
    if not a.ids:
        raise ValueError("Which tasks: their numbers.")
    out = ask(a.ids, a.question or "", a.text or "")
    if a.json:
        return out
    lines = [f"#{r['number']}: asked, " + ("in its session" if r["resumed"] else f"a new session in {r['dir']}")
             for r in out["asked"]]
    return "\n".join(lines + [f"{s['task']}: {s['why']}" for s in out["skipped"]])


def add_commands(command):
    c = command("ask", cmd_ask)
    c.add_argument("--questions", action="store_true",
                   help="the Ask menu's rows: [{key, title, prompt, glyph, mode}], mode ask, plan or do")
    c.add_argument("--set-questions", metavar="FILE",
                   help="save the menu's rows, a JSON list of {title, prompt[, key, glyph, mode]} in their order (- stdin)")
    c.add_argument("--reset-questions", action="store_true", help="back to the default questions")
    which = c.add_mutually_exclusive_group()
    which.add_argument("--question", help="a question's key (--questions lists them)")
    which.add_argument("--text", help="a question of your own")
    c.add_argument("ids", nargs="*")
