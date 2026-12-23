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
import build
import connectors
import lander
import landing
import mcp_servers
import numbering
import one_run
import pending
import rehash
import remote
import runs
import scope
import session_index
import store
import track
import user_given
import worktree
from folders import FOLDERS, WORKTREES, folder, folders, set_folder, set_worktree, worktree_on, worktree_settings  # noqa: F401
from ics import Line
from prompts import (ASKED_NOTE, DO, GO_ON, HEAD, LAND, PLAN, WAITS, WAITS_WORKTREE, WORKTREE,  # noqa: F401
                     brief, prompt)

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
    return session_index.find(sid, config_dirs())     # one scandir per process, not a glob per task (#4381)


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
    comes last, marked pending (pending.py, #3926). The tasks its session added are cards among its lines
    (added_card.py, #4481)."""
    import added_card
    asked = transcript(task.get(ASKED))
    out = reader().whole(asked) if asked else []
    path = transcript(task.get(SESSION))
    out += added_card.lines(task.get(SESSION), reader().whole(path, stamps=True) if path else [])
    return pending.lines(task.get(SESSION), out, path)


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


def place(lst, sid, given, n, ask=False, uid=""):
    """Where the session works: the folder given, else the one it was started in (a conversation is found only from
    there), else its project's, or task n's worktree of it (worktree.py). A given one can't move a conversation that
    has begun elsewhere. A worktree removed once its task was done is made again at the same place, on its branch.
    uid: the task's, kept in its worktree (worktree_own.py). ask: a new session for Ask's question, which only reads: the project's folder itself, no worktree made for it."""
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
    if kept and os.path.isdir(kept) and not worktree.own.half_made(kept):    # one cut off is made again (#4698)
        return kept
    where = folder(lst)
    if not where:
        raise ValueError(f"{lst['name']} has no folder for Claude to work in on this computer: "
                         f"tasks folder {lst['name']!r} PATH sets one.")
    if remote.parse(where):
        return where
    if worktree.ours(kept) or (not kept and not ask and worktree_on(lst, where)):
        return worktree.ensure(where, n, uid)
    return where


def session_of(ref, given="", kind="do"):
    """The task, its number, its session id (given now if it has none), the folder it works in and its list. Work
    (do, plan) on a task whose session only answered Ask's questions, somewhere else than the work goes, sets that
    one aside (set_aside) and begins a new one."""
    with store.locked():
        lst, path, task = store.find(ref)
        if numbering.number(task) is None:
            numbering.give(task)
            store.save(path, task)
    sid, n, aside = task.get(SESSION), numbering.number(task), ""
    if sid and kind != "ask" and runs.settings(sid).get("asked"):
        fresh = place(lst, "", given, n, uid=task.get("UID"))
        if fresh != runs.settings(sid).get("dir") and not runs.running(sid):
            sid, aside = "", sid
    where = place(lst, sid, given, n, kind == "ask", task.get("UID"))        # git's time, a new worktree: not under the lock
    with store.locked():
        lst, path, task = store.find(ref)
        if aside:
            set_aside(task, aside)
        if not sid:
            sid = str(uuid.uuid4())
            task.put(Line(SESSION, {}, sid))
            store.save(path, task)
    return task, n, sid, where, lst


def set_aside(task, sid):
    """The Ask session out of the way of the work: kept for the thread (ASKED), no longer the task's session"""
    task.put(Line(ASKED, {}, sid))
    task.remove(SESSION)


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
    top, base = worktree.target(where, n)     # as ensure() kept them (#4696)
    # The button's word is the project's (#3991): its own, else made from its branch, not Nightdrive's "Vie deviin"
    land = LAND[landing.mode(lst) if lst else landing.ASK].format(base=base, n=n, word=landing.word(lst, base))
    said += WORKTREE.format(wt=where, branch=worktree.BRANCH.format(n=n), base=base, top=top, land=land, n=n)
    return said + build.prompt_line()     # no "send a TestFlight build" steps where a button collects them (#4393)


def start(ref, kind="do", text=None, model="", effort="", given="", opener="", acct="", extra=""):
    """A turn of the task's session inside Tasks (runs.py): the first with the task as its prompt (or text, with
    the task's line before it), a later one with text, else Create plan's prompt again or "go on". kind: do or plan.
    model, effort, the folder and the opener are what is given, else what the session was started with
    (runs.remember): a reply from the window keeps them. acct: the Claude account's name for a new session
    (account.py: one begun stays on its own). extra: an Ask menu row's prompt (#3980, {n} its number): after the task's
    first prompt, in place of "go on", after Create plan's again.
    Returns what was done. One run at a time (one_run.py, #4336): another start of the task waits for this one, and
    while its turn is alive a start without text is refused, one with text given to that turn (already: true)."""
    with one_run.starting(store.find(ref)[2]):
        return _start(ref, kind, text, model, effort, given, opener, acct, extra)


def _start(ref, kind, text, model, effort, given, opener, acct, extra):
    task, n, sid, where, lst = session_of(ref, given, kind)
    user_given.note(user_given.of_task(task), text)     # before its turn, which may read it at once (#4624)
    typed = in_its_terminal(ref, n, sid, text)
    if typed:
        return dict(typed, kind=kind, dir=where)
    if one_run.alive(sid):
        if text is None:
            one_run.refuse(n, sid, "Create plan" if kind == "plan" else "Do task")
        kept = runs.settings(sid)
        return {"number": n, "session": sid, "resumed": True, "dir": kept.get("dir", where), "kind": kind,
                "model": kept.get("model", ""), "effort": kept.get("effort", ""), "account": "",
                "already": True, "delivered": runs.say(sid, text)}
    track.unready(ref)     # a new turn is more work: no longer ready for the user's Done (#4054)
    extra = extra.replace("{n}", str(n))
    began = account.of_session(sid, transcript(sid))
    conf = account.choose(lst, sid, acct, transcript(sid))
    note = account.fallback(lst, acct, conf, began)     # an account turned off, passed over (#5230)
    # The done tasks' worktrees whose turn was still running when they were done; not this one's, made again by
    # place() for its turn (a done task's session given a message: #4013's crashed in a removed folder, #4015)
    tidy(but=task.get("UID"))
    kept = runs.remember(sid, dir=where, model=model, effort=effort, opener=opener, config=conf)
    if kept.get("asked"):
        kept = runs.remember(sid, unruled=True)     # every turn of it: Ask's rules may be recorded in it (#5078)
    runs.forget(sid, "asked")   # work in the session Ask began, where the work goes too (no worktree)
    resumed = bool(transcript(sid))
    left = []
    try:
        if resumed:
            said = text if text is not None else (extra or GO_ON.format(n=n)) if kind == "do" \
                else prompt(kind, n, task, extra=extra)
            # What waited for a turn that never took it (a Stop, a turn that failed to start, #4015) goes first, in its
            # order, and in place of "go on": Continue then gives Claude what you wrote. A held process takes it itself
            left = [] if runs.held(sid) else runs.take_left(sid)
            if left:
                said = "\n\n".join(left + ([] if text is None and kind == "do" and not extra else [said]))
        else:
            said = first(n, task, text, kind, where, lst, extra)
        how = runs.launch(sid, n, f"#{n} {task.get('SUMMARY')}"[:NAME_CHARS], where, kind, said,
                          kept.get("model", ""), kept.get("effort", ""), kept.get("opener", ""),
                          config=account.env_value(conf) or "", env=connectors.env(lst),
                          mcp=mcp_servers.servers(lst, conf, folder(lst)), unruled=bool(kept.get("unruled")))
    except BaseException:
        runs.put_back(sid, left)        # its turn didn't come: they wait on (#4703). text is its sender's to try again
        raise
    out = {"number": n, "session": sid, "resumed": resumed, "dir": where, "kind": kind,
           "model": kept.get("model", ""), "effort": kept.get("effort", ""), "account": account.name_of(conf)}
    if note:
        out["note"] = note
    return out if how == "turn" else dict(out, already=True, delivered=how)


def in_its_terminal(ref, n, sid, text):
    """A session a terminal shows takes no turn inside Tasks (#4708): a second Claude resumed beside it would write
    the same conversation in the same worktree. What is written is typed into the terminal (handoff.type_in: a
    countdown, never while it waits for an answer); a start without text is refused. None when no terminal shows it.
    Only a session begun can be in one, so a new task's start doesn't ask claude-sessions"""
    if not sid or not transcript(sid):
        return None
    import handoff  # here: handoff imports this file
    row = handoff.in_terminal(sid)
    if not row:
        return None
    if not (text or "").strip():
        raise ValueError(f"#{n}'s session is open in a terminal: go on there, or close it first.")
    handoff.type_in(row, text)
    import began
    began.began(ref)        # its turn in a terminal: no turn.py to say so (#4235)
    return {"number": n, "session": sid, "resumed": True, "model": "", "effort": "", "account": "",
            "typed": True, "already": True, "delivered": "typed"}


def terminal(ref, kind="do", text=None, model="", effort="", given="", background=False, acct=""):
    """The task's session in a terminal of its own (hypr/scripts/terminal-or-claude), resumed there: what the window
    doesn't do, or tasks_run's terminal. Not while a turn runs inside Tasks: two of them would write one
    conversation. background: without the keyboard, as `nightdrive ask --background` (another session opened it)."""
    with one_run.starting(store.find(ref)[2]):
        return _terminal(ref, kind, text, model, effort, given, background, acct)


def _terminal(ref, kind, text, model, effort, given, background, acct):
    task, n, sid, where, lst = session_of(ref, given)
    if one_run.alive(sid):
        raise ValueError(f"#{n} has a turn running here: Stop it first, or wait for it to end.")
    if runs.held(sid):      # Claude kept for its background command: a terminal would be a second one beside it (#4708)
        raise ValueError(f"#{n}'s Claude still runs a command in the background here: Stop it first.")
    if remote.parse(where):
        raise ValueError(remote.terminal_hint(where, sid))
    began = account.of_session(sid, transcript(sid))
    conf = account.choose(lst, sid, acct, transcript(sid))
    note = account.fallback(lst, acct, conf, began)     # an account turned off, passed over (#5230)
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
    # NIGHTDRIVE_MCP*: the tool call's that opens it (tasks_run terminal), which its own commands aren't (action_gate)
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR" and not k.startswith("NIGHTDRIVE_MCP")}
    if account.env_value(conf):
        env["CLAUDE_CONFIG_DIR"] = account.env_value(conf)
    connectors.apply(env, mcp_servers.env(lst, conf, folder(lst)))
    # in a scope of its own: started from a turn's unit (the PM's tasks_run), it closed when that turn ended (#5507)
    scope.start(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
               start_new_session=True, env=env)
    out = {"number": n, "session": sid, "resumed": resumed, "dir": where, "kind": kind,
           "model": kept.get("model", ""), "effort": kept.get("effort", ""), "account": account.name_of(conf)}
    return dict(out, note=note) if note else out


def say(ref, text, address="", replace=""):
    """What the user wrote in the task's view, to its session: typed into its terminal when one shows it (address,
    from the sessions bar's data), given to a turn running inside Tasks (sent, #4308; else queued), else a turn with it. A done
    task is opened again first (#4015): a message to it is more work, and its turn is that message, not "go on".
    replace: your queued message this one takes the place of (↑ in the field, #4052); when the turn has taken it
    already, this goes as a new message (replaced false)."""
    _, _, task = store.find(ref)
    user_given.note(user_given.of_task(task), text)
    if text.strip():
        track.answered(task)
        track.unready(ref)      # your message is its next turn, typed or queued too (#4054)
        _, _, task = store.find(ref)
    sid = task.get(SESSION)
    if replace and sid and runs.replace_queued(sid, replace, text):
        return {"number": numbering.number(task), "typed": False, "queued": True, "replaced": True, "reopened": False}
    if not text.strip():
        raise ValueError("The session has taken it already: it can't be taken back.")
    with store.locked():
        _, path, task = store.find(ref)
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
    out = start(ref, last_mode(sid), text)     # typed into a terminal that shows it (in_its_terminal, #4708)
    return dict(out, typed=out.get("typed", False), replaced=False, reopened=reopened, **runs.went(out))


def last_mode(sid):
    """The mode of the session's last turn inside Tasks (an answer in a plan's talk stays in plan mode until the plan
    is approved: plan_mode.approved makes it do); do else"""
    if not sid:
        return "do"
    try:
        return json.loads(runs.files(sid)["spec"].read_text(encoding="utf-8")).get("mode", "do")
    except (OSError, ValueError):
        return "do"


def permit(ref, allow, chosen=(), said="", request=None):
    """Allow or Deny what the task's turn waits for (permit.py's question); chosen: a question's answers; said: the
    user's words in their place (with deny); request: the ask they answer, no other (runs.answer)"""
    _, _, task = store.find(ref)
    sid = task.get(SESSION)
    if not sid:
        raise ValueError(f"#{numbering.number(task)} has no session.")
    ask = user_given.answer(user_given.of_task(task), sid, allow, chosen, said, request)
    track.answered(task)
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
        wt = worktree.of_repo(n, repo, task.get("UID"))
        if not wt:
            raise ValueError(f"#{n} has no worktree of {repo}.")
        return wt
    return worktree.find(n, folder(lst), task.get("UID"))


def waiting_of(lst, task, repo=""):
    """The worktree Land lands and Try tries: repo's when named, else the project's own, unless its branch has
    nothing to land and exactly one other repo's has (#4212: #4198's dotfiles branch had landed, and Land without a
    repo said "has nothing that dev doesn't have" while nightdrive-companion's waited)"""
    wt = worktree_of(lst, task, repo)
    if repo or remote.parse(folder(lst)) or (wt and not worktree.landed(wt, numbering.number(task))):
        return wt
    n = numbering.number(task)
    others = [w for w, m in worktree.every() if m == n and w != wt and worktree.whose(w) in ("", task.get("UID"))
              and not worktree.landed(w, n)]
    return others[0] if len(others) == 1 else wt


merged = None   # (checkout, before, after) of the last land's merge, for the reloads even if what follows fails


def land(ref, repo=""):
    """tasks_land: the task's branch into its project's checkout (lander.land), and the worktree removed when
    the task is done already. repo: which of its worktrees, when it has them in more than one repo (#4212). Under the
    repo's land lock (#4699), the landing written down before its merge and confirmed after it. Hyprland and
    the signal bus aren't reloaded here: out["moved"] is for the caller, once all else is done (hypr_reload.after,
    signals_reload.after)."""
    import land_lock    # here: only a landing needs it
    lst, _, task = store.find(ref)
    n = numbering.number(task)
    wt = waiting_of(lst, task, repo)
    if not wt:
        raise ValueError(f"#{n} has no worktree: its work is in its project's checkout.")
    uid = task.get("UID")
    with land_lock.held(wt):
        try:
            out = dict(lander.land(wt, n, lambda row: landing.intend(n, row, uid)), repo=worktree.repo_of(wt))
        except BaseException:
            try:
                landing.settled()   # an intended landing that didn't merge goes; one that did is kept
            except Exception:       # noqa: BLE001 - the land's own error is the one to tell
                pass
            raise
        if out["landed"]:
            global merged
            merged = out["moved"] = (out["checkout"], out["before"], out["full"])
            landing.confirm(n, out, uid)
    if out["landed"]:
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
    wt = waiting_of(lst, task, repo) if not repo or worktree.of_repo(n, repo, task.get("UID")) else None
    i = worktree.info(wt, n) if wt else {}
    rows = [r for r in landing.pending(n, uid=task.get("UID")) if not repo or Path(r["checkout"]).name == repo]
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
    """The worktrees of done, landed tasks nobody works in removed (worktree_tidy.py); only: that task's alone (its
    number); but: not that task's (its UID: its worktree may be under another number, renumbered). Returns the numbers removed and what was kept, {number: why}."""
    import worktree_tidy    # here: it imports this file
    return worktree_tidy.tidy(only, but)
