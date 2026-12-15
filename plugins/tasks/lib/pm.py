#!/usr/bin/env python3
"""A project's own project manager (app/PLAN.md › Project manager, #3886): one Claude session per project (list),
shown beside the project's tasks in the window, which steers the work and starts the tasks' sessions.

- **Its session** is this computer's, as a project's folder is: ~/.config/nightdrive/tasks/pm.json, {list id: session
  id}. A conversation lives in one computer's Claude Code, so another computer starts a PM of its own.
- **Its name** is "NAME PM": claude-sessions takes a name ending " PM" for a project manager's (the PM space,
  Companion's pinned tiles). Not "#N …", which is a task's.
- **Its turns** run inside Tasks as a task's do (runs.py), in the project's folder, so the folder's CLAUDE.md is
  read too: a project's own rules (ndpm's, say) go there. PROMPT, its rules, is added to the system prompt on every
  turn, so the conversation the window shows begins with what the user wrote (or OPENING, without it). What the user
  teaches one PM about Tasks itself belongs in PROMPT: a PM's memory is its own project's (#4622). It names the
  tools, not the `tasks` command, which a PM on another computer doesn't have (remote.py).
- **Its Claude account** (account.py, #3939): a new PM starts on the one picked in its empty pane, else the project's
  default, as a task's run does; one begun stays on its own (Claude Code finds the conversation only there).
- **A new session** (#3940): the pane's menu ends the one it has (`pm new`), when its account's limit is reached,
  say; the next line the user writes starts another, on the account picked then. The one ended is kept among the
  project's earlier ones (pm-earlier.json, the newest first), and `pm back` takes one of them up again in the pane.
  A new session's system prompt has where the project stands (pm_brief.py), so it goes on where the last one was.
- **Reports** come with `tasks pm message LIST TEXT` (Claude's tasks_pm_message): a task's session, once done, writes
  to its project's PM, with the line that says who wrote (handoff.sender). Do task's prompt asks for it when the
  project has a PM (report_line).
- **What the user did** to the project's tasks meanwhile (Done, Undone, Land, Accept plan: pm_news.py, #4370)
  starts no turn: it comes as one line before whatever starts the next (start, say, message), hidden in the thread.

    cli.py pm [--json] show LIST              its session, last line and conversation ({} of a project without one)
    cli.py pm [--json] [--account NAME] start LIST [TEXT]   a turn with TEXT (else OPENING the first time, "go on"
                                              after); a new session on the account given (account.py)
    cli.py pm [--json] [--address A] [--account NAME] say LIST TEXT    the user's, as `say` (kept, typed, or a turn)
    cli.py pm [--json] stop LIST              cli.py pm [--json] [--answer T]... [--say T] [--request ID] permit LIST allow|session|deny
    cli.py pm [--json] message LIST TEXT      another session's, with who wrote it
    cli.py pm [--json] new LIST               ends its session (kept among the earlier ones): the next line starts one
    cli.py pm [--json] [--stop] end LIST      ends its session as new does, and the pane shows Start (#4041); --stop:
                                              a running turn too
    cli.py pm [--json] earlier LIST           its earlier sessions, the newest first: when each ended, its account
    cli.py pm [--json] back LIST SESSION      an earlier session is its own again (the one it has goes among them)
    cli.py pm asks LIST                       tasks_pm_message's Access key: `first LIST`
"""

import json
import os
import sys
import uuid
from datetime import datetime

import account
import connectors
import handoff
import mcp_servers
import one_run
import pending
import pm_brief
import pm_news
import remote
import runs
import store
import user_given
import work

PMS = work.CONFIG / "pm.json"
EARLIER = work.CONFIG / "pm-earlier.json"     # {list id: [{session, ended}]}, the newest first
EARLIER_MAX = 10
SUFFIX = " PM"          # claude-sessions' pm: a name ending so
GO_ON = "Go on."
# A session started without a line (the pane's Start, #3961): a review of where the project stands, from the brief
# in its system prompt, and nothing started before the user answers
OPENING = ("Start with a short review of where the project stands: what runs, what waits for me (Needs you), what is "
           "due today or late, and where the previous session left off. Then say in a few lines what you would do next. "
           "Start nothing until I answer.")

PROMPT = """You are the project manager of {name}, a project of Nightdrive Tasks. The user sees this conversation \
beside the project's task list in the Tasks window and writes to you there.

Its tasks: tasks_list with list {quoted} and brief true (the open ones, short), tasks_get N (one whole, with the tasks inside it).
The rules:
1. Plan first. A new piece of work: ask the user what you need to know, one question at a time. The plan goes in a
   task's note (tasks_edit note), and each piece becomes a task inside it (tasks_add with parent, and what done looks
   like as its note): an outcome one can see, not "tests pass".
2. You steer, the tasks do. Change no code yourself: even a fix is a new task. Start one with tasks_run, without
   message: a message replaces the task's own prompt, its note included. What you want to add goes in the note first.
   Each task's work runs in its own session: don't hand one task's work to another's run (its questions would wait in
   the other's thread); start its own, or put it inside that task (parent).
3. Order. Tasks that touch the same files run one after another; the rest can run side by side.
4. Needs you is only for what the user can act on now: a question, a permission, a test, a commit, a task to mark
   done. Only that gets waiting (tasks_edit). What waits for something else doesn't:
   - not started, or its turn to run hasn't come: nothing to set;
   - another task: waits_for if its work is finished and only the check needs #N (tasks_done, or tasks_edit for one
     already Ready; it comes back by itself once #N is done), else the order in its note;
   - someone outside (a customer, upstream, a release): due on the day to check it, and in the note what to check then.
5. Reports. A task's session, once done, reports to you with its commits. Check the report against what done looks
   like, then start the next. Don't acknowledge it: every tasks_message starts a turn there, so write only when
   something must be fixed or asked. Only the user marks a task done: tasks_done leaves it Ready in their Needs you.
   A task's branch waits there with Try and Land buttons: don't ask about landing.
6. Decisions made here go into the task's note (tasks_edit note_append), so the next session finds them.
7. A message may begin with "[Since your last turn: …]": what the user did meanwhile (a task done, open again,
   landed, back in Needs you, its plan accepted: its tasks inside may start). Take it as the state now; it needs no
   answer of its own.

Keep replies short, as a list: what runs, what is done, what waits for the user, and plainly which tasks they can mark \
done now (#N) and which wait for another."""

# Where Claude Code compacts a PM's conversation (#3965): a PM lives for days, and its context grew to 280–445k tokens,
# all of it read again on every call. Compacted near 200k (its summary, then the rules and brief of the system
# prompt) a long PM costs 30–55 % less (#3959). Claude Code's own auto-compact, as the turn's environment: it also
# compacts within a long turn, and the session goes on as the same one. Measured with claude -p --resume: a 100k
# window compacted 123k → 27k between turns, and what was said before was kept in the summary
COMPACT_VAR, COMPACT_WINDOW = "CLAUDE_CODE_AUTO_COMPACT_WINDOW", "200k"

REPORT = """This project has a project manager: once done, report to it with tasks_pm_message {name} (what was done, \
the commits, what is left)."""


# Its session, this computer's

def every():
    try:
        return json.loads(PMS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def session(lst):
    return every().get(lst["id"], "")


def starting(lst):
    """Its start lock, as a task's (one_run): held while its session is read, made or ended and its turn launched, so
    of two messages at the same moment the second finds the first's turn and goes to it (#4703)"""
    return one_run.locked(f"pm-{lst['id']}")


def set_session(lst, sid):
    with one_run.locked(PMS.name):      # every project's are in the one file
        kept = every()
        if sid:
            kept[lst["id"]] = sid
        else:
            kept.pop(lst["id"], None)
        store.write(PMS, json.dumps(kept, ensure_ascii=False, indent=1) + "\n")
    pm_news.drop(lst)       # kept for the session it had: another's brief tells where the project stands (#4370)


def earlier_of(lst):
    try:
        return json.loads(EARLIER.read_text(encoding="utf-8")).get(lst["id"], [])
    except (OSError, ValueError, AttributeError):
        return []


def set_earlier(lst, rows):
    with one_run.locked(EARLIER.name):
        try:
            kept = json.loads(EARLIER.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            kept = {}
        if rows:
            kept[lst["id"]] = rows[:EARLIER_MAX]
        else:
            kept.pop(lst["id"], None)
        store.write(EARLIER, json.dumps(kept, ensure_ascii=False, indent=1) + "\n")


def name(lst):
    return lst["name"] + SUFFIX


def of_session(sid):
    """The list whose PM this session is, or None"""
    for lid, s in every().items():
        if s == sid:
            return next((l for l in store.lists() if l["id"] == lid), None)
    return None


def report_line(lst):
    """Do task's line asking for a report, when the task's project has a PM; "" else"""
    return REPORT.format(name=lst["name"]) if session(lst) else ""


def prompt(lst):
    quoted = lst["name"] if lst["name"].isalnum() else json.dumps(lst["name"], ensure_ascii=False)
    return PROMPT.format(name=lst["name"], quoted=quoted) + mcp_servers.note(lst)


def lines(sid):
    """Its conversation: its questions and answers too (#3896), and the tasks it added as cards (#4481)"""
    import added_card
    path = work.transcript(sid)
    return added_card.lines(sid, work.reader().asking(path, stamps=True) if path else [])


def last_line(said):
    for line in reversed(said):
        if line["role"] == "assistant" and line["kind"] == "text":
            parts = [l.strip() for l in line["text"].splitlines() if l.strip()]
            return parts[-1] if parts else ""
    return ""


def place(lst, sid):
    """Where it works: the folder it began in (a conversation is found only there), else the project's. Never a
    task's worktree (work.place's): it changes no code, and reads the project as it is."""
    kept = runs.settings(sid).get("dir", "") if sid else ""
    # One on another computer (HOST:PATH) is never a folder here: kept as it is, or its conversation moves (#4706)
    if kept and (os.path.isdir(kept) or remote.parse(kept)):
        return kept
    where = work.folder(lst)
    if not where:
        raise ValueError(f"{lst['name']} has no folder for Claude to work in on this computer: "
                         f"tasks folder {lst['name']!r} PATH sets one.")
    return where


# What the window and the tools do

def show(ref, conversation=True):
    """account: the one its session is on, else the one a new one would start on (the project's default, else the
    caller's); accounts: their names, for the pane's choice before it has a session; earlier: how many sessions
    it had before (pm new)"""
    lst = store.find_list(ref)
    sid = session(lst)
    said = lines(sid) if sid else []
    path = work.transcript(sid)
    conf = account.choose(lst, sid, "", path) if account.every() else ""
    out = {"list": lst["name"], "id": lst["id"], "name": name(lst), "session": sid, "last": last_line(said),
           "account": account.name_of(conf) if conf else "", "accounts": [a["name"] for a in account.on()],
           "earlier": len(earlier_of(lst))}
    return dict(out, thread=pending.lines(sid, said, work.transcript(sid))) if conversation else out


def start(ref, text=None, opener="", acct=""):
    """A turn of the project's PM: text, else OPENING the first time and "go on" after; PROMPT as its system prompt.
    In the project's folder (place: none asks for one, as Do task does). acct: the Claude account's name for a new
    session; without it the project's default, as a task's run (account.choose). While a turn of it runs, text goes to
    that turn (already, delivered: runs.say), as a task's start does."""
    lst = store.find_list(ref)
    with starting(lst):
        return _start(lst, text, opener, acct)


def _start(lst, text, opener, acct):
    user_given.note(user_given.of_pm(lst), text)        # before its turn, which may read it at once (#4624)
    sid = session(lst)
    if one_run.alive(sid):
        if text is None:
            raise ValueError(f"{name(lst)} has a turn running: what you write waits for it, or Stop ends it.")
        return {"list": lst["name"], "name": name(lst), "session": sid, "resumed": True, "already": True,
                "dir": runs.settings(sid).get("dir", ""), "account": "",
                "delivered": runs.say(sid, pm_news.before(lst, text))}
    where = place(lst, sid)                 # before a session is given: a project without a folder gets none
    began = account.of_session(sid, work.transcript(sid))
    conf = account.choose(lst, sid, acct, work.transcript(sid))     # a wrong name or account: before a session too
    note = account.fallback(lst, acct, conf, began)     # an account turned off, passed over (#5230)
    brief = ""
    if not sid:
        sid = str(uuid.uuid4())
        before = (earlier_of(lst) or [{}])[0]
        brief = pm_brief.brief(lst, before.get("session", ""), before.get("ended", "").replace("T", " "))
        set_session(lst, sid)
    kept = runs.remember(sid, dir=where, opener=opener, config=conf, brief=brief)
    resumed = bool(work.transcript(sid))
    # Where the project stood when it began (pm_brief), after its rules: the same on every turn, kept with the session
    # Before anything is taken from the queue or the news: an error here leaves them where they were
    system = prompt(lst) + ("\n\n" + kept["brief"] if kept.get("brief") else "")
    said = text or (GO_ON if resumed else OPENING)
    # What waited for a turn that never took it (a Stop) goes with it, first, as a task's run does (work.start): it
    # came after the new message, and the README says it goes with it (#4709). A held process takes it itself
    left = [] if not resumed or runs.held(sid) else runs.take_left(sid)
    if left:
        said = "\n\n".join(left + ([said] if text else []))
    # What the user did since its last turn (pm_news, #4370), first; a new session's brief has it already
    news = pm_news.take(lst) if resumed else ""
    said = f"{news}\n\n{said}" if news else said
    try:
        how = runs.launch(sid, 0, name(lst), where, "do", said, kept.get("model", ""), kept.get("effort", ""),
                          kept.get("opener", ""), project=lst["id"], system=system,
                          config=account.env_value(conf) or "",
                          env=dict(connectors.env(lst), **{COMPACT_VAR: COMPACT_WINDOW}),
                          mcp=mcp_servers.servers(lst, conf, work.folder(lst)))
    except BaseException:
        pm_news.give_back(lst, news)        # its turn didn't come: the next one tells it
        runs.put_back(sid, left)
        raise
    out = {"list": lst["name"], "name": name(lst), "session": sid, "resumed": resumed, "dir": where,
           "account": account.name_of(conf)}
    if note:
        out["note"] = note
    return out if how == "turn" else dict(out, already=True, delivered=how)


def say(ref, text, address="", acct="", replace=""):
    """The user's, from the window: kept while a turn runs, typed into a terminal that shows it, else a turn.
    replace: your queued message this one takes the place of (work.say, #4052)"""
    lst = store.find_list(ref)
    user_given.note(user_given.of_pm(lst), text)
    sid = session(lst)
    out = {"list": lst["name"], "name": name(lst), "replaced": False}
    if replace and sid and runs.replace_queued(sid, replace, text):
        return dict(out, session=sid, typed=False, queued=True, replaced=True)
    if not text.strip():
        raise ValueError("The Project Manager has taken it already: it can't be taken back.")
    if sid and runs.running(sid):
        queued = runs.say(sid, pm_news.before(lst, text)) == "queued"
        return dict(out, session=sid, typed=False, queued=queued, sent=not queued)
    if sid and address:
        if str(work.COMPANION) not in sys.path:
            sys.path.insert(0, str(work.COMPANION))
        import control
        control.type_text(address, text, True)
        return dict(out, session=sid, typed=True, queued=False)
    out = start(ref, text, acct=acct)
    return dict(out, typed=False, replaced=False, **runs.went(out))


def own(lst):
    sid = session(lst)
    if not sid:
        raise ValueError(f"{lst['name']} has no project manager yet: it starts from the project's page in Tasks.")
    return sid


def stop(ref):
    lst = store.find_list(ref)
    sid = own(lst)
    if not (runs.running(sid) or runs.held(sid)):                 # held: a command in the background (#4009)
        raise ValueError(f"{name(lst)} has no turn running.")
    runs.stop(sid)
    return {"list": lst["name"], "stopped": True}


def permit(ref, allow, chosen=(), said="", request=None):
    lst = store.find_list(ref)
    ask = user_given.answer(user_given.of_pm(lst), own(lst), allow, chosen, said, request)
    return {"list": lst["name"], "tool": ask["tool"], "allowed": allow}


def message(ref, text):
    """tasks_pm_message: another session's report or question, with who wrote it (handoff.sender)"""
    lst = store.find_list(ref)
    sid = own(lst)
    who = handoff.caller()
    if who.get("pm") == lst["id"]:
        raise ValueError(f"This is {name(lst)} itself.")
    user_given.note(user_given.of_pm(lst), text)
    said = handoff.sender(who) + "\n\n" + text
    out = {"list": lst["name"], "name": name(lst), "session": sid}
    if runs.running(sid):
        return dict(out, delivered=runs.say(sid, pm_news.before(lst, said)))
    row = handoff.in_terminal(sid)
    if row:
        handoff.type_in(row, said)
        return dict(out, delivered="typed")
    # No opener: the PM leads its project's group in the sessions bar, and a task that reports to it would else be
    # kept as its opener, putting the PM under that task (#3981)
    return dict(out, delivered=start(ref, said).get("delivered", "turn"))


def new(ref):
    """Ends its session, kept among the earlier ones: the next line written starts another (start), on the account
    picked then. Not while a turn runs: Stop it first, so nothing more is written to the one ended."""
    lst = store.find_list(ref)
    with starting(lst):
        sid = own(lst)
        if one_run.alive(sid):
            raise ValueError(f"{name(lst)} has a turn running: Stop it first, then start a new session.")
        return retire(lst, sid)


def end(ref, stopping=False):
    """End session (#4041): the project has no PM until Start or a line written. As New session, kept among the
    earlier ones (back takes it up again), so the sessions bar's tile goes (runs_bar lists a PM's run only while it is
    pm.json's); and what it still runs ends with it: a turn only when asked (stopping, the pane's question), a
    command left in the background always, as nothing would read its end."""
    lst = store.find_list(ref)
    with starting(lst):
        sid = own(lst)
        stopped = one_run.alive(sid)
        if stopped and not stopping:
            raise ValueError(f"{name(lst)} has a turn running: Stop it first, or end it with --stop.")
        stopped = stopped or bool(runs.held(sid))
        if stopped:
            runs.stop(sid)
        return dict(retire(lst, sid), stopped=stopped)


def retire(lst, sid):
    """Its session among the earlier ones, the newest first, and none its own"""
    ended = datetime.now().strftime("%Y-%m-%dT%H:%M")
    set_earlier(lst, [{"session": sid, "ended": ended}] + [r for r in earlier_of(lst) if r["session"] != sid])
    set_session(lst, "")
    return {"list": lst["name"], "name": name(lst), "session": sid, "ended": ended}


def earlier(ref):
    """Its earlier sessions, the newest first: when each ended, its account and its last line"""
    lst = store.find_list(ref)
    out = []
    for r in earlier_of(lst):
        path = work.transcript(r["session"])
        conf = account.choose(lst, r["session"], "", path) if path and account.every() else ""
        out.append({**r, "account": account.name_of(conf) if conf else "",
                    "last": last_line(lines(r["session"])) if path else ""})
    return {"list": lst["name"], "name": name(lst), "sessions": out}


def back(ref, sid):
    """An earlier session is its own again; the one it has, if any, goes among the earlier ones"""
    lst = store.find_list(ref)
    with starting(lst):
        return _back(lst, sid)


def _back(lst, sid):
    rows = earlier_of(lst)
    if not any(r["session"] == sid for r in rows):
        raise ValueError(f"{sid} isn't an earlier session of {name(lst)}: `tasks pm earlier {lst['name']}` lists them.")
    now = session(lst)
    if one_run.alive(now):
        raise ValueError(f"{name(lst)} has a turn running: Stop it first.")
    rows = [r for r in rows if r["session"] != sid]
    if now:
        rows = [{"session": now, "ended": datetime.now().strftime("%Y-%m-%dT%H:%M")}] + rows
    set_earlier(lst, rows)
    set_session(lst, sid)
    return {"list": lst["name"], "name": name(lst), "session": sid}


def asks(ref):
    return handoff.access_key(store.find_list(ref)["name"])


# The command

def cmd_pm(a):
    text = " ".join(a.text).strip()
    if a.action == "show":
        out = show(a.list)
        return out if a.json else ("\n\n".join(pending.plain(l) for l in out["thread"])
                                   or f"{out['name']} has said nothing yet.")
    if a.action == "asks":
        return asks(a.list)
    if a.action == "new":
        out = new(a.list)
        return out if a.json else f"{out['name']}'s session ended: the next line written starts a new one."
    if a.action == "end":
        out = end(a.list, a.stop)
        return out if a.json else (f"{out['name']}'s session ended" + (", its turn stopped" if out["stopped"] else "")
                                   + f": Start or a line written begins another (`tasks pm earlier {out['list']}`).")
    if a.action == "earlier":
        out = earlier(a.list)
        return out if a.json else ("\n".join(f"{r['ended'].replace('T', ' ')}  {r['session']}  {r['account']}  {r['last']}"
                                             for r in out["sessions"]) or f"{out['name']} has no earlier sessions.")
    if a.action == "back":
        out = back(a.list, text)
        return out if a.json else f"{out['name']} goes on with {out['session']}."
    if a.action == "start":
        out = start(a.list, text or None, acct=a.account or "")
        return out if a.json else f"{out['name']}: " + ("goes on" if out["resumed"] else "a new session") + f" in {out['dir']}"
    if a.action == "stop":
        out = stop(a.list)
        return out if a.json else "Stopped."
    if a.action == "permit":
        if text not in runs.ANSWERS:
            raise ValueError("permit takes allow, session or deny.")
        out = permit(a.list, runs.ANSWERS[text], a.chosen or [], a.said or "", a.request)
        return out if a.json else f"{out['tool']} " + runs.said_answer(out["allowed"])
    if not text and not (a.action == "say" and a.replace):     # with --replace, none takes it away (#4052)
        raise ValueError("Nothing to say.")
    if a.action == "say":
        out = say(a.list, text, a.address or "", a.account or "", a.replace or "")
        return out if a.json else ("Changed in the queue." if out["replaced"] else "Typed in." if out["typed"] else "Kept for the next turn." if out["queued"] else "Sent to the running turn." if out.get("sent") else "A turn with it.")
    out = message(a.list, text)
    return out if a.json else {"queued": "Kept for its next turn.", "sent": "Sent to its running turn.",
                               "typed": "Typed into its terminal.",
                               "turn": "A turn with it."}[out["delivered"]]


def add_commands(command):
    c = command("pm", cmd_pm)
    c.add_argument("--address")
    c.add_argument("--account")
    c.add_argument("--replace", help="say: your queued message to change into this one (#4052)")
    c.add_argument("--answer", dest="chosen", action="append")
    c.add_argument("--say", dest="said")
    c.add_argument("--request", help="permit: the id of the ask answered, refused when it asks another (#4777)")
    c.add_argument("--stop", action="store_true")     # end: a running turn too
    c.add_argument("action", choices=("show", "start", "say", "stop", "permit", "message", "asks", "new", "end",
                                      "earlier", "back"))
    c.add_argument("list")
    c.add_argument("text", nargs="*")
