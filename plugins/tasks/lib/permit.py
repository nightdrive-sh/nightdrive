#!/usr/bin/env python3
"""Allow and Deny for a task's turn (#3869): the MCP server a turn's Claude asks when its auto permission mode would
ask the user (`--permission-prompt-tool mcp__tasks__ask`, turn.py). `permit.py SID`, started by Claude Code over
stdio for the turn.

The tool writes the question to Tasks' runs folder (SID.ask.json: what Claude wants to run) and waits for the answer
the window writes (SID.answer.json, runs.answer: allow or deny), then tells Claude. The protocol is Nightdrive's MCP
server's (config/mcp/server.py), with this one tool and no instructions of its own.

A question Claude asks with choices (AskUserQuestion) comes here too, as Claude Code has no one to show it to in a
turn without a terminal. Its answer carries the choices (`answers`, {question: the label picked, or what was
written}), which go back in the tool's input as the Agent SDK's hosts answer it (#3868); a plain allow would let it
through with nothing chosen.
"""

import json
import os
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "config/mcp"))

import server  # noqa: E402  (after the path above)

RUNS = Path(os.environ.get("NIGHTDRIVE_RUNS") or "")
WAIT = 3600          # s an answer is waited for: then it is a no, and Claude goes on knowing it
POLL = 0.25          # s between looks at the answer file
TOOL = "ask"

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

    def list(self):
        return [{"name": TOOL, "description": "Asks the user on the task's page whether a tool may run.",
                 "inputSchema": SCHEMA}]

    def call(self, name, arguments):
        if name != TOOL:
            raise server.UnknownTool(name)
        qid = uuid.uuid4().hex[:12]
        tool, given = arguments.get("tool_name", ""), arguments.get("input") or {}
        write(self.ask_path, {"id": qid, "tool": tool, "input": given, "at": int(time.time() * 1000)})
        answer, answers = self.wait(qid)
        self.ask_path.unlink(missing_ok=True)
        if answer == "allow":
            verdict = {"behavior": "allow", "updatedInput": dict(given, answers=answers) if answers else given}
        else:
            verdict = {"behavior": "deny", "message": "The user said no on the task's page." if answer == "deny"
                       else "Nobody answered on the task's page in time."}
        return {"content": [{"type": "text", "text": json.dumps(verdict, ensure_ascii=False)}]}

    def wait(self, qid):
        end = time.time() + WAIT
        while time.time() < end:
            try:
                a = json.loads(self.answer_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                a = {}
            if a.get("id") == qid:
                self.answer_path.unlink(missing_ok=True)
                return a.get("answer"), a.get("answers") or {}
            time.sleep(POLL)
        return None, {}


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


def main(sid):
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        Quiet(Permit(sid)).serve(sys.stdin, sys.stdout)
    except (KeyboardInterrupt, BrokenPipeError):
        pass


if __name__ == "__main__":
    main(sys.argv[1])
