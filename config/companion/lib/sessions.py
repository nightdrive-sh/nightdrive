"""The Claude Code sessions on this desktop, as the companion shows them (protocol.md › State).

Which windows run Claude comes from topbar/scripts/claude-sessions, the same as the bar's (quickshell/Claude.qml); what
each one is doing from its window's title, which Claude Code sets (✳ when it waits for you, a spinner while it works).
A permission request waiting in hypr/scripts/claude-notify leaves <address>.perm in its state folder, with what it asks
and the request's id as JSON, and the hook takes <address>.answer as the answer ("allow ID" or "deny ID"): an answer
for another request of the session is thrown away. A question with choices (AskUserQuestion) comes to the same hook as
a permission request: it leaves <address>.ask instead, the questions whole, and takes "answer ID {question: answer}".
An edit, a write, an MCP tool or a long command is shown whole before its Allow (permission.py: review).
Tasks' runs (Do task, tasks_run, a project's PM) have no window: claude-sessions lists them too, and taskruns.py makes
them tiles whose id is run-<session id>, answered through the `tasks` command (#3919).
"""
import json
import os
import re
import shutil
import subprocess
import time

import permission
import sessionscan
import taskruns
import transcript

HOME = os.path.expanduser("~")
# This checkout's own claude-sessions (it gives each session's transcript), else the desktop's
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
SESSIONS = next((p for p in (f"{_REPO}/config/topbar/scripts/claude-sessions",
                             f"{HOME}/.config/topbar/scripts/claude-sessions") if os.access(p, os.X_OK)), "")
STATE = os.path.join(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"), "nightdrive", "claude-notify")
WAITING_GLYPH = "✳"
LETTER = re.compile(r"[A-Za-z0-9À-ɏ]")
REQUEST = re.compile(r"[A-Za-z0-9]{1,32}")      # mktemp's random part, in claude-notify
QUICKSHELL_CLASS = "org.quickshell"           # every Quickshell window's, Nightdrive's apps too
MAX_ANSWER = 4000                               # characters of one answer (words of your own)


def _run_json(argv, default):
    try:
        out = subprocess.run(argv, capture_output=True, text=True, timeout=5).stdout
        return json.loads(out) if out.strip() else default
    except (OSError, subprocess.SubprocessError, ValueError):
        return default


def _parse_title(title):
    """("working" | "waiting", topic) from Claude Code's window title, as Claude.qml reads it."""
    m = re.match(r"^(\S)\s+(.*)$", title or "")
    if not m or m.group(1) == WAITING_GLYPH or LETTER.match(m.group(1)):
        return "waiting", (m.group(2) if m and not LETTER.match(m.group(1)) else title) or ""
    return "working", m.group(2)


def _permission(address):
    """What the session's permission request asks, or None. An old hook only touches the file: then Deny alone."""
    path = os.path.join(STATE, f"{address}.perm")
    try:
        with open(path) as f:
            text = f.read().strip()
    except OSError:
        return None
    try:
        p = json.loads(text) if text else {}
    except ValueError:
        p = {}
    req = str(p.get("request", ""))
    ok = bool(REQUEST.fullmatch(req))
    # what: all it allows (the notification's rule), so Allow can sit beside it; otherwise Allow only after Review has
    # shown the input whole (permission.py), when the hook left it
    shown = bool(p.get("allow")) and ok
    review = not shown and ok and bool(p.get("whole")) and permission.whole(STATE, address, req)
    return {"tool": p.get("tool", "a tool"), "what": p.get("what", ""), "request": req,
            "allow": shown or review, "review": review}


def _question(address):
    """The question the session asks with choices (claude-notify's <address>.ask), or None:
    {request, questions: [{question, header, multiSelect, options: [{label, description}]}]}."""
    try:
        with open(os.path.join(STATE, f"{address}.ask")) as f:
            q = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(q, dict) or not REQUEST.fullmatch(str(q.get("request", ""))):
        return None
    out = []
    for x in q.get("questions") or []:
        if isinstance(x, dict) and x.get("question"):
            out.append({"question": str(x["question"]), "header": str(x.get("header") or ""),
                        "multiSelect": x.get("multiSelect") is True,
                        "options": [{"label": str(o.get("label", "")), "description": str(o.get("description") or "")}
                                    for o in x.get("options") or [] if isinstance(o, dict) and o.get("label")]})
    return {"request": q["request"], "questions": out} if out else None


def whole_request(perm, read):
    """The permission request with its input whole ({..., fields}: permission.fields), for Review; ValueError when it
    no longer asks or its input isn't there to show (too long: answered at the computer)."""
    if not perm:
        raise ValueError("It no longer asks")
    got = read(perm["request"])
    if got is None:
        raise ValueError("Too long to show here whole: answer it at the computer")
    return {**perm, "fields": got}


def check_answers(question, request, answers):
    """The answers to send, {question: text}, or ValueError: every question it asks answered, for the request shown."""
    if not question:
        raise ValueError("It no longer asks")
    if request != question["request"]:
        raise ValueError("It asks something else now: read it again")
    if not isinstance(answers, dict):
        raise ValueError("No answers")
    out = {}
    for q in question["questions"]:
        a = answers.get(q["question"])
        a = re.sub(r"[\x00-\x1f\x7f]+", " ", a).strip() if isinstance(a, str) else ""
        if not a:
            raise ValueError(f"Answer “{q['header'] or q['question']}” too")
        out[q["question"]] = a[:MAX_ANSWER]
    return out


class Sessions:
    """Keeps what changed between looks: a session that went from working to waiting while its window wasn't the
    active one wants you, until it works again or you go to it (here or on the desktop)."""

    def __init__(self):
        self.last_state = {}
        self.wants = set()
        self.listed = {}               # the windows the last look found running Claude Code → (transcript, dir, started)
        self.pids = {}                 # …and each one's claude process, for typing to it (control.type_text)
        self.asking = set()            # …and those that ask something only their terminal shows
        self.active = {}               # the window that has the keyboard: where the dictation button types
        self.runs = {}                 # the Tasks runs the last look found: their id → taskruns.Run
        self.scan = sessionscan.Scan()
        self.clients = None            # Hyprland's windows as it last told them, by address; None: not once yet
        self.blind = False             # the last look had no answer from Hyprland, or none whole from the scan

    @property
    def known(self):
        """Whether an empty list means no sessions, not that none could be read yet"""
        return self.scan.known and (self.clients is not None or not shutil.which("hyprctl"))

    def look(self):
        # The bar's last scan while it is a few seconds old (topbar/scripts/cached, #3999), else a scan of its own
        found = self.scan.read(SESSIONS)
        got = _run_json(["hyprctl", "-j", "clients"], None)
        # No answer from Hyprland (gone at logout or shutdown, or too busy) or from the scan: the sessions are unseen,
        # not ended. The page keeps them as they were, and the Hub's snapshot (snapshot.py) the look before
        answered = isinstance(got, list)
        self.blind = not (answered and self.scan.whole)
        if answered:
            self.clients = {c.get("address"): c for c in got}
        clients = self.clients or {}
        win = _run_json(["hyprctl", "-j", "activewindow"], {})
        active = win.get("address", "") if isinstance(win, dict) else ""
        out, seen, listed, runs = [], {}, {}, {}
        for f in found:
            addr = f.get("address", "")
            run = taskruns.run_of(f)
            if run:
                # a Tasks run: its state and what it asks from Tasks' row, its name the task's number and title
                addr = taskruns.PREFIX + run.sid
                runs[addr] = run
                state, topic, project, perm, question = taskruns.tile(f)
            elif clients.get(addr):
                state, topic = _parse_title(clients[addr].get("title", ""))
                perm = _permission(addr)
                if perm:
                    state = "permission"
                question = None if perm else _question(addr)
            else:
                continue
            busy = "working" if state == "working" else "waiting"
            if self.last_state.get(addr) == "working" and busy == "waiting" and addr != active:
                self.wants.add(addr)
            if question:
                self.wants.add(addr)
            elif busy == "working" or addr == active:
                self.wants.discard(addr)
            seen[addr] = busy
            d = f.get("dir", "")
            listed[addr] = (f.get("transcript"), d, f.get("started", 0))
            out.append({
                "id": addr, "dir": d, "topic": topic,
                # a run's project is its task's list (a worktree's folder name says little)
                "project": project if run else d.rstrip("/").split("/")[-1] or "/",
                # a run: no window (no End; a tap opens it in Tasks), the task's number (0 for a PM)
                **({"run": True, "task": run.task} if run else {}),
                # a run inside a task whose own finished run the bar hides meanwhile: that task, which its tile names
                # "in #N" as the bar's chip does (runs_bar.py, #4499, #4501)
                **({"parentTask": f["parentTask"], "parentTitle": str(f.get("parentTitle") or "")}
                   if run and type(f.get("parentTask")) is int and f["parentTask"] > 0 else {}),
                # its own name (/rename; Claude Code's record, via claude-sessions), else the window title's topic
                "name": topic if run else f.get("name") or topic,
                # a project manager's: claude-sessions decides it by the name alone, as the PM space does (#3079)
                "pm": bool(f.get("pm") or (run and not run.task)),
                # its turn is over, but Claude goes on by itself once its agent or command ends (runs_bar.py, #6345)
                **({"background": str(f["background"])} if run and state == "working" and f.get("background") else {}),
                "state": state, "wants": addr in self.wants or state == "permission",
                # when its status last changed (claude-sessions): how long this turn has worked, or it has waited
                "since": f.get("since") or f.get("started", 0),
                "started": f.get("started", 0), "last": transcript.last(f.get("transcript"), d, f.get("started", 0)),
                # done as the sessions bar has it (Claude.qml): waiting, not asking or working, the last reply's last
                # line signing off with ✅
                "done": state == "waiting" and f.get("status") not in ("waiting", "busy")
                        and str(f.get("last", "")).startswith("✅"),
                # waiting for you in the terminal (AskUserQuestion: "input needed"), whose question only shows there
                # (a run's question is always Companion's to answer: none there)
                "asks": f.get("waitingFor", "") if f.get("status") == "waiting" and state != "permission"
                        and not run else "",
                **({"permission": perm} if perm else {}),
                # the question whole, with its choices, while claude-notify waits for Companion's answer
                **({"question": question} if question else {}),
            })
        self.last_state = seen
        self.listed = listed
        self.pids = {f.get("address"): f.get("pid") for f in found if f.get("address") in listed}
        self.asking = {s["id"] for s in out if s["asks"]}
        self.runs = runs
        self.active = _active(win, out) if active else {}
        self.wants &= set(seen)
        # The PMs' order among themselves is the sessions bar's: asked only when there are two to put in order
        return _ordered(out, _bar_order() if sum(s["pm"] for s in out) > 1 else [])

    def window(self, addr):
        """addr, when it is a session's window (or a Tasks run): the page sends and stops only there, never into
        another window."""
        if addr not in self.listed:
            raise ValueError("No such session (it may have ended)")
        return addr

    def active_is_session(self):
        """Whether the window that has the keyboard now is a session's: the dictation button presses Enter there."""
        win = _run_json(["hyprctl", "-j", "activewindow"], {})
        return isinstance(win, dict) and win.get("address") in self.listed

    def run(self, addr):
        """The Tasks run of that id (taskruns.Run), or None for a window's session"""
        return self.runs.get(addr)

    def log(self, addr):
        """What it said and did lately (transcript.recent; a run's whole thread), for its own view on the page."""
        if self.run(self.window(addr)):
            return taskruns.thread(self.runs[addr])
        path, d, started = self.listed.get(self.window(addr), ("", "", 0))
        return transcript.recent(path, d, started) if path or d else []

    def seen(self, addr):
        """You looked at it here: it no longer wants you."""
        self.wants.discard(addr)

    def permission(self, addr):
        # a run's asked afresh: an answer must name what it asks now, and the state is up to a look old
        run = self.run(addr)
        return taskruns.permission_of(taskruns.fresh_ask(run)) if run else _permission(addr)

    def request(self, addr):
        run = self.run(addr)
        if run:
            ask = taskruns.fresh_ask(run)
            return whole_request(taskruns.permission_of(ask), lambda req: taskruns.fields(ask, req))
        return whole_request(_permission(addr), lambda req: permission.read(STATE, addr, req))

    def answer(self, addr, decision, request):
        """decision allow, deny, or session: Allow for this session, which only a Tasks run's ask offers (#4980)"""
        if self.run(addr):
            allow = taskruns.SESSION if decision == "session" else decision == "allow"
            return taskruns.permit(self.runs[addr], allow, request)
        if decision not in ("allow", "deny"):
            raise ValueError("Answer it in its terminal")
        if not REQUEST.fullmatch(request):
            raise ValueError("Answer it in its terminal")
        tmp = os.path.join(STATE, f".{addr}.answer")
        with open(tmp, "w") as f:
            f.write(f"{decision} {request}\n")
        os.replace(tmp, os.path.join(STATE, f"{addr}.answer"))

    def question(self, addr):
        run = self.run(addr)
        return taskruns.question_of(taskruns.fresh_ask(run)) if run else _question(addr)

    def reply(self, addr, request, answers):
        """Answers its question (check_answers): the hook gives them to Claude Code as the terminal would; a run's
        go to `tasks permit`, one per question in their order."""
        if self.run(addr):
            question = self.question(addr)
            answers = check_answers(question, request, answers)
            return taskruns.permit(self.runs[addr], True, request,
                                   [answers[q["question"]] for q in question["questions"]])
        answers = check_answers(_question(addr), request, answers)
        tmp = os.path.join(STATE, f".{addr}.answer")
        with open(tmp, "w") as f:
            f.write(f"answer {request} {json.dumps(answers, ensure_ascii=False)}\n")
        os.replace(tmp, os.path.join(STATE, f"{addr}.answer"))


def _active(win, found):
    """The active window as the dictation button shows it: a session by its name and project (and Enter sends the words
    as its prompt), any other window by its class and title. Nightdrive's own apps (Tasks, Mail, Notes, Files) are all
    Quickshell windows of one class, org.quickshell, so they go by their title, which the kit's app sets to its name
    (kit/app.sh: APP_TITLE) (#4188)."""
    s = next((s for s in found if s["id"] == win.get("address")), None)
    if s:
        return {"session": s["id"], "name": s["name"] or s["project"], "detail": s["project"] if s["name"] else ""}
    cls, title = win.get("class", ""), win.get("title", "")
    if cls == QUICKSHELL_CLASS and title:
        return {"session": "", "name": title, "detail": ""}
    return {"session": "", "name": cls or "a window", "detail": title}


def _bar_order():
    """The window addresses in the sessions bar's order (Claude.qml's order over IPC: by workspace, then the window's
    place there, SessionGroups.place), or [] without the bar's Quickshell. Asked, not copied, so the two can't drift."""
    try:
        out = subprocess.run(["qs", "ipc", "call", "claude", "order"], capture_output=True, text=True, timeout=2)
        return out.stdout.split() if out.returncode == 0 else []
    except (OSError, subprocess.SubprocessError):
        return []


def _ordered(sessions, bar=()):
    """The project managers first, marked pm (the robot, never done: as the sessions bar's leads), in the bar's order
    (bar: addresses, _bar_order; else as they were started), then the rest in the order they were started, each tile
    keeping its place: sorted by what they need, they moved under your finger whenever one changed. What needs you shows
    in the tile's colour."""
    for s in sessions:
        s.setdefault("name", s.get("topic", ""))
        s.setdefault("since", s.get("started", 0))
        s["pm"] = bool(s.get("pm"))
        s["done"] = s.get("done", False) and not s["pm"]
    rank = {a: i for i, a in enumerate(bar)}
    return sorted(sessions, key=lambda s: (not s["pm"], rank.get(s["id"], len(rank)) if s["pm"] else 0,
                                           s["started"], s["id"]))


DEMO_TAKES = 3     # seconds before the demo's log has words you sent


class Demo:
    """Made-up sessions that change over time, for a machine without Hyprland (and the sandbox, a screenshot)."""
    active = {"session": "demo-mail", "name": "Thread sort order", "detail": "mail"}
    known = True

    def __init__(self):
        self.t0 = time.time()
        self.answered = {}
        self.wants = {"demo-mail"}
        self.said = {}            # session → [(when it shows in the log, words)], what you sent it

    def typed(self, addr, text):
        """Words sent into a session: in its log after DEMO_TAKES s, as Claude Code writes a prompt once it took it
        (the page shows them faded until then: web/pending.js)."""
        self.said.setdefault(self.window(addr), []).append((time.time() + DEMO_TAKES, str(text)))

    def look(self):
        now = time.time()
        k = int((now - self.t0) // 20) % 3
        perm = None if "demo-nd" in self.answered else {"tool": "Bash", "what": "nightdrive sandbox check",
                                                           "request": "demo", "allow": True}
        out = [
            {"id": "demo-nd", "project": "nightdrive", "dir": "~/dotfiles", "topic": "Companion proto",
             "state": "permission" if perm else "working", "started": now - 1500,
             "last": "Bash: nightdrive sandbox check", **({"permission": perm} if perm else {})},
            {"id": "demo-ferry", "project": "ferry", "dir": "~/Projects/ferry", "topic": "Relay port",
             "state": "waiting", "started": now - 2400, "done": True,
             "last": "Keep the old relay port as a fallback, or drop it in this release?"},
            {"id": "demo-deck", "project": "deck-player", "dir": "~/Projects/deck", "topic": "Gapless playback",
             "state": "working", "started": now - 720,
             "last": ["Bash: cargo test --workspace", "Edit: src/queue.rs", "Read: src/decoder.rs"][k]},
            {"id": "demo-web", "project": "website", "dir": "~/Projects/nightdrive-website", "topic": "Docs contents",
             "started": now - 180, "last": "Edit: data/docs.json",
             **({"state": "working"} if "demo-web" in self.answered else {"state": "permission", "permission": DEMO_EDIT})},
            {"id": "run-demo", "project": "Nightdrive", "dir": "~/dotfiles", "topic": "#3919 Companion: Tasks' runs",
             "state": "working", "started": now - 300, "last": "Edit: config/companion/lib/taskruns.py",
             "run": True, "task": 3919, "parentTask": 3900, "parentTitle": "Companion"},   # inside #3900 (#4501)
            {"id": "demo-mail", "project": "mail", "dir": "~/dotfiles", "topic": "Thread sort order",
             "state": "waiting", "started": now - 3600,
             "last": "Threads sort by the newest reply again. Tests pass, nothing committed.",
             **({} if "demo-mail" in self.answered else {"asks": "input needed", "question": DEMO_QUESTION})},
        ]
        for s in out:
            s["wants"] = s["id"] in self.wants or s["state"] == "permission"
        return _ordered(out)

    def seen(self, addr):
        self.wants.discard(addr)

    def run(self, addr):
        return None

    def active_is_session(self):
        return True

    def window(self, addr):
        if not any(s["id"] == addr for s in self.look()):
            raise ValueError("No such session (it may have ended)")
        return addr

    def log(self, addr):
        s = next(s for s in self.look() if s["id"] == self.window(addr))
        working = s["state"] == "working"
        return [{"role": "user", "kind": "text", "text": f"Let's work on {s['topic'].lower()} in {s['project']}."},
                {"role": "assistant", "kind": "text", "text": "Looking at it now."},
                *DEMO_STEPS,
                {"role": "assistant", "kind": "text", "text": "The tests pass. Logged it and left a message."},
                *DEMO_STEPS[:2],
                {"role": "assistant", "kind": "text" if not working else "tool",
                 "text": s["last"], **({"status": "running"} if working else {})},
                *({"role": "user", "kind": "text", "text": t} for at, t in self.said.get(addr, []) if at <= time.time())]

    def permission(self, addr):
        return next((s.get("permission") for s in self.look() if s["id"] == addr), None)

    def request(self, addr):
        return whole_request(self.permission(addr),
                             lambda req: permission.fields(DEMO_EDIT_INPUT) if req == DEMO_EDIT["request"] else None)

    def answer(self, addr, decision, request):
        self.answered[addr] = decision

    def question(self, addr):
        return next((s.get("question") for s in self.look() if s["id"] == addr), None)

    def reply(self, addr, request, answers):
        self.answered[addr] = check_answers(self.question(addr), request, answers)


# A run of steps as a session's view gets them (transcript.py): one failed, one you denied
DEMO_STEPS = [{"role": "assistant", "kind": "tool", "text": t, **({"status": st} if st else {})} for t, st in [
    ("Skill: run", ""), ("Bash: git status --short", ""), ("Read: src/main.rs", ""),
    ("Bash: cargo test --workspace", "error"), ("Edit: src/queue.rs", ""), ("Bash: cargo test --workspace", ""),
    ("Bash: rm -rf target", "denied"), ("Dashboard: log add", ""), ("Inbox: update", ""),
    ("SendMessage: Nightdrive Project Manager", "")]]

DEMO_EDIT_INPUT = {"file_path": "~/Projects/nightdrive-website/data/docs.json", "old_string": '  "companion": "Companion",',
                   "new_string": '  "companion": "Companion",\n  "companion-permissions": "Permission requests",',
                   "replace_all": False}
DEMO_EDIT = {"tool": "Edit", "what": DEMO_EDIT_INPUT["file_path"], "request": "demoedit", "allow": True, "review": True}

DEMO_QUESTION = {"request": "demoask", "questions": [
    # Markdown and a command written inline, which the card lifts into a block with a copy button (#4177)
    {"question": "Which order should threads sort in? **Newest reply** is how `mail sort` works now; your current "
                 "setting is in `nightdrive mail config get threads.order --json`.", "header": "Order", "multiSelect": False, "options": [
        {"label": "Newest reply", "description": "A thread moves up when someone answers in it, as in most mail apps."},
        {"label": "First message", "description": "Threads keep the place of the mail that started them."}]},
    {"question": "Where should the order be set?", "header": "Setting", "multiSelect": True, "options": [
        {"label": "Settings", "description": "Settings › Mail, for every account."},
        {"label": "Per folder", "description": "From the folder's menu, remembered for each folder."},
        {"label": "Nowhere", "description": "One order for all; no setting."}]},
]}
