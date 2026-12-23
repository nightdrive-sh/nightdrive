"""One Ask Claude turn on the Hub's machine (#4399, #4421): `claude -p` with the flags the desktop's ask-claude gives
(hypr/scripts/ask-claude.d/setup.sh, without the web), its tools the Hub's MCP server (config/mcp/hub.py), its events
in the conversation's events.jsonl in the desktop's form, so whoever reads the desktop's (Companion's lib/ask.py, the
toast's AskClaudeEvents.js) reads these too:

    {"type":"nightdrive_turn","prompt":…,"at":ms,"hub":true}     before Claude starts
    …Claude Code's stream-json, one object a line…
    {"type":"nightdrive_end","status":done|error|timeout|cancelled,"message":…,"at":ms}

The copy of Tasks, Notes, Inbox and Podcasts is synced with the Hub before the turn (what the phone just changed) and after it
(what Claude changed), joined to it again first when `ask on` named another (joined.py). A sync that fails is said in
the conversation, in a line of text before Claude's answer or after it (notice()), and Claude is told of the first in
its system prompt: else Claude would answer from an old copy, and its changes stay on the server, unseen (#4679). Each
turn's system prompt is its own, so a resumed conversation hears of a sync that failed now, and no more of an old one
(system_prompt.py, #5081).
Everything lives in the service's own HOME: the copy, Claude Code's settings and sessions, the
conversations (~/.local/state/nightdrive/ask, the desktop's layout).
"""
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import joined

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
# By its path, not through sys.path: Tasks' lib has a turn.py and a remote.py of its own
_spec = importlib.util.spec_from_file_location("system_prompt", REPO / "plugins/tasks/lib/system_prompt.py")
system_prompt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(system_prompt)

LIMIT = 900             # seconds Claude gets for one turn (ask-claude's LIMIT)
SYNC_WAIT = 120         # seconds a sync may take before the turn goes on without it
SERVER = "nightdrive"   # the tools are mcp__nightdrive__*, as on the desktop
# The apps the copy syncs, the most (apps.rules: not Snippets, whose texts a desktop types, #4575); the plugins of
# server.PLUGINS among them make Notes', Inbox's and Podcasts' rules want their folders
APPS = "tasks notes inbox podcasts"
HOST = "hub"            # the copy's name where a device's name goes (an Inbox message's, a conflict's copy)
CREDENTIAL = "claude-token"     # LoadCredentialEncrypted='s name (install.py)

SYSTEM = ("You run on the user's Nightdrive Hub, a small always-on server, while their computer is off: they asked "
          "from their phone (Nightdrive's Ask Claude) and see each step you take and your messages as they come. "
          "Your only tools are Nightdrive's on the Hub: their Tasks, Notes, Inbox and Podcasts. No shell, no files, "
          "no web pages, no mail, music, calendar or devices: if the request needs those, say briefly that it works once "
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
               CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", NIGHTDRIVE_HUB_APPS=APPS)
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


def unsynced(why):
    """The system prompt's line for a turn whose sync before it failed."""
    return (" Syncing with the Hub failed just before this request (%s), so their Tasks, Notes, Inbox and Podcasts here "
            "may be out of date, and what you change reaches their devices only once it syncs. They see this too; mention it "
            "only when it matters to the answer." % why)


def notice(text):
    """A line of text in the conversation as Claude's own text comes (a block of its own), which every reader of the
    events shows: the desktop's AskClaudeEvents.js and Companion's, through lib/ask.py's slim()."""
    return (line({"type": "stream_event", "nightdrive": "sync",
                  "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}}}) +
            line({"type": "stream_event", "nightdrive": "sync", "event": {"type": "content_block_stop"}}))


def flags(cid, resumed, name, mcp, model=None, extra="", own=()):
    """own: system_prompt.unrecorded's, for this turn's system prompt on a resumed one too"""
    sess = ["--resume", cid] if resumed else ["--session-id", cid] + (["-n", name] if name else [])
    return (["-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages"] + sess +
            (["--model", model] if model else []) + FIXED +
            ["--mcp-config", mcp, "--append-system-prompt", SYSTEM + extra] + list(own))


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

    def __init__(self, home, claude, state_dir, model=None, limit=LIMIT, hub=None, hub_id=None):
        self.home, self.claude, self.dir = Path(home), str(claude), Path(state_dir)
        self.model, self.limit = model, limit
        self.hub, self.hub_id = hub, hub_id     # what `ask on` named (server.py's --hub, --hub-id)
        self.lock = threading.Lock()
        self.proc = None
        self.thread = None
        self.cancelled = False

    def podcasts_env(self):
        """For `podcasts suggest` (Companion's podcastsuggest.py, #5742): the copy's podcasts, and Claude with its token,
        found in PATH as on a computer"""
        env = child_env(self.home, None)
        env["PATH"] = os.path.dirname(self.claude) + os.pathsep + env["PATH"]
        tok = token()
        if tok:
            env["CLAUDE_CODE_OAUTH_TOKEN"] = tok
        return env

    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def sync(self, cid=None):
        """One sync of the copy with the Hub: None when it went, else why not in a line (the turn goes on with the
        copy as it is)."""
        if self.hub:
            why = joined.ensure(self.home, self.hub, self.hub_id, env=child_env(self.home, None))
            if why:
                return why
        cmd = [sys.executable, str(REPO / "config/hub/lib/cli.py"), "sync", "--quiet", "--json"]
        try:
            r = subprocess.run(cmd, env=child_env(self.home, cid), cwd=str(self.home), timeout=SYNC_WAIT,
                               stdin=subprocess.DEVNULL, capture_output=True, text=True)
        except subprocess.TimeoutExpired:
            return "it took over %d seconds" % SYNC_WAIT
        except (OSError, subprocess.SubprocessError) as e:
            return str(e)
        return sync_failure(r.returncode, r.stdout, r.stderr)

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
        before = self.sync(cid)
        if before:
            with open(ev, "ab") as f:
                f.write(notice("Couldn't sync with the Hub first, so this answer may come from an older copy of "
                               "Tasks, Notes, Inbox and Podcasts: %s\n" % before))
            start = ev.stat().st_size
        status, message = "error", ""
        mcp = conv / "mcp.json"
        try:
            mcp.write_text(json.dumps(mcp_config(cid)))
            os.chmod(str(mcp), 0o600)
            env = child_env(self.home, cid)
            own = system_prompt.unrecorded(self.claude, env)    # before the lock, which cancel() takes
            tok = token()
            if tok:
                env["CLAUDE_CODE_OAUTH_TOKEN"] = tok
            with open(ev, "ab") as out, open(conv / "err", "wb") as err:
                with self.lock:
                    if self.cancelled:
                        raise _Cancelled()
                    self.proc = subprocess.Popen([self.claude] +
                                                 flags(cid, resumed, name, str(mcp), self.model,
                                                       unsynced(before) if before else "", own) +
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
        # Synced before the end line, so what the phone reads once the turn ended is on the Hub already
        after = self.sync(cid)
        with open(ev, "ab") as f:
            if after:
                f.write(notice("What Claude changed hasn't reached the Hub yet: %s\n" % after))
            f.write(end_line(status, message))


class _Cancelled(Exception):
    pass


def sync_failure(code, out, err):
    """None for a sync that went (`hub sync --quiet --json`), else why not. Nothing printed and 0: another sync held
    the lock, which syncs the same."""
    try:
        st = json.loads(out)
    except ValueError:
        st = None
    if isinstance(st, dict) and st.get("state") in ("ok", None) and not code:
        return None
    if isinstance(st, dict) and st.get("state") == "offline":
        return "the Hub is out of reach (%s)" % (st.get("error") or "")
    if isinstance(st, dict) and st.get("state") == "hub_changed":
        return ("another Hub answers at %s (its id changed): once your computer has joined it, run nightdrive hub "
                "setup … ask on again there" % st.get("url"))
    if isinstance(st, dict) and st.get("error"):
        return str(st["error"])[:300]
    if not code and not out.strip():
        return None
    lines = [ln for ln in (err or "").splitlines() if ln.strip()]
    return (lines[-1][:300] if lines else "exit %d" % code)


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
