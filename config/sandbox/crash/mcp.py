"""Nightdrive's MCP server killed under Claude. It has no supervisor and needs none: Claude starts it, one per
conversation, and starts it again. What has to last is what it wrote: a change it made, and the log that undoes it."""
import json
import subprocess

HELLO = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
    "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "crash", "version": "1"}}}


class Server:
    def __init__(self):
        self.p = subprocess.Popen(["nightdrive", "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True)
        self.ask(HELLO)
        self.say({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def say(self, msg):
        self.p.stdin.write(json.dumps(msg) + "\n")
        self.p.stdin.flush()

    def ask(self, msg):
        self.say(msg)
        while line := self.p.stdout.readline():
            got = json.loads(line)
            if got.get("id") == msg["id"]:
                return got.get("result", {})
        return {}

    def call(self, name, **arguments):
        r = self.ask({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": name, "arguments": arguments}})
        return (r.get("content") or [{}])[0].get("text", ""), r.get("isError", False)


def waits():
    out = subprocess.run(["nightdrive", "remind", "list", "--json"], capture_output=True, text=True).stdout
    return "kept over a crash" in out


def test():
    """"" or the finding."""
    one = Server()
    text, bad = one.call("remind_add", when="3h", message="kept over a crash")
    one.p.kill()
    one.p.wait()
    if bad or not text:
        return f"remind_add before the kill: {text or 'no answer'}"
    two = Server()
    try:
        tools = two.ask({"jsonrpc": "2.0", "id": 3, "method": "tools/list"}).get("tools", [])
        if not tools:
            return "a new server lists no tools"
        if not waits():
            return "the change it made is gone"
        # By its id: without one it undoes only what this conversation did
        change = json.loads(two.call("recent_changes")[0])["changes"][0]
        text, bad = two.call("undo_change", id=change["id"])
        if bad:
            return f"the change can't be undone any more: {text}"
        return "its undo says done, but the change is still there" if waits() else ""
    finally:
        two.p.kill()
