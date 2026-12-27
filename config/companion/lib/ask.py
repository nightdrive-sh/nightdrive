"""Ask Claude from the page (#3184, #4397): the desktop's own Ask Claude (hypr/scripts/ask-claude, docs/claude.md),
the same conversation its toast shows. A request runs `ask-claude --start` as the toast's does: Claude Code with
Nightdrive's tools and nothing else, Access and its cards deciding as always. The turn runs on its own (a systemd user
unit) and writes its events to the conversation's events.jsonl, which the page reads here, as the toast reads it.

What the page gets:
- the state's `ask` (state()): the latest conversation's id, how long its events are, whether a turn runs, the last
  request's start and how it ended, for the home's tile; the page reads the events again when `size` grows.
- GET /api/ask?id=ID&from=N: the events from byte N on, as lines the desktop's AskClaudeEvents.js reads (the page
  imports it, lib/sharedjs.py). Slimmed (slim()): a tool's result is only whether it failed, never what it read (a
  mail, a note), and the answer's pieces as it is written come together, so a long turn is a few kilobytes.
- GET /api/ask/results?id=ID: the conversation's result cards (results.json, config/mcp/results.py), and
  /api/ask/files/NAME?id=ID a card's file (a sound, a picture), only one a card names.
- POST /api/ask {text, dictated?, fresh?, attach?}: a request. It goes on with the latest conversation, unless `fresh`
  (New on the page) or that one has been idle for FRESH_AFTER, as on the desktop (AskClaudeSession.qml stale()).
  attach: the paths of pictures the page sent first (POST /api/pictures {to: "ask"}, pictures.py, #4793), only
  Companion's own, which go as the toast's pieces do (`ask-claude --attach`, copied into the conversation) and are
  removed here once they are there.
- POST /api/ask/cancel: stops the running turn.
- /api/ask/podcasts: Claude's podcast suggestions, no conversation (podcastsuggest.py, #5742).
"""
import json
import os
import re
import subprocess
import threading
import time

import podcastsuggest

SCRIPT = os.path.expanduser("~/.config/hypr/scripts/ask-claude")
STATE_DIR = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "nightdrive", "ask")
FRESH_AFTER = 15 * 60       # seconds after the last turn when a request starts anew (AskClaudeSession.freshAfter)
STUCK_AFTER = 900 + 120     # seconds of no events before a "running" turn is asked about (ask-claude's LIMIT, a margin)
READ_MAX = 1024 * 1024      # bytes of events read for one GET: the page asks again from `next`
TEXT_MAX = 20000            # characters a request may have (the toast's field has no limit; Claude's prompt has one)
PROMPT_SHOWN = 80           # characters of the last request the tile shows
INPUT_MAX = 200             # characters of a tool's argument the page gets (AskClaudeTools.js shows 60)
NAME_MAX = 40               # the conversation's name (claude -n): the request's first line, as the toast names it
START_WAIT = 20             # seconds ask-claude --start may take
ATTACH_MOST = 10            # pictures with one request (msgpics.js's MOST)
ID = re.compile(r"[0-9a-f-]{36}")
FILE = re.compile(r"[^/\\\x00]{1,255}")


class AskError(ValueError):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


def _short(v):
    if isinstance(v, str):
        return v[:INPUT_MAX]
    if isinstance(v, list) and v and all(isinstance(x, str) for x in v[:5]):
        return [x[:INPUT_MAX] for x in v[:5]]
    return None


def slim(ev):
    """One event as the page needs it for AskClaudeEvents.read, or None for what it doesn't read"""
    if not isinstance(ev, dict):
        return None
    kind = ev.get("type")
    if kind in ("nightdrive_turn", "nightdrive_end"):
        return ev
    if kind == "stream_event":
        e = ev.get("event") or {}
        b = e.get("content_block") or {}
        d = e.get("delta") or {}
        if e.get("type") == "content_block_start" and b.get("type") == "tool_use":
            return {"type": kind, "event": {"type": e["type"], "content_block": {
                "type": "tool_use", "id": b.get("id"), "name": str(b.get("name") or "")}}}
        if e.get("type") == "content_block_delta" and d.get("type") == "text_delta":
            return {"type": kind, "event": {"type": e["type"], "delta": {"type": "text_delta", "text": d.get("text", "")}}}
        if e.get("type") == "content_block_stop":
            return {"type": kind, "event": {"type": "content_block_stop"}}
        return None
    content = (ev.get("message") or {}).get("content")
    if not isinstance(content, list):
        return None
    if kind == "assistant":
        # a step's arguments, for the words beside it: short strings only
        uses = [{"type": "tool_use", "id": c.get("id"),
                 "input": {k: s for k, v in (c.get("input") or {}).items() if (s := _short(v)) is not None}}
                for c in content if isinstance(c, dict) and c.get("type") == "tool_use"]
        return {"type": kind, "message": {"content": uses}} if uses else None
    if kind == "user":
        # whether a step failed, never what it read
        done = [{"type": "tool_result", "tool_use_id": c.get("tool_use_id"), "is_error": bool(c.get("is_error"))}
                for c in content if isinstance(c, dict) and c.get("type") == "tool_result"]
        return {"type": kind, "message": {"content": done}} if done else None
    return None


def _delta(ev):
    e = ev.get("event") if ev.get("type") == "stream_event" else None
    return e.get("delta", {}).get("text") if e and e.get("type") == "content_block_delta" else None


def slim_lines(raw):
    """Events' lines slimmed, an answer's pieces in a row joined into one"""
    out = []
    for line in raw:
        try:
            ev = slim(json.loads(line))
        except ValueError:
            continue
        if ev is None:
            continue
        if out and _delta(ev) is not None and _delta(out[-1]) is not None:
            out[-1]["event"]["delta"]["text"] += _delta(ev)
            continue
        out.append(ev)
    return out


class Ask:
    def __init__(self, script=SCRIPT, state_dir=STATE_DIR):
        self.script = script
        self.dir = state_dir
        self.seen = {}      # id → [bytes read, last request's start, last end's status, its end's time (ms), running]
        self.asked = 0      # when ask-claude --current was last asked about a turn that may be stuck
        self.pictures = None    # pictures.Pictures (state.py): the page's pictures a request may attach
        self.named = None   # namedpics.Named (state.py): small ones of a request's pictures
        self.fixing = None  # the thread that asks it
        self.podcasts = podcastsuggest.Suggest()

    def conv_dir(self, cid):
        if not isinstance(cid, str) or not ID.fullmatch(cid):
            raise AskError(404, "No such conversation")
        return os.path.join(self.dir, cid)

    def current(self):
        """The latest conversation's id (ask-claude writes it as a turn starts), or None"""
        try:
            with open(os.path.join(self.dir, "current")) as f:
                cid = f.read().strip()
        except OSError:
            return None
        return cid if ID.fullmatch(cid) else None

    def _events(self, cid):
        return os.path.join(self.conv_dir(cid), "events.jsonl")

    def _scan(self, cid, size):
        """The new lines' turns and ends, read from where the last look stopped"""
        got = self.seen.get(cid)
        if not got or size < got[0]:
            got = self.seen[cid] = [0, "", "", 0, False, 0]
        if size == got[0]:
            return got
        with open(self._events(cid), "rb") as f:
            f.seek(got[0])
            data = f.read(size - got[0])
        end = data.rfind(b"\n") + 1
        got[0] += end
        for line in data[:end].splitlines():
            if b'"nightdrive_' not in line:
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("type") == "nightdrive_turn":
                got[1:] = [str(ev.get("prompt") or "")[:PROMPT_SHOWN], "", 0, True, int(ev.get("at") or 0)]
            elif ev.get("type") == "nightdrive_end":
                got[2:5] = [str(ev.get("status") or ""), int(ev.get("at") or 0), False]
        return got

    def state(self):
        """For the state: {id, size, at, running, prompt, status, ended, turn} of the latest conversation, or {}.
        turn: when its last request was made (ms), which orders it against the Hub's on the page (#5105): `at` and
        `ended` move when a cut-off turn gets its end written long after (seal), or a title comes"""
        cid = self.current()
        if not cid:
            return {}
        try:
            st = os.stat(self._events(cid))
            bytes_read, prompt, status, ended, running, turn_at = self._scan(cid, st.st_size)
        except OSError:
            return {}
        # A turn that ended without its end line (killed with the session, the machine off): --current writes it
        if running and time.time() - st.st_mtime > STUCK_AFTER and time.time() - self.asked > STUCK_AFTER:
            self.asked = time.time()
            # on a thread of its own: state() runs inside the server's look, which it would hold up to START_WAIT,
            # and an AskError there failed the whole look (#4779)
            self.fixing = threading.Thread(target=self._current, daemon=True)
            self.fixing.start()
        return {"id": cid, "size": bytes_read, "at": int(st.st_mtime * 1000), "running": running,
                "prompt": prompt, "status": status, "ended": ended, "turn": turn_at}

    def _current(self):
        try:
            self._run(["--current"])
        except AskError as e:
            print("companion: ask-claude --current:", e, flush=True)

    def read(self, cid, start):
        """GET /api/ask: {id, lines, next, more} from byte `start` of its events"""
        try:
            start = max(0, int(start))
        except ValueError:
            raise AskError(400, "from: a byte offset")
        try:
            with open(self._events(cid), "rb") as f:
                f.seek(start)
                data = f.read(READ_MAX)
                end = data.rfind(b"\n") + 1
                # One line longer than READ_MAX (a tool's result: a whole mail) is passed over: slim() keeps nothing
                # of it but whether it failed, and the page needs no more than its step's mark
                while not end and len(data) == READ_MAX:
                    start += len(data)
                    data = f.read(READ_MAX)
                    end = data.find(b"\n") + 1
                    if end:
                        return {"id": cid, "lines": [], "next": start + end, "more": True}
        except FileNotFoundError:
            raise AskError(404, "No such conversation")
        lines = [self._with_pictures(cid, ev) for ev in slim_lines(data[:end].splitlines())]
        return {"id": cid, "lines": lines, "next": start + end, "more": len(data) == READ_MAX}

    def _copies(self, cid, ev):
        """The paths of a request's pictures by their names: the conversation's own copies (mcp/attachments.py)"""
        files = ev.get("attachments")
        names = [f.get("name") for f in files if isinstance(f, dict) and f.get("type") == "image"] if isinstance(files, list) else []
        folder = os.path.abspath(os.path.join(self.conv_dir(cid), "attachments"))
        return {n: os.path.join(folder, n) for n in names if isinstance(n, str) and n and "/" not in n}

    def _with_pictures(self, cid, ev):
        """A request's line, each of its pictures with its small one: `pic` {url, w, h} (namedpics.py, #6091)"""
        copies = self._copies(cid, ev) if ev.get("type") == "nightdrive_turn" and self.named else {}
        if not copies:
            return ev
        pics = {p["name"]: {k: p[k] for k in ("url", "w", "h") if k in p} for p in self.named.sent("ask:" + cid, copies.values())}
        return dict(ev, attachments=[dict(f, pic=pics[f["name"]]) if isinstance(f, dict) and f.get("name") in pics else f
                                     for f in ev["attachments"]])

    def said(self, cid):
        """Its answers as a thread's lines, as Claude wrote them, and its requests' pictures as a message names them:
        what pictures it has (namedpics.py, #6024, #6091)"""
        sent = []
        out = [{"role": "assistant", "kind": "text", "text": t} for t in self._texts(cid, sent)]
        return out + [{"role": "user", "kind": "text", "text": f"[Image: {p}]"} for p in sent]

    def _texts(self, cid, sent):
        """Its answers' texts; sent: a list its requests' pictures' paths are added to"""
        out, live = [], ""
        try:
            with open(self._events(cid), "rb") as f:
                for line in f:
                    # a tool's result may be a whole mail: only the lines that could be an answer's are parsed
                    turn = b'"nightdrive_turn"' in line
                    if not turn and b'"text_delta"' not in line and b'"content_block_stop"' not in line:
                        continue
                    try:
                        ev = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(ev, dict):
                        continue
                    ev = slim(ev) or {}
                    if ev.get("type") == "nightdrive_turn":
                        sent += self._copies(cid, ev).values()
                    elif _delta(ev) is not None:
                        live += _delta(ev)
                    elif (ev.get("event") or {}).get("type") == "content_block_stop" and live:
                        out.append(live)
                        live = ""
        except FileNotFoundError:
            raise AskError(404, "No such conversation")
        return out + [live] if live else out

    def results(self, cid):
        try:
            with open(os.path.join(self.conv_dir(cid), "results.json")) as f:
                cards = json.load(f).get("cards")
        except (OSError, ValueError, AttributeError):
            cards = []
        return {"cards": [c for c in cards if isinstance(c, dict)] if isinstance(cards, list) else []}

    def file(self, cid, name):
        """(path, mime) of a card's file: only one a card names, its type as results.py sniffed it"""
        if not FILE.fullmatch(name or "") or name in (".", ".."):
            raise AskError(404, "No such file")
        for c in self.results(cid)["cards"]:
            if c.get("file") == name:
                path = os.path.join(self.conv_dir(cid), "files", name)
                if os.path.isfile(path):
                    return path, str(c.get("mime") or "application/octet-stream")
        raise AskError(404, "No such file")

    def start(self, body):
        text = str(body.get("text") or "").strip()
        if not text:
            raise AskError(400, "Nothing to ask")
        if len(text) > TEXT_MAX:
            raise AskError(413, "Too long")
        files = self._attached(body.get("attach"))
        cid, look = self.current(), self.state()
        stale = not look or (not look["running"] and time.time() * 1000 - look["at"] > FRESH_AFTER * 1000)
        args = ["--start"] + (["--dictated"] if body.get("dictated") is True else [])
        for f in files:
            args += ["--attach", f]
        if body.get("fresh") is True or stale or not cid:
            line = text.split("\n")[0]
            name = line if len(line) <= NAME_MAX else re.sub(r"\s+\S*$", "", line[:NAME_MAX]) + "…"
            args += ["--name", name]
        else:
            args += ["--resume", cid]
        code, out = self._run(args + ["--", text])
        try:
            got = json.loads(out or "{}")
        except ValueError:
            got = {}
        if code == 0 and isinstance(got.get("id"), str):
            for f in files:         # the conversation has its copy now (ask-claude.d/unit.sh start_turn)
                self.pictures.drop(f)
            return {"id": got["id"]}
        error = got.get("error") if isinstance(got, dict) else None
        if code == 4 or error == "busy":
            raise AskError(409, "Claude is still on the last request")
        if code == 3 or error == "notools":
            raise AskError(503, "Claude Code or Nightdrive's tools aren't set up on the computer")
        raise AskError(500, str(error or "Ask Claude didn't start"))

    def _attached(self, paths):
        """The request's pictures as paths ask-claude may copy: Companion's own only (pictures.Pictures.own)"""
        if paths in (None, []):
            return []
        if not isinstance(paths, list) or len(paths) > ATTACH_MOST or not self.pictures:
            raise AskError(400, "Those pictures can't go with a request")
        try:
            return [self.pictures.own(p) for p in paths]
        except ValueError as e:
            raise AskError(400, str(e))

    def allow(self):
        """Raises when no more may be asked today: never here, the Hub's has a limit (config/hub/ask/server.py)"""

    def cancel(self):
        self._run(["--cancel"])
        return {"ok": True}

    def _run(self, args):
        try:
            p = subprocess.run([self.script] + args, capture_output=True, text=True, timeout=START_WAIT,
                               stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as e:
            raise AskError(500, f"Ask Claude didn't start: {e}")
        return p.returncode, p.stdout

    # The server's two doors (server.py)
    def get(self, parts, query):
        """(code, body) or (code, (path, mime)) for a file"""
        one = lambda k: (query.get(k) or [""])[0]
        try:
            if not parts:
                return 200, self.read(one("id"), one("from") or 0)
            if parts == ["podcasts"]:
                return 200, self.podcasts.get()
            if parts == ["results"]:
                return 200, self.results(one("id"))
            if len(parts) == 2 and parts[0] == "files":
                return 200, self.file(one("id"), parts[1])
        except AskError as e:
            return e.code, {"error": str(e)}
        return 404, {"error": "Not found"}

    def post(self, parts, body):
        body = body if isinstance(body, dict) else {}
        try:
            if not parts:
                return 200, self.start(body)
            if parts == ["cancel"]:
                return 200, self.cancel()
            if parts == ["podcasts"]:
                return self.podcasts.ask(body, self.allow)
        except AskError as e:
            return e.code, {"error": str(e)}
        return 404, {"error": "No such request"}
