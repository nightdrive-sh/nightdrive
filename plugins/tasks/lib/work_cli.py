#!/usr/bin/env python3
"""Tasks' commands in cli.py's parser (app/PLAN.md): a task whole, its session started or written to, its
conversation, a project's folder, its worktree and what it lands.

    cli.py show [--json] ID                  the task, its note whole, and the tasks inside it
    cli.py start [--json] [--plan] [--question KEY] [--account NAME] ID   Do task (or Create plan): a turn of its
                                             session inside Tasks (runs.py), a new one on the Claude account given
                                             (account.py); --question: an Ask menu row in mode plan or do (#3980),
                                             its mode and prompt
    cli.py say [--json] [--address A] ID TEXT    to its session: the running turn's next step, a turn, or typed into
                                             the terminal that shows it (A)
    cli.py stop [--json] ID                  ends the turn running
    cli.py permit [--json] [--answer TEXT]... [--say TEXT] [--request ASK] ID allow|session|deny     answers what the turn waits
                                             to be allowed (session: its kind, as the ask's session says, for the rest
                                             of the session, #4956); a question with choices (AskUserQuestion): --answer for each,
                                             in order, or deny --say: your own words in their place, which Claude reads;
                                             --request: only the ask with that id (runs --json), no newer one
    cli.py terminal [--json] ID              its session in a terminal of its own
    cli.py run [--json] [--message TEXT] [--plan] [--effort L] [--model M] [--dir D] [--account NAME] [--terminal] ID
                                             Claude's tasks_run (handoff.py): another session starts work on it
    cli.py message [--json] ID TEXT          Claude's tasks_message: to its session, with who wrote it
    cli.py asks ID                           those two's Access key: `first LIST` (the MCP's asks_if)
    cli.py runs [--json] [--sessions]        the sessions run inside Tasks: running, queued, how the last turn ended
                                             (--sessions: as the sessions bar's rows, runs_bar.py; --pms: {rows,
                                             pms}, with each task session's project manager, #3981)
    cli.py thread [--json] ID                its session's conversation
    cli.py folder [--json] [--worktree on|off] [--land ask|auto] [--land-word TEXT] [--account NAME] [--connectors on|off] LIST [PATH]
                                             where a project's sessions run on this computer (--clear: none), whether
                                             each task's run gets a worktree (#3905), whether its runs leave Land to
                                             the user or land by themselves (#3921) and its Land button's word
                                             ("": made from the branch, #3991), the Claude account its new sessions
                                             run on ("": the caller's, #3895), and whether they get the claude.ai
                                             connectors (#3960). PATH as HOST:PATH is a folder on another
                                             computer, reached over ssh (#4203, remote.py)
    cli.py mcp [--json] [--on NAME…] [--off NAME…] [--reset] [--put STATE] [--state] LIST
                                             the MCP servers its sessions get (#3966, mcp_servers.py): each with its
                                             scope and whether it is on; --reset: Claude Code's own again; --state
                                             and --put: all the choices as one JSON (the PM tool's undo)
    cli.py land [--json] [--card|--asks|--state|--ready] ID  Claude's tasks_land: the task's branch into its
                                             project's checkout (--card: what the confirmation card shows; --asks:
                                             its asks_if; --state: ready, landed or nothing, for Inbox's Land, #3971;
                                             --ready: the user's Land button, which leaves the task Ready, #4066)
    cli.py unland [--json] [--card] [--head SHA] ID    Claude's tasks_unland: the task's landings reverted in its
                                             checkout's branch (--head: only the one that ended there)
    cli.py try [--json] [--list] ID [TARGET]   Try: what its worktree has to try (app:X, terminal, sandbox), or
                                             one opened (the only one, when none is named); sandbox:menu:NAME,
                                             :level:NAME, :launcher, :desktop: what opens in the sandbox
    cli.py worktrees [--json] [--tidy]       the tasks' worktrees (--tidy: removes the done, landed ones)
"""

import os
from datetime import datetime, timezone

import account
import action_claude
import apart
import ask
import connectors
import attach
import done_held
import handoff
import hypr_reload
import inner_done
import landing
import mcp_servers
import numbering
import pending
import pm_news
import remote
import runs
import runs_bar
import signal_emit
import signals_reload
import store
import track
import waits_for
import work
import worktree


def now():
    return datetime.now().replace(second=0, microsecond=0)


def cmd_show(a):
    import cli   # here: cli imports this file
    lst, path, task = store.find(a.id)
    out = cli.row(lst, task, now())
    out["attachments"] = attach.listing(path)
    out["tasks"] = [cli.row(l, t, now()) for l, _, t in store.load() if work.parent(t) == task.get("UID")]
    out["tasks"].sort(key=lambda r: (r["done"], r["order"], r["number"] or 0))
    waits_for.mark([out] + out["tasks"])     # only the open ones it waits for (#4369)
    out["folder"] = work.folder(lst)
    out["worktree"] = work.worktree_state(lst, task)
    # What the user's Done would ask about (#4303): its run's files uncommitted, why it waits. Companion's Done
    # buttons on a run's view and an Inbox message read it here, ask, and give done --anyway
    out["waits"] = [] if out["done"] else done_held.waits_still(task)
    if a.json:
        return out
    head = f"#{out['number']} {out['title']}" if out["number"] else out["title"]
    inner = "\n".join(("[x] " if r["done"] else "[ ] ") + (f"#{r['number']} " if r["number"] else "") + r["title"]
                      for r in out["tasks"])
    files = "\n".join("Attached: " + f["path"] for f in out["attachments"])
    return "\n\n".join(x for x in (head, out["note"], inner, files) if x)


def cmd_start(a):
    action_claude.guard(a.id)
    kind, extra = "plan" if a.plan else "do", ""
    if a.question:
        r = ask.row(a.question)
        if r["mode"] == ask.ASK:
            raise ValueError(f"{r['title']} is a question: `tasks ask --question {a.question} N` asks it.")
        kind, extra = r["mode"], r["prompt"]
    out = work.start(a.id, kind, acct=a.account or "", extra=extra)
    if out.get("typed"):
        return out if a.json else f"#{out['number']}: typed into its terminal"
    return out if a.json else f"#{out['number']}: a turn of " + ("its session" if out["resumed"] else "a new session") + f" in {out['dir']}"


def cmd_say(a):
    action_claude.guard(a.id)
    text = " ".join(a.text).strip()
    if not text and not a.replace:       # with --replace, none takes the queued message away (#4052)
        raise ValueError("Nothing to say.")
    out = work.say(a.id, text, a.address or "", a.replace or "")
    return out if a.json else ("Changed in the queue." if out["replaced"] else "Typed in." if out["typed"]
                               else "Kept for the next turn." if out["queued"] else "Sent to the running turn."
                               if out.get("sent") else "A turn with it.")


def cmd_stop(a):
    out = work.stop(a.id)
    return out if a.json else f"#{out['number']}: stopped."


def cmd_permit(a):
    chosen = a.chosen or []
    out = work.permit(a.id, runs.ANSWERS[a.answer], chosen, a.said or "", a.request)
    return out if a.json else f"#{out['number']}: {out['tool']} " + runs.said_answer(out["allowed"])


def cmd_terminal(a):
    out = work.terminal(a.id)
    return out if a.json else f"#{out['number']}: in a terminal, in {out['dir']}"


def cmd_run(a):
    action_claude.guard(a.id)
    out = handoff.run(a.id, a.message, a.plan, a.model or "", a.effort or "", a.dir or "", a.terminal, a.account or "")
    if a.json:
        return out
    how = "in a terminal" if out["terminal"] else "inside Tasks"
    return f"#{out['number']}: " + ("its session goes on" if out["resumed"] else "a new session") + f" {how}, in {out['dir']}"


def cmd_message(a):
    action_claude.guard(a.id)
    text = " ".join(a.text).strip()
    if not text:
        raise ValueError("Nothing to say.")
    out = handoff.message(a.id, text)
    return out if a.json else {"queued": "Kept for its next turn.", "sent": "Sent to its running turn.",
                               "typed": "Typed into its terminal.",
                               "turn": "A turn with it."}[out["delivered"]]


def cmd_asks(a):
    return handoff.asks(a.id)


def cmd_runs(a):
    if a.sessions and a.pms:
        return runs_bar.sessions(with_pms=True)
    if a.sessions:
        out = runs_bar.sessions()
        return out if a.json else "\n".join(f"#{r['task']} {r['status']}  {r['name']}" for r in out)
    out = runs.every()
    return out if a.json else "\n".join(f"{sid}  " + ("running" if r["running"] else r["status"] or "-") for sid, r in out.items())


def cmd_thread(a):
    _, _, task = store.find(a.id)
    lines = work.thread(task)
    if a.json:
        return {"number": numbering.number(task), "session": task.get(work.SESSION), "thread": lines}
    return "\n\n".join(pending.plain(l) for l in lines) or "No conversation yet."


def cmd_folder(a):
    lst = store.find_list(a.list)
    found = {}
    if a.path or a.clear:
        found = work.set_folder(lst, "" if a.clear else a.path) or {}
    if a.worktree:
        work.set_worktree(lst, a.worktree == "on")
    if a.land:
        landing.set_mode(lst, a.land)
    if a.land_word is not None:
        landing.set_word(lst, a.land_word)
    if a.account is not None:
        account.set_project(lst, a.account)
    if a.connectors:
        connectors.set_on(lst, a.connectors == "on")
    out = {"list": lst["name"], "folder": work.folder(lst), "worktree": work.worktree_on(lst),
           "land": landing.mode(lst), "land_word": landing.own_word(lst), "base": base_of(work.folder(lst)),
           "connectors": connectors.on(lst), **account.info(lst)}
    out["host"] = (remote.parse(out["folder"]) or ("",))[0]     # on another computer (#4203), "" here
    if found:
        out.update(claude=found.get("claude", ""), warning=found.get("warning", ""))
    if a.json:
        return out
    if out["host"]:
        return f"{out['folder']}, on {out['host']}: its runs work there, mirrored here" + (
            f" (Claude Code at {out['claude']})" if out.get("claude") else "") + (
            "\n" + out["warning"] if out.get("warning") else "")
    if not out["folder"]:
        return f"{lst['name']} has no folder on this computer."
    return out["folder"] + (", a worktree for each task" if out["worktree"] else "") + (
        ", landing by itself" if out["worktree"] and out["land"] == landing.AUTO else "") + (
        f", on the {out['account']} account" if out["account"] else "") + (
        ", with the claude.ai connectors" if out["connectors"] else "")


def base_of(folder):
    """The branch the project's checkout has out, "" when it isn't a git repo with one: the Land button's word is
    made from it (#3991)"""
    try:
        return worktree.base(worktree.toplevel(folder)) if folder and os.path.isdir(folder) else ""
    except Exception:   # noqa: BLE001 - no repo, no branch: no word to show
        return ""


def cmd_mcp(a):
    lst = store.find_list(a.list)
    if a.state:
        out = {"list": lst["name"], "previous": mcp_servers.state(lst)}
        return out if a.json else out["previous"]
    conf, where = account.choose(lst, ""), work.folder(lst)
    if a.reset or a.put is not None:
        mcp_servers.put(lst, {} if a.reset else a.put)
    for names, on in ((a.on, True), (a.off, False)):
        if names:
            mcp_servers.set_on(lst, names, on, conf, where)
    rows = mcp_servers.listing(lst, conf, where)
    out = {"list": lst["name"], "own": not mcp_servers.choices(lst), "servers": rows, "folder": where}
    if a.json:
        return out
    head = f"{lst['name']}: " + ("Claude Code's own choice" if out["own"] else "only the servers on, and Tasks' own")
    return "\n".join([head] + [f"  {'on ' if r['on'] else 'off'}  {r['name']} ({r['scope']})" for r in rows])


def cmd_land(a):
    if a.card:
        return work.card(a.id, a.repo or "")
    if a.asks:
        _, _, task = store.find(a.id)
        return landing.asks(numbering.number(task))
    if a.state:
        out = work.land_state(a.id, a.repo or "")
        return out if a.json else f"#{out['number']}: {out['state']}" + "".join("\n  " + c for c in out["commits"])
    if a.ready:
        # The button's: a process of its own, which the window's reload doesn't kill (#4699). Not tasks_land's, which
        # the MCP's time limit and Cancel must stop whole
        apart.relay()
    try:
        out = land_ready(a.id, a.repo or "") if a.ready else work.land(a.id, a.repo or "")
        # The user's Land (the button's --ready, or a shell's), for the project's PM (#4370): a run's own reports
        # itself
        if out["landed"] and (a.ready or signal_emit.by() != "claude"):
            pm_news.add(store.find(a.id)[0], pm_news.landed(out["number"], out.get("base", "")))
    finally:
        # Last, once the landing is recorded and the task Ready, as the reloads (Hyprland's, the signal bus's) may
        # take a while; but also when something after the merge failed, as the config has changed all the same (#4166,
        # #4699)
        moved, work.merged = work.merged, None
        hypr = bool(moved) and hypr_reload.after(*moved)
        signals = bool(moved) and signals_reload.after(*moved)
    out.pop("moved", None)
    out["hypr_reloaded"], out["signals_reloaded"] = hypr, signals
    if a.json:
        return out
    if not out["landed"]:
        return out["reason"]
    fixed = ", ".join(f"#{m}" for m in out.get("rehashed", []))
    return (f"#{out['number']}: {len(out['commits'])} commits into {out['base']} of {out['repo']}, now {out['head']}"
            + (", its worktree removed." if out["removed"] else ".")
            + (f" Their new hashes in the notes of {fixed}." if fixed else "")
            + (" Landed as one merge: rebased, it would have changed." if out.get("merged") else "")
            + reloads(out))


def reloads(out):
    """What a landing or an unlanding had read again on the desktop, for its line"""
    return ((" Hyprland reloaded." if out.get("hypr_reloaded") else "")
            + (" The signal bus's catalogue reloaded." if out.get("signals_reloaded") else ""))


# What a conflict on the user's Land asks of the task's session: the rebase is left in progress in its worktree
CONFLICT = "Landing #{n} from Tasks' {word} button stopped: {why} Then land it with tasks_land."


def land_ready(ref, repo=""):
    """The user's Land (#4066), the button on a Needs you row or the task's page: the branch landed as tasks_land
    lands it, and the task left Ready for the user's Done, waiting for nothing. The run ended without asking about
    landing, so nobody else would. A conflict goes to the task's session as a message, which starts its turn to
    resolve it and land; the button says so."""
    waited_at = last_commit_at(ref, repo)
    try:
        out = work.land(ref, repo)
    except worktree.Conflict as e:
        lst, _, task = store.find(ref)
        n = numbering.number(task)
        wt = work.waiting_of(lst, task, repo)
        info = worktree.info(wt, n) if wt else {}
        word = landing.word(lst, info["base"]) if info.get("base") else "Land"
        word += f" · {repo}" if repo else ""
        try:
            work.say(ref, CONFLICT.format(n=n, word=word, why=e))
        except ValueError as told:      # its terminal waits for an answer, or typing failed (#4708)
            raise ValueError(f"#{n} didn't land: {str(e).split(':', 1)[0]}. Its session couldn't be told: {told}") \
                from None
        raise ValueError(f"#{n} didn't land: {str(e).split(':', 1)[0]}. Its session resolves it and lands it.") from None
    if out["landed"]:
        with store.locked():
            _, path, task = store.find(ref)
            # Its open tasks inside keep it out of Review until the last is done (inner_done.py, #4084)
            if not store.is_done(task) and not inner_done.open_inside(task, store.load()):
                track.set_ready(task, True, since=landed_since(task, waited_at))
                store.save(path, task)
        out["ready"] = bool(track.ready(task)) and not store.is_done(task)
    return out


def last_commit_at(ref, repo=""):
    """The task's branch's last commit time (s), read before landing's rebase restamps it: when it began to wait to
    land, Needs you's land_at (#4195); 0 when it has no worktree (work.land says why)"""
    lst, _, task = store.find(ref)
    wt = work.waiting_of(lst, task, repo)
    at = worktree.git(wt, "log", "-1", "--format=%ct", check=False).stdout.strip() if wt else ""
    return int(at) if at.isdigit() else 0


def landed_since(task, waited_at):
    """Ready's stamp for a task just landed: when it came to Needs you (#4195). Landing made it Ready anew, stamped
    now, and Needs you, which lists the oldest arrival first (Status.js entered), dropped its row to the bottom just as
    its Done took the place of the Land button. So the earliest of what kept it there: its Ready, its waiting (which
    Ready clears: its waiting was this) and its branch's last commit; "" (now) when none is known"""
    known = [s for s in (track.ready(task), track.waiting_at(task) if track.waiting(task) else "") if s]
    if waited_at:
        known.append(datetime.fromtimestamp(waited_at, timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    return min(known) if known else ""


def cmd_unland(a):
    if a.card:
        return landing.card(a.id, a.head or "")
    out = landing.unland(a.id, a.head or "")
    return out if a.json else (f"#{out['number']}: {len(out['reverted'])} commits reverted in {out['base']}, now {out['head']}."
                                + reloads(out)
                                + (" Its next Land brings them back." if out.get("lands_again") else ""))


def cmd_try(a):
    out = work.try_it(a.id, a.target or "", a.list, a.repo or "")
    if a.json:
        return out
    if a.list:
        return "\n".join(t["id"] + ("" if t["ready"] else "  (later)") for t in out["targets"]) or "Nothing to try."
    return f"#{out['number']}: " + (f"{out['label']} from its worktree" if out["opened"] else f"{out['label']} is open already")


def cmd_worktrees(a):
    tidied = work.tidy() if a.tidy else {"removed": [], "kept": {}}
    rows = []
    for wt, n in worktree.every():
        try:
            i = worktree.info(wt, n)
        except ValueError as e:
            i = {"worktree": str(wt), "error": str(e)}
        try:
            _, _, task = store.find(str(n))
            done, title = store.is_done(task), task.get("SUMMARY")
        except (ValueError, store.NotFound):
            done, title = None, ""
        rows.append(dict(i, number=n, title=title, done=done, kept=tidied["kept"].get(n, "")))
    out = {"worktrees": rows, "removed": tidied["removed"]}
    if a.json:
        return out
    # Why --tidy kept one, in the text too (#4709): only --json said it
    lines = [f"#{r['number']} {r['worktree']}  " + (r.get("error") or f"{len(r['commits'])} commits not in {r['base']}")
             + ("  (done)" if r["done"] else "") + (f"\n  kept: {r['kept']}" if r["kept"] else "") for r in rows]
    lines += [f"Removed #{n}'s." for n in tidied["removed"]]
    return "\n".join(lines) or "No worktrees."


def add_commands(command):
    """The commands in cli.py's parser: command(name, fn) gives a subparser with --json"""
    command("show", cmd_show).add_argument("id")
    c = command("start", cmd_start)
    c.add_argument("--plan", action="store_true")
    c.add_argument("--question", help="an Ask menu row in mode plan or do: its mode and prompt (ask --questions)")
    c.add_argument("--account")
    c.add_argument("id")
    c = command("say", cmd_say)
    c.add_argument("--address")
    c.add_argument("--replace", help="your queued message to change into this one (#4052)")
    c.add_argument("id")
    c.add_argument("text", nargs="+")
    command("stop", cmd_stop).add_argument("id")
    c = command("permit", cmd_permit)
    c.add_argument("--answer", dest="chosen", action="append")
    c.add_argument("--say", dest="said")
    c.add_argument("--request", help="the id of the ask answered, refused when it asks another (#4777)")
    c.add_argument("id")
    c.add_argument("answer", choices=list(runs.ANSWERS))
    command("terminal", cmd_terminal).add_argument("id")
    c = command("run", cmd_run)
    c.add_argument("--message")
    c.add_argument("--plan", action="store_true")
    c.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    c.add_argument("--model")
    c.add_argument("--dir")
    c.add_argument("--account")
    c.add_argument("--terminal", action="store_true")
    c.add_argument("id")
    c = command("message", cmd_message)
    c.add_argument("id")
    c.add_argument("text", nargs="+")
    command("asks", cmd_asks).add_argument("id")
    c = command("runs", cmd_runs)
    c.add_argument("--sessions", action="store_true")
    c.add_argument("--pms", action="store_true")
    command("thread", cmd_thread).add_argument("id")
    c = command("folder", cmd_folder)
    c.add_argument("--clear", action="store_true")
    c.add_argument("--worktree", choices=["on", "off"])
    c.add_argument("--land", choices=[landing.ASK, landing.AUTO])
    c.add_argument("--land-word", help='the Land button\'s word ("" for the one made from the branch)')
    c.add_argument("--account")
    c.add_argument("--connectors", choices=["on", "off"])
    c.add_argument("list")
    c.add_argument("path", nargs="?")
    c = command("mcp", cmd_mcp)
    c.add_argument("--on", nargs="+")
    c.add_argument("--off", nargs="+")
    c.add_argument("--reset", action="store_true")
    c.add_argument("--put")
    c.add_argument("--state", action="store_true")
    c.add_argument("list")
    c = command("land", cmd_land)
    c.add_argument("--card", action="store_true")
    c.add_argument("--asks", action="store_true")
    c.add_argument("--ready", action="store_true", help="the user's Land button: the task left Ready (#4066)")
    c.add_argument("--state", action="store_true")
    c.add_argument("--repo", help="its worktree of this repo, when it has them in several (#4212)")
    c.add_argument("id")
    c = command("unland", cmd_unland)
    c.add_argument("--card", action="store_true")
    c.add_argument("--head")
    c.add_argument("id")
    c = command("try", cmd_try)
    c.add_argument("--list", action="store_true")
    c.add_argument("--repo", help="its worktree of this repo (#4212)")
    c.add_argument("id")
    c.add_argument("target", nargs="?")
    command("worktrees", cmd_worktrees).add_argument("--tidy", action="store_true")
