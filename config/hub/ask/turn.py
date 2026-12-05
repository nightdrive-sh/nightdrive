"""One Ask Claude turn on the Hub's machine (#4399, #4421): `claude -p` with the flags the desktop's ask-claude gives
(hypr/scripts/ask-claude.d/setup.sh, without the web), its tools the Hub's MCP server (config/mcp/hub.py), its events
in the conversation's events.jsonl in the desktop's form, so whoever reads the desktop's (Companion's lib/ask.py, the
toast's AskClaudeEvents.js) reads these too:

    {"type":"nightdrive_turn","prompt":…,"at":ms,"hub":true}     before Claude starts
    …Claude Code's stream-json, one object a line…
    {"type":"nightdrive_end","status":done|error|timeout|cancelled,"message":…,"at":ms}

The copy of Tasks, Notes and Inbox is synced with the Hub before the turn (what the phone just changed) and after it
(what Claude changed). Everything lives in the service's own HOME: the copy, Claude Code's settings and sessions, the
conversations (~/.local/state/nightdrive/ask, the desktop's layout).
"""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
LIMIT = 900             # seconds Claude gets for one turn (ask-claude's LIMIT)
SYNC_WAIT = 120         # seconds a sync may take before the turn goes on without it
SERVER = "nightdrive"   # the tools are mcp__nightdrive__*, as on the desktop
HOST = "hub"            # the copy's name where a device's name goes (an Inbox message's, a conflict's copy)
CREDENTIAL = "claude-token"     # LoadCredentialEncrypted='s name (install.py)

SYSTEM = ("You run on the user's Nightdrive Hub, a small always-on server, while their computer is off: they asked "
          "from their phone (Nightdrive's Ask Claude) and see each step you take and your messages as they come. "
          "Your only tools are Nightdrive's on the Hub: their Tasks, Notes and Inbox. No shell, no files, no web "
          "pages, no mail, music, calendar or devices: if the request needs those, say briefly that it works once "
          "the computer is on. Do what the request asks with the tools, then answer briefly in plain text (no "
          "Markdown, tables or headings), in the language of the request.")

# What the desktop's run gives too, read by turn_test.py from setup.sh so the two can't drift apart unseen
FIXED = ["--restricted", "--tools", "", "--strict-mcp-config", "--permission-mode", "dontAsk",
         "--allowedTools", "mcp__%s__*" % SERVER,
         "--disallowedTools", "Bash", "Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch"]


def now_ms():
    return int(time.time() * 1000)


def line(obj):
    return (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")


def end_line(status, message=""):
    return line({"type": "nightdrive_end", "status": status, "message": message or "", "at": now_ms()})


def token():
    """The subscription's token, from systemd's decrypted credential (never in the unit or the environment file)."""
    d = os.environ.get("CREDENTIALS_DIRECTORY")
    if not d:
        return None
    try:
        return (Path(d) / CREDENTIAL).read_text().strip() or None
    except OSError:
        return None


def child_env(home, cid):
    """The environment of Claude and the syncs: the service's own home, no desktop, and the token for Claude only."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "XDG_", "NIGHTDRIVE_"))}
    env.pop("CREDENTIALS_DIRECTORY", None)
    env.update(HOME=str(home), NIGHTDRIVE_HOST=HOST, NIGHTDRIVE_HUB_NO_TIMER="1", DISABLE_AUTOUPDATER="1",
               CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
    env.setdefault("PATH", "/usr/bin:/bin")
    if cid:
        env["NIGHTDRIVE_ASK_ID"] = cid
    return env


def mcp_config(cid):
    """The Hub's server, the conversation's id passed on as the desktop's run does (the change log marks its changes
    with it), through env on the command line, which holds however Claude Code passes environments on."""
    return {"mcpServers": {SERVER: {"type": "stdio", "command": "/usr/bin/env",
                                    "args": ["NIGHTDRIVE_ASK_ID=%s" % cid, sys.executable,
                                             str(REPO / "config/mcp/hub.py")]}}}


def flags(cid, resumed, name, mcp, model=None):
    sess = ["--resume", cid] if resumed else ["--session-id", cid] + (["-n", name] if name else [])
    return (["-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages"] + sess +
            (["--model", model] if model else []) + FIXED + ["--mcp-config", mcp, "--append-system-prompt", SYSTEM])


def ended(events):
    """(status, message, answer) from this turn's lines (bytes), as run.sh decides it."""
    result = None
    for raw in events.splitlines():
        try:
            ev = json.loads(raw)
        except ValueError:
            continue
        if isinstance(ev, dict) and ev.get("type") == "result":
            result = ev
    if result is None:
        return "error", "", ""
    answer = str(result.get("result") or "")
    if result.get("is_error") is True or not answer.strip():
        return "error", answer if result.get("is_error") is True else "", ""
    return "done", "", answer


class Runner:
    """Runs one turn at a time in a thread of the server. claude: Claude Code's path; home: the service's HOME."""

    def __init__(self, home, claude, state_dir, model=None, limit=LIMIT):
        self.home, self.claude, self.dir = Path(home), str(claude), Path(state_dir)
        self.model, self.limit = model, limit
        self.lock = threading.Lock()
        self.proc = None
        self.thread = None
        self.cancelled = False

    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def sync(self, cid=None):
        """One sync of the copy with the Hub; False when it didn't go (the turn goes on with the copy as it is)."""
        cmd = [sys.executable, str(REPO / "config/hub/lib/cli.py"), "sync", "--quiet"]
        try:
            return subprocess.run(cmd, env=child_env(self.home, cid), cwd=str(self.home), timeout=SYNC_WAIT,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def start(self, cid, prompt, name=None, resumed=False):
        """Writes the turn's first line and starts it; False while one runs."""
        with self.lock:
            if self.running():
                return False
            conv = self.dir / cid
            conv.mkdir(parents=True, exist_ok=True, mode=0o700)
            with open(conv / "events.jsonl", "ab") as f:
                f.write(line({"type": "nightdrive_turn", "prompt": prompt, "at": now_ms(), "hub": True}))
            (self.dir / "current").write_text(cid + "\n")
            self.cancelled = False
            self.thread = threading.Thread(target=self.run, args=(cid, prompt, name, resumed), daemon=True)
            self.thread.start()
            return True

    def cancel(self):
        with self.lock:
            self.cancelled = True
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()

    def run(self, cid, prompt, name, resumed):
        conv = self.dir / cid
        ev = conv / "events.jsonl"
        start = ev.stat().st_size
        self.sync(cid)
        status, message = "error", ""
        mcp = conv / "mcp.json"
        try:
            mcp.write_text(json.dumps(mcp_config(cid)))
            os.chmod(str(mcp), 0o600)
            env = child_env(self.home, cid)
            tok = token()
            if tok:
                env["CLAUDE_CODE_OAUTH_TOKEN"] = tok
            with open(ev, "ab") as out, open(conv / "err", "wb") as err:
                with self.lock:
                    if self.cancelled:
                        raise _Cancelled()
                    self.proc = subprocess.Popen([self.claude] + flags(cid, resumed, name, str(mcp), self.model) +
                                                 ["--", prompt], cwd=str(self.home), env=env, stdout=out,
                                                 stderr=err, stdin=subprocess.DEVNULL)
                try:
                    rc = self.proc.wait(timeout=self.limit)
                except subprocess.TimeoutExpired:
                    self.proc.terminate()
                    try:
                        self.proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        self.proc.kill()
                        self.proc.wait()
                    rc = 124
            with open(ev, "rb") as f:
                f.seek(start)
                status, message, _ = ended(f.read())
            if self.cancelled:
                status, message = "cancelled", ""
            elif rc == 124:
                status, message = "timeout", "Stopped after %d minutes" % (self.limit // 60)
            elif status == "done" and rc:
                status = "error"
            if status == "error" and not message.strip():
                message = last_line(conv / "err") or ("Claude stopped (%d)" % rc if rc else "")
        except _Cancelled:
            status = "cancelled"
        except OSError as e:
            message = "Claude Code didn't start: %s" % e
        finally:
            with self.lock:
                self.proc = None
            try:
                mcp.unlink()
            except OSError:
                pass
        with open(ev, "ab") as f:
            f.write(end_line(status, message))
        self.sync(cid)


class _Cancelled(Exception):
    pass


def last_line(path):
    try:
        lines = [ln.strip() for ln in Path(path).read_text(errors="replace").splitlines() if ln.strip()]
    except OSError:
        return ""
    return lines[-1][:300] if lines else ""


def seal(state_dir):
    """A turn the service didn't see end (stopped with it, the machine off) gets its end, so nothing waits on it."""
    try:
        cid = (Path(state_dir) / "current").read_text().strip()
        ev = Path(state_dir) / cid / "events.jsonl"
        with open(ev, "rb") as f:
            last = f.read().splitlines()[-1]
    except (OSError, IndexError):
        return
    try:
        if json.loads(last).get("type") == "nightdrive_end":
            return
    except (ValueError, AttributeError):
        pass
    with open(ev, "ab") as f:
        f.write(end_line("error", "Stopped before it answered"))
