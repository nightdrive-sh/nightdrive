#!/usr/bin/env python3
"""A task Claude works on (app/PLAN.md): the task a task is in, its Claude Code session, the folder
of its project (list), and the session started, continued or written to from the window.

- **In a task:** RELATED-TO;RELTYPE=PARENT, the standard way, which other apps read too. One level for now.
- **Session:** X-NIGHTDRIVE-SESSION, a Claude Code session id. Tasks gives the id (`claude --session-id`), so the
  task knows its session before it has written anything, and the sessions bar's data (claude-sessions' sid) finds it.
- **Folder:** where a project's sessions run. A path is this computer's (another has its checkout elsewhere), so it
  isn't in the synced files but in ~/.config/nightdrive/tasks/folders.json, {list id: path}.
- **Start:** inside Tasks, without a terminal (runs.py, #3869): Do task, Create plan and what is written on the task's
  page are turns of its session, named "#N title". Create plan runs in plan mode: Claude asks before anything changes.
  A terminal is a separate action (terminal()), for what the window doesn't do.
- **Conversation:** read from the session's transcript by Companion's reader (config/companion/lib/transcript.py).
- **Worktree** (#3905, worktree.py): a project whose folder is in a git repo runs each task in a worktree of its own,
  on branch task/N, unless it is switched off (worktrees.json, {list id: false}). The first prompt says so; land()
  takes the branch into the checkout once the user allows it, and tidy() removes the worktrees of done, landed tasks.
- **Ask** (#3918, ask.py): a question from the Ask menu is a read-only turn of the task's session. A task without one
  gets a session in its project's folder itself, no worktree, marked `asked` (runs.settings). Do task or Create plan
  later sets it aside (X-NIGHTDRIVE-ASKED, still in the thread) and starts the real one where it belongs.
"""

import atexit
import glob
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import account
import connectors
import landing
import mcp_servers
import numbering
import pending
import rehash
import remote
import runs
import steps
import store
import track
import worktree
from folders import FOLDERS, WORKTREES, folder, folders, set_folder, set_worktree, worktree_on, worktree_settings  # noqa: F401
from ics import Line

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
# terminal-or-claude opens a session in a terminal; a test puts one here that only writes down how it was called
TERMINAL = Path(os.environ.get("NIGHTDRIVE_TASKS_TERMINAL") or REPO / "config/hypr/scripts/terminal-or-claude")
COMPANION = REPO / "config/companion/lib"
CONFIG = store.CONFIG    # ~/.config/nightdrive/tasks, a test folder's own beside it
SESSION = "X-NIGHTDRIVE-SESSION"
ASKED = "X-NIGHTDRIVE-ASKED"    # a session that only answered Ask's questions, set aside when the work began
ASKED_CHARS = 2000      # of its last answer, in the work's first prompt
NAME_CHARS = 48     # of the title in the session's name: the sessions bar shortens it anyway
NOTE_CHARS = 6000   # of the note in the first prompt: a longer one is read with `tasks show`

DO = """Do task #{n}: {title}

{note}
This is task #{n} of Nightdrive Tasks (`tasks show {n}` gives it again, with the tasks inside it), kept there and
nowhere else: don't look for its number in another tracker or log it there. Commit the way this project does, with
(#{n}) at the end of the message. {waits} I mark the task done.
With Nightdrive Inbox (inbox_post), a finished run also leaves one message there, to look at when I have time: what was
done, screenshots before and after where something can be seen, the commits, and buttons (the task, and try and land
with its number while it waits to land); add to it later with inbox_update rather than posting again."""

# The ✅ is Tasks' Ready (Status.js): a run that wrote it with a commit or a release still waiting showed Ready (#4303,
# Ilmoituspalvelu's #4302 "✅ … odottaa committia ja julkaisua"), so what waits is asked and set as waiting first.
# Only in the project's own folder, where a commit needs the user: a run in a worktree commits unasked and doesn't ask
# about landing (#4066), so its prompt names no AskUserQuestion (#4316), only the waiting and the ✅
WAITS = """When a commit, a release or deploy, a test or a choice waits for me, ask it with
AskUserQuestion and set the task's waiting (`tasks_edit` waiting: why, in a line; clear it once it no longer waits). End
your reply with a line starting with ✅ only when nothing waits any more: after the commit and the release the project
asks for."""
WAITS_WORKTREE = """When something other than landing waits for me (a release or deploy, a test, a
choice), set the task's waiting (`tasks_edit` waiting: why, in a line; clear it once it no longer waits). End your reply
with a line starting with ✅ only when nothing waits any more."""

PLAN = """Plan task #{n} with me: {title}

{note}
This is task #{n} of Nightdrive Tasks (`tasks show {n}`), kept there and nowhere else: don't look for its number in
another tracker or log it there. Change nothing yet: look into it, then ask me what you
need to know, one question at a time. When the plan is clear, write it as the task's note
(`tasks edit {n} --note-file FILE`) and end your turn: I approve it on the task's page, not with ExitPlanMode. If the
work is big, split it into tasks inside this one (`tasks add --parent {n} --note "what done looks like" TITLE`), each
one a piece a session can finish."""


# The task a task is in

def parent(task):
    line = task.line("RELATED-TO")
    if line is None or line.params.get("RELTYPE", "PARENT").upper() != "PARENT":
        return ""
    return line.value.strip()


def set_parent(task, uid):
    if uid:
        task.put(Line("RELATED-TO", {"RELTYPE": "PARENT"}, uid))
    else:
        task.remove("RELATED-TO")


# The project's folder: folders.py (FOLDERS, folder(), set_folder(), worktree_on() … are used from here too)


# The session

def config_dirs():
    """Claude Code's accounts: ~/.claude and the ~/.claude-* ones (topbar/scripts/claude-accounts finds them so too)"""
    home = Path.home()
    return [str(home / ".claude")] + sorted(glob.glob(str(home / ".claude-*")))


def transcript(sid):
    """The session's conversation file, or "" when it has none yet (started, nothing said)"""
    if not sid:
        return ""
    if remote.transcript(sid).is_file():    # a run on another computer: its transcript as mirror.py copies it
        return str(remote.transcript(sid))
    for conf in config_dirs():
        found = glob.glob(os.path.join(conf, "projects", "*", f"{sid}.jsonl"))
        if found:
            return found[0]
    return ""


def reader():
    if str(COMPANION) not in sys.path:
        sys.path.insert(0, str(COMPANION))
    import transcript as t
    return t


def thread(task):
    """[{role, kind, text, status?}] of the task's session, oldest first, from its whole transcript (in whichever
    projects folder it is: a worktree's run has its own); [] without one. Not the tail recent() reads: a turn's long
    requests filled it, and after a restart only the last steps showed (#3917). A session set aside after Ask's
    questions (ASKED) comes first: it was before the work began. What is on its way to the session and not in it yet
    comes last, marked pending (pending.py, #3926)."""
    out = []
    for sid in (task.get(ASKED), task.get(SESSION)):
        path = transcript(sid)
        out += reader().whole(path) if path else []
    return pending.lines(task.get(SESSION), out, path)       # path: the last one's, the session's own


def asked_before(task):
    """The last answer of the session set aside after Ask's questions, cut; "" without one"""
    path = transcript(task.get(ASKED))
    said = [l["text"] for l in (reader().whole(path) if path else []) if l["role"] == "assistant" and l["kind"] == "text"]
    if not said:
        return ""
    return said[-1] if len(said[-1]) <= ASKED_CHARS else said[-1][:ASKED_CHARS] + "…"


def last_line(task):
    """The last line of the session's last reply, as the sessions bar shows it; "" without a session. Kept on disk by
    the transcript's size and time (LAST_LINES): `list` reads every session's, and reading each transcript again was
    half its time (~0.3 s of 0.6), which the window waits for when it opens (#3956)."""
    return last_lines(task)[0]


def last_lines(task):
    """(last, before): the last line of the session's last reply and the one before it in that reply ("" for none).
    The row's line under the title takes before when last is only the run's closing "✅ Valmis: #N" (Status.js
    subline, #4295), which the row's state already says."""
    path = transcript(task.get(SESSION))
    if not path:
        return "", ""
    try:
        st = os.stat(path)
    except OSError:
        return "", ""
    cache = _last_lines()
    hit = cache.get(path)
    # An entry of four, as one kept before #4295 had no line before: it's read again once
    if hit and len(hit) == 4 and hit[:2] == [st.st_mtime_ns, st.st_size]:
        return hit[2], hit[3]
    found, before = "", ""
    for line in reversed(reader().recent(path, "", 0)):
        if line["role"] == "assistant" and line["kind"] == "text":
            lines = [l.strip() for l in line["text"].splitlines() if l.strip()]
            found = lines[-1] if lines else ""
            before = lines[-2] if len(lines) > 1 else ""
            break
    cache[path] = [st.st_mtime_ns, st.st_size, found, before]
    if not _last_dirty:
        _last_dirty.append(True)
        atexit.register(_save_last_lines)     # once, whichever command read them: row() is used by many
    return found, before


LAST_LINES = store.STATE / "last-lines.json"    # {transcript: [mtime_ns, size, its last line]}
LAST_LINES_KEPT = 2000
_last = None
_last_dirty = []


def _last_lines():
    global _last
    if _last is None:
        try:
            _last = json.loads(LAST_LINES.read_text())
        except (OSError, ValueError):
            _last = {}
        if not isinstance(_last, dict):
            _last = {}
    return _last


def _save_last_lines():
    """Written whole through a temporary, as another command may be reading it; the oldest beyond LAST_LINES_KEPT go"""
    kept = dict(list(_last.items())[-LAST_LINES_KEPT:])
    try:
        LAST_LINES.parent.mkdir(parents=True, exist_ok=True)
        tmp = LAST_LINES.with_name(f".{LAST_LINES.name}.{os.getpid()}")
        tmp.write_text(json.dumps(kept))
        os.replace(tmp, LAST_LINES)
    except OSError:
        pass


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
        import pm   # here: pm imports this file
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


def place(lst, sid, given, n, ask=False):
    """Where the session works: the folder given, else the one it was started in (a conversation is found only from
    there), else its project's, or task n's worktree of it (worktree.py). A given one can't move a conversation that
    has begun elsewhere. A worktree removed once its task was done is made again at the same place, on its branch.
    ask: a new session for Ask's question, which only reads: the project's folder itself, no worktree made for it."""
    kept = runs.settings(sid).get("dir", "") if sid else ""
    if remote.parse(given or kept):     # on another computer (remote.py): there, as it is, no worktree
        if given and kept and given != kept and transcript(sid):
            raise ValueError(f"Its session works in {kept}: Claude Code finds the conversation only there.")
        return given or kept
    if given:
        full = os.path.abspath(os.path.expanduser(given))
        if not os.path.isdir(full):
            raise ValueError(f"No such folder: {given}")
        if kept and kept != full and transcript(sid):
            raise ValueError(f"Its session works in {kept}: Claude Code finds the conversation only there.")
        return full
    if kept and os.path.isdir(kept):
        return kept
    where = folder(lst)
    if not where:
        raise ValueError(f"{lst['name']} has no folder for Claude to work in on this computer: "
                         f"tasks folder {lst['name']!r} PATH sets one.")
    if remote.parse(where):
        return where
    if worktree.ours(kept) or (not kept and not ask and worktree_on(lst, where)):
        return worktree.ensure(where, n)
    return where


def session_of(ref, given="", kind="do"):
    """The task, its number, its session id (given now if it has none), the folder it works in and its list. Work
    (do, plan) on a task whose session only answered Ask's questions, somewhere else than the work goes, sets that
    one aside (set_aside) and begins a new one."""
    lst, path, task = store.find(ref)
    sid = task.get(SESSION)
    n = numbering.give(task)
    if sid and kind != "ask" and runs.settings(sid).get("asked"):
        fresh = place(lst, "", given, n)
        if fresh != runs.settings(sid).get("dir") and not runs.running(sid):
            set_aside(task, sid)
            sid = ""
    where = place(lst, sid, given, n, kind == "ask")
    if not sid:
        sid = str(uuid.uuid4())
        task.put(Line(SESSION, {}, sid))
    if path.read_text(encoding="utf-8") != str(task):   # a number or a session given now
        store.save(path, task)
    return task, n, sid, where, lst


def set_aside(task, sid):
    """The Ask session out of the way of the work: kept for the thread (ASKED), no longer the task's session"""
    task.put(Line(ASKED, {}, sid))
    task.remove(SESSION)


def brief(n, task, text):
    """A first message someone else wrote (tasks_run's), with the line that says which task it is"""
    return HEAD.format(n=n, title=task.get("SUMMARY")) + "\n\n" + text


def first(n, task, text, kind, where, lst=None, extra=""):
    """A new session's first prompt: someone's message or the task's, and where it works when that is a worktree"""
    ours = worktree.ours(where)
    said = brief(n, task, text) if text is not None else prompt(kind, n, task, lst, extra, in_worktree=ours)
    before = asked_before(task)
    if before:
        said += ASKED_NOTE.format(answer=before)
    said += mcp_servers.note(lst) if lst else ""
    if not ours:
        return said
    top = worktree.main_of(where)
    base = worktree.base(top)
    # The button's word is the project's (#3991): its own, else made from its branch, not Nightdrive's "Vie deviin"
    land = LAND[landing.mode(lst) if lst else landing.ASK].format(base=base, n=n, word=landing.word(lst, base))
    return said + WORKTREE.format(wt=where, branch=worktree.BRANCH.format(n=n), base=base, top=top, land=land, n=n)


def start(ref, kind="do", text=None, model="", effort="", given="", opener="", acct="", extra=""):
    """A turn of the task's session inside Tasks (runs.py): the first with the task as its prompt (or text, with
    the task's line before it), a later one with text, else Create plan's prompt again or "go on". kind: do or plan.
    model, effort, the folder and the opener are what is given, else what the session was started with
    (runs.remember): a reply from the window keeps them. acct: the Claude account's name for a new session
    (account.py: one begun stays on its own). extra: an Ask menu row's prompt (#3980, {n} its number): after the task's
    first prompt, in place of "go on", after Create plan's again.
    Returns what was done."""
    task, n, sid, where, lst = session_of(ref, given, kind)
    track.unready(ref)     # a new turn is more work: no longer ready for the user's Done (#4054)
    extra = extra.replace("{n}", str(n))
    conf = account.choose(lst, sid, acct, transcript(sid))
    # The done tasks' worktrees whose turn was still running when they were done; not this one's, made again by
    # place() for its turn (a done task's session given a message: #4013's crashed in a removed folder, #4015)
    tidy(but=n)
    kept = runs.remember(sid, dir=where, model=model, effort=effort, opener=opener, config=conf)
    runs.forget(sid, "asked")   # work in the session Ask began, where the work goes too (no worktree)
    resumed = bool(transcript(sid))
    if resumed:
        said = text if text is not None else (extra or GO_ON.format(n=n)) if kind == "do" \
            else prompt(kind, n, task, extra=extra)
        # What waited for a turn that never took it (a Stop, a turn that failed to start, #4015) goes first, in its
        # order, and in place of "go on": Continue then gives Claude what you wrote. A held process takes it itself
        left = "" if runs.held(sid) else runs.take_left(sid)
        if left:
            said = left if text is None and kind == "do" and not extra else left + "\n\n" + said
    else:
        said = first(n, task, text, kind, where, lst, extra)
    runs.launch(sid, n, f"#{n} {task.get('SUMMARY')}"[:NAME_CHARS], where, kind, said,
                kept.get("model", ""), kept.get("effort", ""), kept.get("opener", ""),
                config=account.env_value(conf) or "", env=connectors.env(lst),
                mcp=mcp_servers.servers(lst, conf, folder(lst)))
    return {"number": n, "session": sid, "resumed": resumed, "dir": where, "kind": kind,
            "model": kept.get("model", ""), "effort": kept.get("effort", ""), "account": account.name_of(conf)}


def terminal(ref, kind="do", text=None, model="", effort="", given="", background=False, acct=""):
    """The task's session in a terminal of its own (hypr/scripts/terminal-or-claude), resumed there: what the window
    doesn't do, or tasks_run's terminal. Not while a turn runs inside Tasks: two of them would write one
    conversation. background: without the keyboard, as `nightdrive ask --background` (another session opened it)."""
    task, n, sid, where, lst = session_of(ref, given)
    if runs.running(sid):
        raise ValueError(f"#{n} has a turn running here: Stop it first, or wait for it to end.")
    if remote.parse(where):
        raise ValueError(remote.terminal_hint(where, sid))
    conf = account.choose(lst, sid, acct, transcript(sid))
    kept = runs.remember(sid, dir=where, model=model, effort=effort, config=conf)
    resumed = bool(transcript(sid))
    argv = [str(TERMINAL), "--dir", where, "--name", f"#{n} {task.get('SUMMARY')}"[:NAME_CHARS], "--task", str(n)]
    argv += [x for k in ("model", "effort") if kept.get(k) for x in (f"--{k}", kept[k])]
    argv += ["--background"] if background else []
    argv += ["--plan"] if kind == "plan" else []
    if resumed:
        argv += ["--resume", sid] + (["--", text] if text else [])
    else:
        argv += ["--session-id", sid, "--", first(n, task, text, kind, where, lst)]
    # terminal-or-claude takes the account from CLAUDE_CONFIG_DIR, the default without it
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"}
    if account.env_value(conf):
        env["CLAUDE_CONFIG_DIR"] = account.env_value(conf)
    connectors.apply(env, mcp_servers.env(lst, conf, folder(lst)))
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True, env=env)
    return {"number": n, "session": sid, "resumed": resumed, "dir": where, "kind": kind,
            "model": kept.get("model", ""), "effort": kept.get("effort", ""), "account": account.name_of(conf)}


def say(ref, text, address="", replace=""):
    """What the user wrote in the task's view, to its session: typed into its terminal when one shows it (address,
    from the sessions bar's data), given to a turn running inside Tasks (sent, #4308; else queued), else a turn with it. A done
    task is opened again first (#4015): a message to it is more work, and its turn is that message, not "go on".
    replace: your queued message this one takes the place of (↑ in the field, #4052); when the turn has taken it
    already, this goes as a new message (replaced false)."""
    _, path, task = store.find(ref)
    if text.strip():
        track.answered(path, task)
        track.unready(ref)      # your message is its next turn, typed or queued too (#4054)
        _, path, task = store.find(ref)
    sid = task.get(SESSION)
    if replace and sid and runs.replace_queued(sid, replace, text):
        return {"number": numbering.number(task), "typed": False, "queued": True, "replaced": True, "reopened": False}
    if not text.strip():
        raise ValueError("The session has taken it already: it can't be taken back.")
    reopened = store.is_done(task)
    if reopened:
        store.reopen(task)
        store.save(path, task)
    sid = task.get(SESSION)
    if sid and runs.running(sid):
        q = runs.say(sid, text) == "queued"
        return {"number": numbering.number(task), "typed": False, "queued": q, "sent": not q, "replaced": False, "reopened": reopened}
    if address:
        if str(COMPANION) not in sys.path:
            sys.path.insert(0, str(COMPANION))
        import control
        control.type_text(address, text, True)
        return {"number": numbering.number(task), "typed": True, "replaced": False, "reopened": reopened}
    return dict(start(ref, last_mode(sid), text), typed=False, queued=False, replaced=False, reopened=reopened)


def last_mode(sid):
    """The mode of the session's last turn inside Tasks (an answer in a plan's talk stays in plan mode until the plan
    is approved: plan_mode.approved makes it do); do else"""
    if not sid:
        return "do"
    try:
        return json.loads(runs.files(sid)["spec"].read_text(encoding="utf-8")).get("mode", "do")
    except (OSError, ValueError):
        return "do"


def permit(ref, allow, chosen=(), said=""):
    """Allow or Deny what the task's turn waits for (permit.py's question); chosen: a question's answers; said: the
    user's words in their place (with deny)"""
    _, path, task = store.find(ref)
    sid = task.get(SESSION)
    if not sid:
        raise ValueError(f"#{numbering.number(task)} has no session.")
    ask = runs.answer(sid, allow, chosen, said)
    track.answered(path, task)
    return {"number": numbering.number(task), "tool": ask["tool"], "allowed": allow}


def stop(ref):
    _, _, task = store.find(ref)
    sid = task.get(SESSION)
    if not sid or not (runs.running(sid) or runs.held(sid)):      # held: a command in the background (#4009)
        raise ValueError(f"#{numbering.number(task)} has no turn running.")
    runs.stop(sid)
    return {"number": numbering.number(task), "stopped": True}


# The worktree (#3905)

def worktree_of(lst, task, repo=""):
    """The task's worktree, or None (always for a project on another computer: Tasks makes none there). repo: its
    worktree of that repo (#4212: a run may make one in another repo too), an error when it has none there"""
    if remote.parse(folder(lst)):
        return None
    n = numbering.number(task)
    if repo:
        wt = worktree.of_repo(n, repo)
        if not wt:
            raise ValueError(f"#{n} has no worktree of {repo}.")
        return wt
    return worktree.find(n, folder(lst))


def waiting_of(lst, task, repo=""):
    """The worktree Land lands and Try tries: repo's when named, else the project's own, unless its branch has
    nothing to land and exactly one other repo's has (#4212: #4198's dotfiles branch had landed, and Land without a
    repo said "has nothing that dev doesn't have" while nightdrive-companion's waited)"""
    wt = worktree_of(lst, task, repo)
    if repo or remote.parse(folder(lst)) or (wt and not worktree.landed(wt, numbering.number(task))):
        return wt
    n = numbering.number(task)
    others = [w for w, m in worktree.every() if m == n and w != wt and not worktree.landed(w, n)]
    return others[0] if len(others) == 1 else wt


def land(ref, repo=""):
    """tasks_land: the task's branch into its project's checkout (worktree.land), and the worktree removed when
    the task is done already. repo: which of its worktrees, when it has them in more than one repo (#4212)"""
    lst, _, task = store.find(ref)
    n = numbering.number(task)
    wt = waiting_of(lst, task, repo)
    if not wt:
        raise ValueError(f"#{n} has no worktree: its work is in its project's checkout.")
    out = dict(worktree.land(wt, n), repo=worktree.repo_of(wt))
    if out["landed"]:
        landing.record(n, out)
        # The release's line and the notes named the commits before the rebase: now they name the landed ones
        out["rehashed"] = rehash.notes(out.pop("rewritten", {}))
    out["number"] = n
    out["removed"] = n in tidy(only=n)["removed"] if store.is_done(task) else False
    return out


def card(ref, repo=""):
    """What tasks_land's confirmation card shows: the branch, where it goes and its commits"""
    lst, _, task = store.find(ref)
    n = numbering.number(task)
    wt = waiting_of(lst, task, repo)
    if not wt:
        raise ValueError(f"#{n} has no worktree: its work is in its project's checkout.")
    i = worktree.info(wt, n)
    return {"Task": f"#{n} {task.get('SUMMARY')}", "Into": f"{i['base']} in {i['checkout']}",
            "Commits": "\n".join(i["commits"]) or "none"}


def land_state(ref, repo=""):
    """Where the task's branch stands, for a Land button outside Tasks (Inbox's, #3971): ready (commits its
    checkout's branch doesn't have yet), landed (none, and a landing not taken back) or nothing (neither), with the
    commits to land or the landings' heads. repo: its worktree of that repo, and that repo's landings (#4212)"""
    lst, _, task = store.find(ref)
    n = numbering.number(task)
    wt = waiting_of(lst, task, repo) if not repo or worktree.of_repo(n, repo) else None
    i = worktree.info(wt, n) if wt else {}
    rows = [r for r in landing.pending(n) if not repo or Path(r["checkout"]).name == repo]
    ahead = i.get("commits") or []
    state = "ready" if ahead else "landed" if rows else "nothing"
    return {"number": n, "state": state, "commits": ahead, "base": i.get("base") or (rows[0]["base"] if rows else ""),
            "checkout": i.get("checkout") or (rows[0]["checkout"] if rows else ""),
            "landed": [r["head"][:9] for r in rows], "title": task.get("SUMMARY"),
            "repo": worktree.repo_of(wt) if wt else repo}


def worktree_state(lst, task):
    """For tasks show: the worktree, its branch, where it lands and the commits not there yet"""
    wt = worktree_of(lst, task)
    if not wt:
        return None
    try:
        return worktree.info(wt, numbering.number(task))
    except ValueError as e:
        return {"worktree": str(wt), "error": str(e)}


def try_it(ref, target="", list_only=False, repo=""):
    """Try (trial.py): what the task's worktree has to try, or one of them opened"""
    import trial    # here: only Try needs it
    lst, _, task = store.find(ref)
    n = numbering.number(task)
    wt = waiting_of(lst, task, repo)
    if not wt:
        raise ValueError(f"#{n} has no worktree: its change is in its project's checkout already.")
    if list_only:
        return {"number": n, "worktree": str(wt), "targets": trial.targets(wt, n)}
    return dict(trial.open_target(wt, n, target), number=n)


def tidy(only=None, but=None):
    """Removes the worktrees of done tasks whose branch has landed and whose session runs no turn (its folder is
    the turn's); only: that task's alone; but: not that task's (one about to start a turn). Returns the numbers
    removed and what was kept, {number: why}."""
    removed, kept = [], {}
    for wt, n in worktree.every():
        if (only is not None and n != only) or (but is not None and n == but):
            continue
        try:
            _, _, task = store.find(str(n))
        except (ValueError, store.NotFound):
            continue    # another computer's number, or a task deleted: `tasks worktrees` shows it
        sid = task.get(SESSION)
        if not store.is_done(task) or (sid and runs.running(sid)) or not worktree.landed(wt, n):
            continue
        import handoff  # here: handoff imports this file
        if sid and handoff.in_terminal(sid):
            continue    # a terminal works in it: the next tidy, once it has closed
        try:
            why = worktree.remove(wt, n)
        except ValueError as e:     # its repo moved or broke: left as it is
            why = str(e)
        if why:
            kept[n] = why
        else:
            removed.append(n)
    return {"removed": removed, "kept": kept}
