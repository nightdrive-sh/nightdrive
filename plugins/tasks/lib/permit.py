#!/usr/bin/env python3
"""Allow and Deny for a task's turn (#3869): the MCP server a turn's Claude asks when its auto permission mode would
ask the user (`--permission-prompt-tool mcp__tasks__ask`, turn.py). `permit.py SID`, started by Claude Code over
stdio for the turn.

The tool writes the question to Tasks' runs folder (SID.ask.json: what Claude wants to run) and waits for the answer
the window writes (SID.answer.json, runs.answer: allow or deny), then tells Claude. The question goes with the call
however it ends (#4243): Claude Code cancelling it, or this server stopped, takes the card away, and Claude Code is
told to wait as long as the card does (turn.argv's server timeout). The protocol is Nightdrive's MCP
server's (config/mcp/server.py), with this one tool and no instructions of its own.

Allow for this session (#4956): an allow with `session`. What it allows (session_allow.kind: this command's program
and subcommand, this file's folder …) is in the ask for the card to show, and goes through without a card after it.

A question Claude asks with choices (AskUserQuestion) comes here too, as Claude Code has no one to show it to in a
turn without a terminal. Its answer carries the choices (`answers`, {question: the label picked, or what was
written}), which go back in the tool's input as the Agent SDK's hosts answer it (#3868); a plain allow would let it
through with nothing chosen.

Two ways the user's own words reach Claude in place of choices (#3929), as a no that carries them (Claude Code gives
Claude a no's message as it is, and transcript.py shows the words as the user's in the thread):
- written in the page's message field while a card of several questions waits (runs.answer's said): one text isn't
  each question's answer (a "." meant to wake Claude came back as both answers);
- written while the turn worked, before the question came (SID.queue): it would wait behind the question until the
  turn ends, unread; a question is where Claude waits for the user, so it gets them then, and asks again.
"""

import json
import os
import signal
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "config/mcp"))

import claude_files  # noqa: E402
import plan_mode  # noqa: E402
import private  # noqa: E402
import server  # noqa: E402  (after the path above)
import session_allow  # noqa: E402
import signal_emit  # noqa: E402
from confirm import CANCELLED  # noqa: E402  (server's: set when Claude Code cancels the call or goes away)
from turn import take_queue  # noqa: E402

RUNS = Path(os.environ.get("NIGHTDRIVE_RUNS") or "")
# s an answer is waited for: then it is a no, and Claude goes on knowing it (turn.ASK_MS; a test gives a short one)
WAIT = float(os.environ.get("NIGHTDRIVE_PERMIT_WAIT") or 3600)
POLL = 0.25          # s between looks at the answer file
TOOL = "ask"
# The words' frame: transcript.py (THEIR_WORDS) knows these first lines and shows what is between the blank lines
WROTE = ("The user answered on the task's page in their own words, not one choice per question:\n\n{text}\n\n"
         "Take it as their answer, or as a message if it isn't one, and ask again what it leaves open.")
MEANWHILE = ("Written to you while you worked, before your question showed (you haven't seen it yet):\n\n{text}\n\n"
             "Read it first: it may answer or change what you were about to ask. Ask again if your question still "
             "stands.")

SCHEMA = {
    "type": "object",
    "properties": {
        "tool_name": {"type": "string", "description": "The tool Claude wants to use"},
        "input": {"type": "object", "description": "What it would run it with"},
        "tool_use_id": {"type": "string"},
    },
    "required": ["tool_name", "input"],
}


class Permit:
    """The tool provider server.Server takes: list() and call(name, arguments)"""

    def __init__(self, sid):
        self.ask_path = RUNS / f"{sid}.ask.json"
        self.answer_path = RUNS / f"{sid}.answer.json"
        self.queue_path = RUNS / f"{sid}.queue"
        self.spec_path = RUNS / f"{sid}.json"
        self.allowed_path = RUNS / f"{sid}.allowed.json"      # Allow for this session's kinds (session_allow.py)
        self.sid = sid

    def list(self):
        return [{"name": TOOL, "description": "Asks the user on the task's page whether a tool may run.",
                 "inputSchema": SCHEMA}]

    def call(self, name, arguments):
        if name != TOOL:
            raise server.UnknownTool(name)
        qid = uuid.uuid4().hex[:12]
        tool, given = arguments.get("tool_name", ""), arguments.get("input") or {}
        waiting = take_queue(self.queue_path) if tool == "AskUserQuestion" else ""
        if waiting:
            return verdict({"behavior": "deny", "message": MEANWHILE.format(text=waiting)})
        n = self.number()
        if plan_mode.own_note(tool, given, n) or plan_mode.own_child(tool, given, n) \
                or claude_files.own(tool, given):
            return verdict({"behavior": "allow", "updatedInput": given})     # the plan, its tasks (#3973), memory
        if plan_mode.exit_here(tool, n):
            return verdict({"behavior": "deny", "message": plan_mode.NOT_HERE.format(n=n)})
        cwd = self.spec().get("dir") or ""
        if session_allow.allowed(self.allowed_path, tool, given, cwd):
            return verdict({"behavior": "allow", "updatedInput": given})     # allowed for this session (#4956)
        # What Allow for this session would allow, said on the card; none for a question or a plan
        kind = session_allow.kind(tool, given, cwd)
        # pid and until: runs.asking leaves out a card no one waits for any more (this process killed, #4243)
        now = int(time.time() * 1000)
        try:
            # In the try (#4709): an error between the card and its wait (the signal's) left it up for no one
            write(self.ask_path, {"id": qid, "tool": tool, "input": given, "at": now, "until": now + WAIT * 1000,
                                  "pid": os.getpid(), **({"session": kind["label"]} if kind else {})})
            # on the bus too, as task.asking: Companion takes it to the phone while nobody is at the computer (#4361)
            signal_emit.asking(n, self.spec().get("name", ""), self.sid, tool, given)
            answer, answers, said, session = self.wait(qid)
        finally:
            self.ask_path.unlink(missing_ok=True)      # answered, given up, cancelled or stopped: the card goes
        if answer == "allow":
            out = {"behavior": "allow", "updatedInput": dict(given, answers=answers) if answers else given}
            # The plan approved: out of plan mode for the rest of this turn, and the spec says do for the next
            mode = plan_mode.approved(self.spec_path) if tool == plan_mode.EXIT else None
            if mode:
                out["updatedPermissions"] = [{"type": "setMode", "mode": mode, "destination": "session"}]
            elif session and kind:
                # Claude Code's own rule for the rest of this process; the file for the session's later turns
                session_allow.keep(self.allowed_path, kind)
                rules = session_allow.update(kind)
                if rules:
                    out["updatedPermissions"] = rules
            return verdict(out)
        if answer == "deny" and said:
            return verdict({"behavior": "deny", "message": WROTE.format(text=said)})
        return verdict({"behavior": "deny", "message": "The user said no on the task's page." if answer == "deny"
                        else "Nobody answered on the task's page in time."})   # a cancelled call's isn't read

    def spec(self):
        """The run's spec (runs.py): its number and name"""
        try:
            spec = json.loads(self.spec_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return spec if isinstance(spec, dict) else {}

    def number(self):
        """The session's own task (0 for a project manager's)"""
        return self.spec().get("number") or 0

    def wait(self, qid):
        """The answer to question qid; None when no one answered in time, or Claude Code stopped waiting for it
        (it cancelled the call, or went away): the card must not stay to allow nothing (#4243)"""
        end = time.time() + WAIT
        while time.time() < end and not CANCELLED.is_set():
            try:
                a = json.loads(self.answer_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                a = {}
            if a.get("id") == qid:
                self.answer_path.unlink(missing_ok=True)
                return a.get("answer"), a.get("answers") or {}, a.get("said") or "", a.get("session") is True
            time.sleep(POLL)
        return None, {}, "", False


def verdict(v):
    return {"content": [{"type": "text", "text": json.dumps(v, ensure_ascii=False)}]}


class Quiet(server.Server):
    """Nightdrive's server without its instructions about the desktop: this one only asks"""

    def initialize(self, params):
        out = super().initialize(params)
        out.pop("instructions", None)
        out["serverInfo"] = {"name": "tasks", "title": "Tasks", "version": server.version()}
        return out

    METHODS = {**server.Server.METHODS, "initialize": initialize}


def write(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)          # whole or not at all: the window reads it any moment


def stopped(signum, frame):
    raise SystemExit(0)      # through call's finally, so its card goes with it


def main(sid):
    private.umask()             # what is asked shows the command and its files: its user's alone (#4707)
    signal.signal(signal.SIGTERM, stopped)    # Claude Code ending, or restarting this server
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        Quiet(Permit(sid)).serve(sys.stdin, sys.stdout)
    except (KeyboardInterrupt, BrokenPipeError):
        pass


if __name__ == "__main__":
    main(sys.argv[1])
