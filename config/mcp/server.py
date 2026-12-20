#!/usr/bin/env python3
"""Nightdrive's MCP server: the protocol only (`nightdrive mcp` runs it; plan: Dashboard #1761).

JSON-RPC 2.0 over stdio, one message a line (MCP's stdio transport), Python's stdlib only. It answers initialize,
ping, tools/list and tools/call; every other request gets MCP's "method not found". What the tools are and how they
run is not this file's business: it asks a tool provider (`list()` and `call(name, arguments)`): registry.py, which
reads the core's and the plugins' tool files and the user's Access.

stdout carries the protocol and nothing else; diagnostics go to stderr, which Claude Code keeps as the server's log.
"""

import json
import queue
import subprocess
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import confirm  # noqa: E402  (after the path above)
from registry import Registry, ToolError, UnknownTool, only  # noqa: E402

NAME = "nightdrive"
# Newest first. A client asking for one of these gets it back; any other gets the newest, and the client decides
# whether it can live with that (MCP › Lifecycle › Version negotiation).
PROTOCOL_VERSIONS = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]

INSTRUCTIONS = """\
Nightdrive is a desktop for Fedora built on Hyprland and Quickshell: a top bar with menus, a launcher, and its own \
apps (Mail, Contacts, Deck, Ferry) and plugins. These tools act on the desktop of the person you are talking to, on \
this machine. Which tools you see follows their Settings › Claude › Access: what they said No to isn't listed, \
and a line below names it if any is. Tools that change something tell the user, who can undo it. Some calls ask the user on screen first: those with \
consequences (sending, devices, installing) always, and any read, change or delete they chose to be asked about, so \
ask for what you need in as few calls as you can. A refusal there is the user's answer, not an error to work around.

Nightdrive's documentation is in your tools, as this machine has it: docs_search before you guess how something \
works, where a setting is or which command does it, then docs_read for the section; shortcuts for the keys; \
nightdrive_status for the version, channel, theme, displays and which apps and plugins are installed. Settings are in \
the launcher (⌘ Space › Settings), and most have a `nightdrive` command (`nightdrive help` lists them). Answer with \
the path a user clicks or the key they press, as the docs give it."""

# A server for a few tools (registry.only): the rest the text above tells of isn't there
ONLY_INSTRUCTIONS = """\
A few of the tools of Nightdrive, the desktop of the person you are talking to. Tools that change something tell the \
user, who can undo it. A refusal is the user's answer, not an error to work around."""

# JSON-RPC 2.0's error codes, as MCP uses them
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603


class RpcError(Exception):
    """A request that gets an error response instead of a result."""

    def __init__(self, code, message, data=None):
        super().__init__(message)
        self.code, self.message, self.data = code, message, data


def version():
    """The release tag this checkout is at, as `nightdrive version` reads it (e.g. 0.6.1-3-gabc1234), else "dev":
    serverInfo shouldn't fail for want of git."""
    repo = Path(__file__).resolve().parents[2]
    try:
        out = subprocess.run(["git", "-C", str(repo), "describe", "--tags", "--match", "v[0-9]*.[0-9]*.[0-9]*"],
                             capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return "dev"
    return out.stdout.strip().removeprefix("v") or "dev"


class Server:
    def __init__(self, tools):
        self.tools = tools
        self.client = None  # clientInfo from initialize, for the log
        self.running = None  # the id of the request being handled, which a cancel can name
        self.waiting = set()  # ids of requests read and not yet answered
        self.cancelled = set()  # of those, the ones the client cancelled: not run, or not answered (MCP › Cancellation)
        self.gone = False  # stdin ended: what is still queued runs, but no card waits for an answer no one reads
        self.listed = None  # the names tools/list last gave: a call that changes them sends list_changed (#5554)

    # The methods, by name. A handler takes params (a dict) and returns the result, or raises RpcError.

    def initialize(self, params):
        asked = params.get("protocolVersion")
        if not isinstance(asked, str):
            raise RpcError(INVALID_PARAMS, "initialize needs protocolVersion")
        self.client = params.get("clientInfo") or {}
        who = " ".join(str(self.client[k]) for k in ("name", "version") if k in self.client) or "a client"
        log(f"initialize from {who}, protocol {asked}")
        return {
            "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
            # listChanged: a call that changes what is listed (access_request's grant, Access changed meanwhile, a
            # once grant used) is followed by notifications/tools/list_changed (#5554)
            "capabilities": {"tools": {"listChanged": True}},
            "serverInfo": {"name": NAME, "title": "Nightdrive", "version": version()},
            "instructions": "\n\n".join(filter(None, [INSTRUCTIONS if only() is None else ONLY_INSTRUCTIONS,
                                                       self.off_line()])),
        }

    def off_line(self):
        """What Access has at No, for the instructions (grants.off_line); a provider without it has none."""
        try:
            return self.tools.off_line() if hasattr(self.tools, "off_line") else ""
        except Exception as e:   # the instructions without it, not a failed initialize
            log(f"off line failed: {e!r}")
            return ""

    def changed(self):
        """notifications/tools/list_changed when what tools/list would give differs from what it last gave, else
        None. Only once the client has listed: before that there is nothing for it to read again."""
        if self.listed is None:
            return None
        try:
            names = {t["name"] for t in self.tools.list()}
        except Exception as e:
            log(f"list after a call failed: {e!r}")
            return None
        if names == self.listed:
            return None
        self.listed = names
        return {"jsonrpc": "2.0", "method": "notifications/tools/list_changed"}

    def ping(self, params):
        return {}

    def tools_list(self, params):
        # One page: the tools are a few dozen at most, so no cursor
        tools = self.tools.list()
        self.listed = {t["name"] for t in tools}
        return {"tools": tools}

    def tools_call(self, params):
        name = params.get("name")
        arguments = params.get("arguments", {})
        if not isinstance(name, str):
            raise RpcError(INVALID_PARAMS, "tools/call needs a tool name")
        if not isinstance(arguments, dict):
            raise RpcError(INVALID_PARAMS, "arguments must be an object")
        try:
            return self.tools.call(name, arguments)
        except UnknownTool:
            raise RpcError(INVALID_PARAMS, f"Unknown tool: {name}")
        except ToolError as e:
            # A tool that ran and failed is a result Claude reads and can act on, not a protocol error
            return {"content": [{"type": "text", "text": str(e)}], "isError": True}

    METHODS = {
        "initialize": initialize,
        "ping": ping,
        "tools/list": tools_list,
        "tools/call": tools_call,
    }

    def handle(self, message):
        """One parsed message in, the response to write out (a dict), or None for a notification."""
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            # A batch (a list) too: MCP left JSON-RPC batches out in 2025-06-18
            return error_response(None, INVALID_REQUEST, "Not a JSON-RPC 2.0 message")
        if "method" not in message:
            return None  # a response to a request of ours: we send none yet
        mid = message.get("id")
        notification = "id" not in message
        method = message["method"]
        params = message.get("params", {})
        if notification:
            # notifications/initialized; notifications/cancelled is read as it comes (listen), not after the call
            return None
        if not isinstance(mid, (str, int)) or isinstance(mid, bool):
            return error_response(None, INVALID_REQUEST, "id must be a string or a number")
        if not isinstance(method, str) or not isinstance(params, dict):
            return error_response(mid, INVALID_REQUEST, "method must be a string and params an object")
        handler = self.METHODS.get(method)
        if handler is None:
            return error_response(mid, METHOD_NOT_FOUND, f"Method not found: {method}")
        if mid in self.cancelled:
            return None   # cancelled before it ran: nothing is done, and serve sends nothing
        if not self.gone:
            confirm.CANCELLED.clear()
        self.running = mid   # after the clear: a cancel that comes now stays set
        if mid in self.cancelled:
            confirm.CANCELLED.set()   # one that came between the check above and now
        try:
            return {"jsonrpc": "2.0", "id": mid, "result": handler(self, params)}
        except RpcError as e:
            return error_response(mid, e.code, e.message, e.data)
        except Exception as e:  # a bug in a handler mustn't end the session
            log(f"{method} failed: {e!r}")
            return error_response(mid, INTERNAL_ERROR, f"Internal error: {e}")
        finally:
            self.running = None

    def listen(self, stdin, lines):
        """The reader (a thread of its own): each line to the queue, and a cancel of the call being handled, or the
        client going away, at once to the confirmation card, which waits in the main thread (#1865). None at the end."""
        for line in stdin:
            try:
                message = json.loads(line)
            except ValueError:
                message = None
            if isinstance(message, dict) and message.get("method") == "notifications/cancelled":
                params = message.get("params")
                rid = params.get("requestId") if isinstance(params, dict) else None
                if isinstance(rid, (str, int)) and rid in self.waiting:
                    self.cancelled.add(rid)
                    if rid == self.running:
                        confirm.CANCELLED.set()
                    log(f"request {rid} cancelled by the client")
            elif isinstance(message, dict) and "method" in message and isinstance(message.get("id"), (str, int)):
                self.waiting.add(message["id"])
            lines.put(line)
        # A pipe (printf … | nightdrive mcp) ends before its answers are written, so the queue still runs; a card
        # can't be answered for a client that is gone
        self.gone = True
        confirm.CANCELLED.set()
        lines.put(None)

    def serve(self, stdin, stdout):
        lines = queue.Queue()
        threading.Thread(target=self.listen, args=(stdin, lines), daemon=True).start()
        while (line := lines.get()) is not None:
            if not line.strip():
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError as e:
                message, response = None, error_response(None, PARSE_ERROR, f"Parse error: {e}")
            else:
                response = self.handle(message)
            mid = message.get("id") if isinstance(message, dict) else None
            if isinstance(mid, (str, int)) and mid in self.waiting:
                self.waiting.discard(mid)
                if mid in self.cancelled:   # the client stopped waiting for it
                    self.cancelled.discard(mid)
                    continue
            if response is not None:
                write(stdout, response)
            if isinstance(message, dict) and message.get("method") == "tools/call":
                note = self.changed()
                if note is not None:
                    write(stdout, note)


def write(stdout, message):
    # ensure_ascii off: the tools speak Finnish too, and MCP's stdio is UTF-8
    stdout.write(json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n")
    stdout.flush()


def error_response(mid, code, message, data=None):
    error = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": mid, "error": error}


def log(text):
    print(f"nightdrive mcp: {text}", file=sys.stderr, flush=True)


def main():
    # UTF-8 whatever the locale: a client may start us with LANG unset
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    # The tools of the core and the plugins that are on, as the user's Access lets Claude see them (registry.py)
    server = Server(Registry())
    try:
        server.serve(sys.stdin, sys.stdout)
    except (KeyboardInterrupt, BrokenPipeError):
        pass  # the client went away: that is how a stdio session ends


if __name__ == "__main__":
    main()
