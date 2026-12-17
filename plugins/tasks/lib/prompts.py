#!/usr/bin/env python3
"""What a task's session is told (work.py): Do task's and Create plan's first prompt, the line before a message
someone else wrote, what a run in a worktree is told of its branch and landing, and Ask's answer when the work began
after it. Split from work.py (#4316), which starts the sessions."""

import landing
import steps

NOTE_CHARS = 6000   # of the note in the first prompt: a longer one is read with `tasks show`

# Inbox only with something to see (#4494): every run posting flooded it, its Ready already says it is done
DO = """Do task #{n}: {title}

{note}
This is task #{n} of Nightdrive Tasks (`tasks show {n}` gives it again, with the tasks inside it), kept there and
nowhere else: don't look for its number in another tracker or log it there. Commit the way this project does, with
(#{n}) at the end of the message. {waits} I mark the task done.
With Nightdrive Inbox (inbox_post), a finished run leaves a message there only when there is something to see (pictures
before and after), to look at when I have time: a line or two of what changed, the pictures, the commits and buttons
(the task, and try and land with its number while it waits to land); none for a small change or for what its Ready
already says. Add to it later with inbox_update rather than posting again."""

# The ✅ is Tasks' Ready (Status.js): a run that wrote it with a commit or a release still waiting showed Ready (#4303,
# Ilmoituspalvelu's #4302 "✅ … odottaa committia ja julkaisua"), so what waits is asked and set as waiting first.
# Only in the project's own folder, where a commit needs the user: a run in a worktree commits unasked and doesn't ask
# about landing (#4066), so its prompt names no AskUserQuestion (#4316), only the waiting and the ✅
WAITS = """When a commit, a release or deploy, a test or a choice waits for me, ask it with
AskUserQuestion and set the task's waiting (`tasks_edit` waiting: why, in a line; clear it once it no longer waits). End
your reply with a line starting with ✅ only when nothing waits any more: after the commit and the release the project
asks for. When your work is finished but can only be checked once another task is done, say so in tasks_done's
waits_for (its numbers): it waits out of my Needs you and comes back Ready by itself."""
WAITS_WORKTREE = """When something other than landing waits for me (a release or deploy, a test, a
choice), set the task's waiting (`tasks_edit` waiting: why, in a line; clear it once it no longer waits). End your reply
with a line starting with ✅ only when nothing waits any more. When your work is finished but can only be checked once
another task is done (a fix it needs, a release), say so in tasks_done's waits_for (its numbers): it waits out of my
Needs you and comes back Ready by itself."""

PLAN = """Plan task #{n} with me: {title}

{note}
This is task #{n} of Nightdrive Tasks (`tasks show {n}`), kept there and nowhere else: don't look for its number in
another tracker or log it there. Change nothing yet: look into it, then ask me what you
need to know, one question at a time. When the plan is clear, write it as the task's note
(`tasks edit {n} --note-file FILE`) and end your turn: I approve it on the task's page, not with ExitPlanMode. If the
work is big, split it into tasks inside this one (`tasks add --parent {n} --note "what done looks like" TITLE`), each
one a piece a session can finish."""


def prompt(kind, n, task, lst=None, extra="", in_worktree=False):
    """Do task's or Create plan's first message; Do task's asks for a report when the project has a PM (pm.py).
    extra: an Ask menu row's own prompt (#3980), after it, so the task's number, title and note stay in.
    in_worktree: the run commits on a branch of its own, so what waits is set as waiting but not asked (#4316)"""
    note = task.get("DESCRIPTION").strip()
    if len(note) > NOTE_CHARS:
        note = note[:NOTE_CHARS] + "…"
    said = (PLAN if kind == "plan" else DO).format(n=n, title=task.get("SUMMARY"), note=note + "\n" if note else "",
                                                   waits=WAITS_WORKTREE if in_worktree else WAITS)
    said += "\n\n" + extra if extra else ""
    if kind == "do" and lst is not None:
        import pm   # here: pm imports work, which imports this file
        report = pm.report_line(lst)
        said += "\n" + report if report else ""
    return said


GO_ON = "Go on with task #{n}."   # Continue with nothing written
HEAD = "Task #{n} of Nightdrive Tasks: {title} (`tasks show {n}` gives it whole, with the tasks inside it)."
# After the first prompt of a run in a worktree (#3905, Jari 30.11.: commits to its branch unasked). Landing isn't asked
# (#4066, Jari 1.12.: the thread's question timed out after an hour and left no buttons): the run ends, and the task
# waits in Needs you with Try and Land for as long as it takes. Where the project's Land is auto, it lands by itself
WORKTREE = """

You work in a git worktree of your own, {wt}, on branch {branch} made from {base}. The project's checkout {top} (the
live one) doesn't change until your branch lands. Commit to {branch} as you go, without asking. {land} tasks_land
rebases {branch} onto {base} and fast-forwards {top} (never `tasks land` from a shell, never a push); `tasks unland {n}`
takes it back. On a conflict, resolve it here and land again; ask the user when the resolution isn't clear. Run nothing
from here that acts on the live desktop (link.sh, nightdrive restart, a plugin install): it would take this worktree's
files. """ + steps.PROMPT
LAND = {
    landing.ASK: "Landing it in {base} is the user's, and you don't ask about it: when the work is committed and "
                 "tested, mark the task done (tasks_done) and end your turn, with no question about trying or landing "
                 "(no AskUserQuestion, no waiting set for it). The task then waits in the user's Needs you with Try and "
                 "\"{word}\" buttons, on its row and its page, for as long as it takes: \"{word}\" lands it in {base} "
                 "and leaves it Ready. Land it with tasks_land only when the user asks you to.",
    landing.AUTO: "This project lands by itself: when the work is done and its tests and checks pass, land it in {base} "
                  "with tasks_land without asking, and say so in your reply.",
}
# After the first prompt of work that began after Ask's questions in a session of their own
ASKED_NOTE = """

Asked about this task before the work began (Tasks' Ask), the last answer was:
{answer}"""




def brief(n, task, text):
    """A first message someone else wrote (tasks_run's), with the line that says which task it is"""
    return HEAD.format(n=n, title=task.get("SUMMARY")) + "\n\n" + text
