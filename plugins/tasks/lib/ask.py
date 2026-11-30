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
- **Not** while a turn of it runs (it would wait behind the work, in the work's mode) nor while a terminal shows it
  (two writers of one conversation): those are skipped, with why, and the rest asked. Several tasks at once:
  "Still relevant?" for ten old ones.

    cli.py ask [--json] --questions                    the menu's questions: [{key, title}]
    cli.py ask [--json] (--question KEY | --text T) ID...   asks each task; skipped ones say why
"""

import account
import handoff
import numbering
import runs
import signal_emit
import store
import work

# The menu, in its order (Jari 30.11.: Still relevant? and Next step?, and of the PM's proposals the four kept;
# How big? left out, #3918). {n} is the task's number. Settings for them of the user's own: #3930
QUESTIONS = [
    ("relevant", "Still relevant?", "Still relevant? Look at the git log, the code as it is now and the other tasks: "
                                    "is this done already, overtaken by something else, or no longer needed?"),
    ("next", "Next step?", "Next step? What is the smallest next step, and can it start right away?"),
    ("done", "Already done?", "Already done? Look in the commits (by its number #{n} and by what it is about) and in "
                              "the code: has this been done already, wholly or in part?"),
    ("split", "Split it", "Split it: if this is big, how would you split it into tasks inside it, each a piece one "
                          "session can finish?"),
    ("blocks", "What blocks it?", "What blocks it? What is missing, who has to decide something, and which task has "
                                  "to come first?"),
    ("related", "Related tasks", "Related tasks: which other tasks are about the same thing or overlap with this one, "
                                 "and should some be merged or closed?"),
]

SYSTEM = """This turn answers a question about task #{n} of Nightdrive Tasks, asked from Tasks' Ask menu. It only \
reads: look (git log, the code, `tasks show`, `tasks list`, `tasks search`), but change no files, commit nothing, \
start no work and no other sessions. The answer goes in this thread: write to another session only when the \
question came from one, as the line before it says. Answer in a few lines, the answer itself first. A change to \
the tasks that your answer leads to (mark it done, split it into tasks inside it with `tasks add --parent {n}`, a \
line in a note, a due) you may propose by running its `tasks` command: each one asks the user with Allow and Deny \
on the task's page, so run only what you recommend, one command per change."""


def questions():
    return [{"key": k, "title": t} for k, t, _ in QUESTIONS]


def text_of(key, n):
    for k, _, said in QUESTIONS:
        if k == key:
            return said.format(n=n)
    raise ValueError(f"No question {key!r}: " + ", ".join(k for k, _, _ in QUESTIONS))


def ask_one(ref, key="", text="", who=None):
    """The question as a turn of the task's session (a new one in its project's folder when it has none).
    who: the session that asks (handoff.caller), whose line goes before the question; None: the user."""
    _, _, task = store.find(ref)
    if store.is_done(task):
        raise ValueError(f"#{numbering.number(task)} is done.")
    sid = task.get(work.SESSION)
    if sid and runs.running(sid):
        raise ValueError(f"#{numbering.number(task)} is working: ask once its turn ends.")
    if sid and handoff.in_terminal(sid):
        raise ValueError(f"#{numbering.number(task)}'s session is open in a terminal: ask there.")
    task, n, sid, where, lst = work.session_of(ref, kind="ask")
    resumed = bool(work.transcript(sid))
    conf = account.choose(lst, sid, "", work.transcript(sid))     # the project's default account for a new one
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
                system=SYSTEM.format(n=n), config=account.env_value(conf) or "")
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
    if a.questions:
        out = questions()
        return out if a.json else "\n".join(f"{q['key']:<10} {q['title']}" for q in out)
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
    c.add_argument("--questions", action="store_true", help="the Ask menu's questions")
    which = c.add_mutually_exclusive_group()
    which.add_argument("--question", help="a question's key (--questions lists them)")
    which.add_argument("--text", help="a question of your own")
    c.add_argument("ids", nargs="*")
