"""What a Claude Code session did last, from its transcript: the last tool call ("Bash: npm test") or the start of its
last text, which is the question when it waits for you.

Claude Code keeps each conversation in <its config dir>/projects/<its folder, every character but letters and digits
as ->/<session id>.jsonl, one JSON object a line. claude-sessions finds a session's own by its id and account; without
that, this takes the folder's newest transcript written since the session started.
A question asked with AskUserQuestion isn't written here until it is answered: it shows only in the terminal (or on Tasks' card).
"""
import glob
import json
import os
import re
import threading
from collections import OrderedDict

CLAUDE = os.environ.get("CLAUDE_CONFIG_DIR", os.path.expanduser("~/.claude"))
TAIL = 256 * 1024     # bytes read from the end: a last message is rarely longer
SHOWN = 160           # characters of a command (one line on its tile)
SAID = 1200           # characters of a text: the tile shows the whole lines it has room for (web/sessions.js fitLines)
RECENT = 60           # things said and done the session's own view shows
RECENT_TAIL = 1024 * 1024   # bytes read for it
LONG = 6000           # characters of one text in it
# A file sent with a message, named in it (kit/ClaudePasted.js, pictures.MARK); a path is at most PATH_MAX long
MARK = re.compile(r"\[(?:Image|File): /[^\]\n]{1,4096}\]")
ASK = "AskUserQuestion"   # a question with choices: whole() shows it, and its answer, as said (#3917)
# The input key that says what a tool call does, by tool
KEYS = ("command", "file_path", "notebook_path", "url", "pattern", "query", "description", "prompt", "skill", "to")
# A tool_result that says you said no, rather than that the tool failed (Claude Code's wording, and its safety check's)
DENIED = re.compile(r"doesn't want to proceed|tool use was rejected|denied by|permission .{0,40}denied", re.I)
# A no to a question that carries the user's own words in place of choices (Tasks' permit.py, WROTE and MEANWHILE,
# #3929): their first line, then the words between blank lines, shown as the user's
THEIR_WORDS = re.compile(r"^(?:The user answered on the task's page in their own words|Written to you while you "
                         r"worked)[^\n]*\n\n(.*)\n\n[^\n]*$", re.S)
# Another session's message (Tasks' handoff.sender, #3938): the line Claude is told who wrote it and how to answer
# by, then a blank line and the message. The thread shows who in a heading of its own and the message apart from yours.
FROM = (
    ("task", re.compile(r"\[From the session of task #(?P<task>\d+)(?: (?P<title>.*?))?: answer it with tasks_message "
                        r"(?P=task)\.\]")),
    ("pm", re.compile(r"\[From (?P<project>.+?)'s project manager: answer it with tasks_pm_message .+?\.\]")),
    ("session", re.compile(r"\[From the Claude session \"(?P<name>[^\"]*)\": answer it with SendMessage to .*?\.\]")),
    ("session", re.compile(r"\[From another Claude session\.\]")),
)
# Tasks' own first prompt of a run (Tasks' prompts.DO and PLAN): the task's title and note, then the same long
# instructions every run gets. The thread shows it as a tile of its own (#5383), the title and the note's beginning,
# the whole prompt a tap away; Claude got it as it was
PROMPT = re.compile(r"(?P<verb>Do|Plan) task #(?P<task>\d+)(?: with me)?: (?P<title>[^\n]*)\n\n(?P<note>.*?)"
                    r"This is task #(?P=task) of Nightdrive Tasks \(`tasks show (?P=task)", re.S)
PROMPT_NOTE = 600     # characters of the note on the folded tile: its beginning, the rest is in the whole prompt
# What the user did since a PM's last turn (Tasks' pm_news, #4370): a line of its own before what was written, for
# Claude only, so the thread leaves it out
NEWS = re.compile(r"(?:^|\n\n)\[Since your last turn: [^\n]*\](?=\n\n|\s*$)")
# A command's own `cd somewhere &&` (or ;) before what it runs: the session's folder is on its tile already
CD = re.compile(r"^\s*cd\s+(\"[^\"]*\"|'[^']*'|\S+)\s*(&&|;)\s*")

# path → (mtime, size, result), for last(); the last KEPT transcripts asked for, not all since the server started
KEPT = 64
_cache = OrderedDict()
_recent_cache = OrderedDict()    # the same for recent()
_cache_lock = threading.Lock()   # the server's threads share them


def _short(text, limit=SHOWN):
    text = re.sub(r"\s+", " ", str(text)).strip()
    text = text.replace(os.path.expanduser("~"), "~")
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _tool(name):
    """A tool's name to read (#3218): mcp__claude_ai_Dashboard__log_add → Dashboard: log add, mcp__nightdrive__inbox_update
    → Inbox: update (Nightdrive's tools are named area_verb), mcp__easel__chart → Easel: chart; the rest as it is."""
    parts = name.split("__")
    if len(parts) < 3 or parts[0] != "mcp":
        return name
    server, tool = re.sub(r"^(claude_ai_|plugin_[^_]+_)", "", parts[1]), "__".join(parts[2:])
    if server == "nightdrive" and "_" in tool:
        server, tool = tool.split("_", 1)
    server = server.replace("_", " ").replace("-", " ").strip()
    return f"{server[:1].upper()}{server[1:]}: {tool.replace('_', ' ')}"


def _describe(item):
    if item.get("type") == "tool_use":
        inp = item.get("input") or {}
        what = next((inp[k] for k in KEYS if inp.get(k)), "")
        if item.get("name") == "Bash" and isinstance(what, str):
            what = CD.sub("", what, count=1)
        name = _tool(item.get("name") or "Tool")
        # an MCP tool's name has its own colon: what it did on goes after a dot
        return _short(f"{name}{' · ' if ': ' in name else ': '}{what}" if what else name)
    if item.get("type") == "text" and item.get("text", "").strip():
        return _short(item["text"], SAID)
    return None


def _lines(path, tail):
    """The transcript's last tail bytes as entries, oldest first (the first line, cut by the seek, left out); the
    whole file when tail is 0."""
    with open(path, "rb") as f:
        if tail:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - tail))
        lines = f.read().decode("utf-8", "replace").splitlines()
    out = []
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and not entry.get("isSidechain"):
            out.append(entry)
    return out


def _items(entry):
    content = (entry.get("message") or {}).get("content") or []
    return [{"type": "text", "text": content}] if isinstance(content, str) else \
        [c for c in content if isinstance(c, dict)]


def _from_file(path):
    for entry in reversed(_lines(path, TAIL)):
        if entry.get("type") != "assistant":
            continue
        for item in reversed(_items(entry)):
            said = _describe(item)
            if said:
                return said
    return ""


def cut(text):
    """A message of yours at most LONG characters long, but with the marks of the files sent with it, which come last
    (#6110): without them the bubble had no pictures, or a piece of a mark the cut fell inside. Cut again it stays the
    same (taskruns._cut). The marks have a limit too, as anything may be pasted"""
    if len(text) <= LONG:
        return text
    head, marks, room = text[:LONG], [], LONG
    for m in MARK.finditer(text):
        if m.end() <= LONG:
            continue
        if m.start() < LONG:
            head = text[:m.start()]
        room -= len(m[0])
        if room < 0:
            break
        marks.append(m[0])
    return "\n\n".join(([head.rstrip()] if head.strip() else []) + marks) if marks else head


def said_line(text, whole=False):
    """A text of the user's turn as its line: yours, or with "from" ({kind: task|pm|session, task, title, project,
    name}) another session's message without the line before it, which only Claude needs (#3938); Tasks' first prompt
    of a run whole, with "from" {kind: prompt, verb: Do|Plan, task, title, note} (#5383). whole: as said_lines"""
    def words(said):
        short = cut(said)
        return {"role": "user", "kind": "text", "text": short, **({"whole": said} if whole and short != said else {})}
    for kind, head in FROM:
        m = head.match(text)
        if m and (m.end() == len(text) or text[m.end():m.end() + 1] == "\n"):
            who = {k: (int(v) if k == "task" else v) for k, v in m.groupdict().items() if v}
            return dict(words(text[m.end():].strip()), **{"from": dict(who, kind=kind)})
    m = PROMPT.match(text)
    if m:
        note = m.group("note").strip()
        return dict(words(text), **{"from": {"kind": "prompt", "verb": m.group("verb"), "task": int(m.group("task")),
                                             "title": m.group("title"), "note": note[:PROMPT_NOTE]}})
    return words(text)


def said_lines(text, whole=False):
    """A text of the user's turn as its lines (said_line): Tasks joins what waited into one prompt, a blank line
    between (turn.take_queue), so your words and other sessions' messages may share it, each message from its own
    line before it on (#3993). A PM's line of what the user did (NEWS) isn't shown. With whole, a line that was cut
    has all its words too ("whole"): one on its way may be changed or sent again, and would lose its end (#6111)"""
    text = NEWS.sub("", text).strip()
    cuts = [0] + [m.start() + 2 for m in re.finditer(r"\n\n(?=\[From )", text) if _head(text, m.start() + 2)]
    parts = [text[a:b].strip() for a, b in zip(cuts, cuts[1:] + [len(text)])]
    return [said_line(p, whole) for p in parts if p]


def _head(text, at):
    """Whether another session's line begins at text[at:], on a line of its own"""
    for _, head in FROM:
        m = head.match(text, at)
        if m and (m.end() == len(text) or text[m.end():m.end() + 1] == "\n"):
            return True
    return False


def _queued(entry):
    """A prompt you gave while the session was at work (#3147): Claude Code reads it in with its next tool result and
    writes it not as a user's message but as an attachment, {"type": "attachment", "attachment": {"type":
    "queued_command", "prompt": …, "origin": {"kind": "human"}}}, where it was read in. The prompt is text, or a
    list of parts when it came with an image. Another session's message and a background task's notice come the same
    way, with another origin: not yours, so not shown. A message given on stdin to `claude -p --input-format
    stream-json` mid-turn (Tasks' runs, #4308) comes with no origin, as a prompt: yours (or another session's, which
    said_lines marks so)."""
    a = entry.get("attachment") or {}
    origin = (a.get("origin") or {}).get("kind")
    if a.get("type") != "queued_command" or (origin != "human" if "origin" in a else a.get("commandMode") != "prompt"):
        return None
    prompt = a.get("prompt")
    if isinstance(prompt, list):
        prompt = "\n".join(str(c.get("text") or "") for c in prompt if isinstance(c, dict) and c.get("type") == "text")
    text = str(prompt or "").strip()
    return text if text and not text.startswith("<") else None


def _conversation(path, tail=RECENT_TAIL, keep=RECENT, asks=False, stamps=False):
    """What the session's own view shows (web/detail.js): your prompts, also those given while it worked, Claude's
    texts whole up to LONG, and its tool calls as one line each. Tool results, thinking and Claude Code's own wrappers
    (<command-name>, <system-reminder>, which come as a user's text) are left out, but a result's outcome marks its
    call (#3218): "error" (is_error: a command's exit code other than 0, a refused edit), "denied" (you, or a safety
    check, said no), "running" (no result yet: at work, or waiting for your permission); none when it went through.
    With asks, an AskUserQuestion is Claude's text (_asked) and its answer yours (_answered), as they were said.
    A tail that holds fewer than keep of them is read again twice as long, up to the whole file: a picture read in
    the session is a line of a megabyte or so (its base64), and two of them filled the tail, leaving the PM pane only
    its last steps (#3986). With stamps each line has its entry's time (ts, as the transcript writes it), for Tasks to
    put its own lines among them (lib/added_card.py, #4481)."""
    size = os.path.getsize(path) if tail else 0
    while True:
        out = _said(_lines(path, tail), asks, stamps)
        if not tail or len(out) >= keep or tail >= size:
            return out[-keep:] if keep else out
        tail *= 2


def _said(entries, asks, stamps=False):
    """_conversation's lines from the transcript's entries, oldest first"""
    out = []
    calls = {}            # tool_use id → its line in out
    asked = {}            # an AskUserQuestion's tool_use id → its line in out, until its answer comes
    stamped, seen = 0, ""    # with stamps: the lines up to stamped have their entry's time; seen is the last entry's
    for entry in entries:
        if stamps:
            for line in out[stamped:]:
                line["ts"] = seen
            stamped, seen = len(out), entry.get("timestamp") or ""
        role = entry.get("type")
        if role == "attachment":
            text = _queued(entry)
            if text:
                out.extend(said_lines(text))
            continue
        # A compaction's summary (isCompactSummary) comes as a user's message: Claude's context, not something said
        if role not in ("user", "assistant") or entry.get("isMeta") or entry.get("isCompactSummary"):
            continue
        for item in _items(entry):
            if item.get("type") == "tool_result" and item.get("tool_use_id") in asked:
                del asked[item["tool_use_id"]]
                out.extend(_answered(entry, item))
                continue
            if asks and item.get("type") == "tool_use" and item.get("name") == ASK and role == "assistant":
                out.append({"role": role, "kind": "text", "text": _asked(item)[:LONG]})
                asked[item.get("id") or id(item)] = out[-1]
                continue
            if item.get("type") == "tool_result" and item.get("tool_use_id") in calls:
                _outcome(calls.pop(item["tool_use_id"]), item)
                continue
            text = str(item.get("text") or "").strip()
            if item.get("type") == "text" and text and not (role == "user" and text.startswith("<")):
                out.extend(said_lines(text) if role == "user" else [{"role": role, "kind": "text", "text": text[:LONG]}])
            elif item.get("type") == "tool_use" and role == "assistant":
                out.append({"role": role, "kind": "tool", "text": _describe(item), "status": "running"})
                if item.get("id"):
                    calls[item["id"]] = out[-1]
    for line in out[stamped:] if stamps else []:
        line["ts"] = seen
    waiting = {id(line) for line in calls.values()}
    for line in out:
        if line.get("status") == "running" and id(line) not in waiting:
            del line["status"]            # a call with no id to match its result by: nothing known, shown as done
    # A question still waiting is on Tasks' card with its buttons (PermitCard): not twice
    unanswered = {id(line) for line in asked.values()}
    return [line for line in out if id(line) not in unanswered]


def _asked(item):
    """An AskUserQuestion as Claude's text: each question, its header in bold, and its choices as a list"""
    parts = []
    for q in (item.get("input") or {}).get("questions") or []:
        head = f"**{q['header']}**: " if q.get("header") else ""
        choices = "".join(f"\n- {o.get('label', '')}" for o in q.get("options") or [] if isinstance(o, dict))
        parts.append(head + str(q.get("question") or "").strip() + ("\n" + choices if choices else ""))
    return "\n\n".join(parts) or ASK


def _answered(entry, result):
    """The answer to an AskUserQuestion as your text: the choice picked, or what was written (Claude Code keeps them
    in the entry's toolUseResult.answers, {question: answer}, and a note in annotations); several questions' answers
    one a line, each after its question. A question you said no to (Esc, or Deny on Tasks' card) is a denied line;
    one your own words answered (THEIR_WORDS) is them. A list of lines: those words may hold other sessions' messages."""
    if result.get("is_error"):
        said = result.get("content")
        if isinstance(said, list):
            said = "\n".join(str(c.get("text") or "") for c in said if isinstance(c, dict))
        words = THEIR_WORDS.match(str(said or ""))
        if words:             # another session's message among them is its card, as in a turn's prompt (#3993)
            return said_lines(words.group(1))
        return [{"role": "assistant", "kind": "tool", "text": "Question: not answered", "status": "denied"}]
    told = entry.get("toolUseResult") if isinstance(entry.get("toolUseResult"), dict) else {}
    answers = told.get("answers") if isinstance(told.get("answers"), dict) else {}
    notes = told.get("annotations") if isinstance(told.get("annotations"), dict) else {}
    lines = []
    for q, a in answers.items():
        note = (notes.get(q) or {}).get("notes") if isinstance(notes.get(q), dict) else ""
        said = str(a) + (f" ({note})" if note else "")
        lines.append(said if len(answers) == 1 else f"{_short(q, 80)} → {said}")
    if not lines:             # an older Claude Code: only the result's text, 'Your questions have been answered: "Q"="A"'
        said = result.get("content")
        if isinstance(said, list):
            said = " ".join(str(c.get("text") or "") for c in said if isinstance(c, dict))
        lines = re.findall(r'"=\"(.*?)\"(?:, \"|\. You can)', str(said or "")) or [str(said or "").strip()]
    return [{"role": "user", "kind": "text", "text": cut("\n".join(lines))}]


def _outcome(line, result):
    del line["status"]
    if not result.get("is_error"):
        return
    said = result.get("content")
    if isinstance(said, list):
        said = " ".join(str(c.get("text") or "") for c in said if isinstance(c, dict))
    line["status"] = "denied" if DENIED.search(str(said or "")[:300]) else "error"


def _newest(cwd, started):
    """(mtime, size, path) of the folder's newest transcript written since the session started, or None."""
    folder = os.path.join(CLAUDE, "projects", re.sub(r"[^A-Za-z0-9]", "-", cwd))
    files = []
    for p in glob.glob(os.path.join(folder, "*.jsonl")):
        try:
            st = os.stat(p)
        except OSError:
            continue
        if st.st_mtime >= started - 5:
            files.append((st.st_mtime, st.st_size, p))
    return max(files) if files else None


def _find(path, cwd, started):
    """(mtime, size, path): the session's own transcript when claude-sessions found it, else the folder's newest (an
    older claude-sessions, or a Claude Code without a session record: two sessions in one folder then show one)."""
    if path:
        try:
            st = os.stat(path)
            return st.st_mtime, st.st_size, path
        except OSError:
            pass
    return _newest(cwd, started)


def _cached(cache, where, read, empty):
    found = _find(*where)
    if not found:
        return empty
    mtime, size, path = found
    with _cache_lock:
        hit = cache.get(path)
        if hit and hit[:2] == (mtime, size):
            cache.move_to_end(path)
            return hit[2]
    try:
        result = read(path)
    except OSError:
        result = empty
    with _cache_lock:
        cache[path] = (mtime, size, result)
        cache.move_to_end(path)
        while len(cache) > KEPT:
            cache.popitem(last=False)
    return result


def last(path, cwd, started):
    return _cached(_cache, (path, cwd, started), _from_file, "")


def recent(path, cwd, started):
    """The last RECENT things said and done in the session, oldest first."""
    return _cached(_recent_cache, (path, cwd, started), _conversation, [])


def asking(path, stamps=False):
    """recent(), with the questions and their answers as said (whole's): the PM pane's thread, whose answer to a
    question would otherwise never show, and which the window's outbox waited for faint for ever (#3896). Not the
    whole transcript: a PM's session is long, and the pane reads it every few seconds."""
    try:
        return _conversation(path, asks=True, stamps=stamps)
    except OSError:
        return []


def whole(path, stamps=False):
    """Everything said and done in the session, oldest first, its questions and their answers as said: a task's
    thread in Tasks (#3917). Read from the whole transcript, as a turn's long requests can fill recent()'s tail."""
    try:
        return _conversation(path, 0, 0, True, stamps)
    except OSError:
        return []
