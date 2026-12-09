"""Logs' entries, the same shape from every source (journal.py, laravel.py, filelog.py, signals_src.py):

  {"time": ISO 8601 local with offset | null, "ts": epoch seconds | null, "level": one of LEVELS,
   "source": the source's id, "unit": a journal unit | null, "topic": a signal's topic | null,
   "message": one line, "trace": the folded lines under it (a stack trace) | null, "data": {…}}

Also what every source shares: levels, folding a trace into its error's row, the filters, --since, the text form and
the follow loop with its idle flush.
"""
import datetime
import re
import select

LEVELS = ("debug", "info", "notice", "warning", "error", "critical")
RANK = {name: i for i, name in enumerate(LEVELS)}
ALIASES = {"warn": "warning", "err": "error", "fatal": "critical", "crit": "critical", "alert": "critical",
           "emergency": "critical", "emerg": "critical", "panic": "critical", "trace": "debug",
           "information": "info", "note": "notice"}

# A line that belongs to the row above it: an indented line (Python's frames, Java's "at"), PHP's "#0 …" frames,
# Laravel's markers, and the "} that closes Laravel's context
CONTINUATION = re.compile(r'^(\s+\S|#\d+ |\[stacktrace\]|\[previous exception\]|Stack trace:|Caused by|\{main\}|"\}\s*$)')
PY_TRACEBACK = "Traceback (most recent call last):"

# Upper-case level words, as loggers write them; Error/Exception in a word's case only when they start a message part
LEVEL_WORD = re.compile(r'\b(CRITICAL|FATAL|EMERGENCY|ALERT|PANIC|ERROR|ERR|WARNING|WARN|NOTICE|INFO|DEBUG|TRACE)\b')
# A level in brackets in any case, as MariaDB's [Note] [Warning] [ERROR] and many servers write it
BRACKET_LEVEL = re.compile(r'\[(note|notice|info|warn|warning|error|err|crit|critical|fatal|alert|emerg|debug)\]', re.I)
ERROR_WORD = re.compile(r'(^|[\s:\]])(\w*Error|\w*Exception|Traceback)\b')
# A program's colours (\x1b[31mERROR\x1b[0m, as containers often write): taken out before a level is guessed, as "m"
# and "E" would make one word of it and \b wouldn't match (#4803)
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
FLUSH_IDLE = 0.3   # s without a new line before a pending row (its trace may go on) is let out while following


def level_name(word):
    """A level word in any case → one of LEVELS, or None"""
    w = (word or "").strip().lower()
    w = ALIASES.get(w, w)
    return w if w in RANK else None


def guess_level(text):
    """The level of a plain log line from its words; info when it names none"""
    head = ANSI.sub("", text[:300])
    m = BRACKET_LEVEL.search(head) or LEVEL_WORD.search(head)
    if m:
        return level_name(m.group(1))
    if ERROR_WORD.search(head):
        return "error"
    return "info"


def iso(ts):
    return None if ts is None else datetime.datetime.fromtimestamp(ts).astimezone().isoformat(timespec="milliseconds")


def make(source, message, ts=None, level="info", unit=None, topic=None, trace=None, data=None):
    return {"time": iso(ts), "ts": ts, "level": level if level in RANK else "info", "source": source,
            "unit": unit, "topic": topic, "message": message, "trace": trace or None, "data": data or {}}


TRACE_HEAD = 2000     # a trace's first lines kept: a JSON or SQL dump indented under its line may run to many thousands
TRACE_TAIL = 500      # and its last ones (a Python traceback's end names the error), the middle left out


class Trace:
    """A held row's trace lines, gathered in a list and joined once (#4804): joining at every line copied the whole
    trace again each time, so a long indented part took seconds. Past TRACE_HEAD lines only the last TRACE_TAIL are
    kept, and the count of those left out."""

    def __init__(self, first=None):
        self.head = [] if first is None else first.split("\n")
        self.tail, self.cut = [], 0

    def add(self, line):
        if len(self.head) < TRACE_HEAD:
            self.head.append(line)
            return
        self.tail.append(line)
        if len(self.tail) > 2 * TRACE_TAIL:   # trimmed now and then, not at every line
            self.cut += len(self.tail) - TRACE_TAIL
            del self.tail[:-TRACE_TAIL]

    def text(self):
        if len(self.tail) > TRACE_TAIL:
            self.cut += len(self.tail) - TRACE_TAIL
            del self.tail[:-TRACE_TAIL]
        gap = [f"… {self.cut} lines left out"] if self.cut else []
        return "\n".join(self.head + gap + self.tail) or None


class Folder:
    """Folds trace lines into the row they belong to. push(entry) → the rows finished by it; flush() → the one held.
    A row is held until the next one shows it has no more lines (or flush, after FLUSH_IDLE while following).
    key(entry): rows fold only into a row with the same key (a journal's unit and process)."""

    def __init__(self, key=lambda e: None):
        self.key, self.held, self.in_traceback, self.trace = key, None, False, None

    def push(self, entry):
        held, msg = self.held, entry["message"]
        if held and self.key(held) == self.key(entry):
            if self.in_traceback:
                # Python's traceback ends with the error itself, unindented: the row's message when the traceback
                # began the row, else (logging.exception's line above it) only its last trace line
                self.add_trace(msg)
                if not CONTINUATION.match(msg):
                    if held["message"].startswith(PY_TRACEBACK):
                        held["message"] = msg.strip()
                    held["level"], self.in_traceback = "error", False
                return []
            # A traceback goes under the line above only when that one is a warning or worse (logging.exception's
            # "ERROR …"); under an info line it is a row of its own
            if CONTINUATION.match(msg) or (msg.startswith(PY_TRACEBACK) and RANK[held["level"]] >= RANK["warning"]):
                self.add_trace(msg)
                self.in_traceback = msg.startswith(PY_TRACEBACK)
                return []
        if held and self.in_traceback:
            # Another unit's line in the middle of a traceback (the journal interleaves them): it passes on its own,
            # and the traceback keeps gathering its lines (so it comes out after it, sorted back by time by the reader)
            return [entry]
        out = self.flush()
        if msg.startswith(PY_TRACEBACK):
            entry["trace"], entry["level"], self.in_traceback = msg, "error", True
        self.held = entry
        return out

    def add_trace(self, line):
        if self.trace is None:
            self.trace = Trace(self.held["trace"])
        self.trace.add(line)

    def flush(self):
        if self.held and self.trace is not None:
            self.held["trace"] = self.trace.text()
        out, self.held, self.in_traceback, self.trace = ([self.held] if self.held else []), None, False, None
        return out


def parse_since(text, now=None):
    """--since: 30s, 10m, 2h, 3d, today, yesterday, HH:MM (today), or an ISO date and time → epoch seconds"""
    now = datetime.datetime.now().astimezone() if now is None else now
    t = text.strip().lower()
    m = re.fullmatch(r"(\d+)\s*([smhd])", t)
    if m:
        return now.timestamp() - int(m.group(1)) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[m.group(2)]
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if t in ("today", "yesterday"):
        return (midnight - datetime.timedelta(days=t == "yesterday")).timestamp()
    if re.fullmatch(r"\d\d?:\d\d(:\d\d)?", t):
        parts = [int(p) for p in t.split(":")] + [0]
        return midnight.replace(hour=parts[0], minute=parts[1], second=parts[2]).timestamp()
    return to_epoch(text.strip())


def to_epoch(text):
    """An ISO 8601 date and time (with or without an offset: without, local) → epoch seconds; ValueError if it isn't"""
    d = datetime.datetime.fromisoformat(text.replace(",", "."))
    return (d if d.tzinfo else d.astimezone()).timestamp()


def matches(entry, level=None, grep=None, since=None):
    """The filters: at least LEVEL, GREP in the row (case-insensitive: message, trace, unit, topic), since (epoch);
    a row with no time passes since only when no since is asked"""
    if level and RANK[entry["level"]] < RANK[level]:
        return False
    if since is not None and (entry["ts"] is None or entry["ts"] < since):
        return False
    if grep:
        hay = " ".join(x for x in (entry["message"], entry["trace"], entry["unit"], entry["topic"]) if x)
        return grep.lower() in hay.lower()
    return True


def human(entry):
    """The text form: time, level, unit or topic, message, and the trace indented under it"""
    when = entry["time"][11:23] if entry["time"] else "--:--:--.---"
    who = entry["unit"] or entry["topic"]
    line = f"{when} {entry['level'][:4].upper():4} {who + ': ' if who else ''}{entry['message']}"
    if entry["trace"]:
        line += "".join("\n    " + t for t in entry["trace"].split("\n"))
    return line


def follow(stream, parser, emit, idle=FLUSH_IDLE):
    """Feeds a process's output (a binary stream) to parser (push(line) → rows, flush() → rows) line by line, and each
    row to emit. A row held for its trace is let out after IDLE seconds with nothing new, so the last one shows."""
    buf = b""
    fd = stream.fileno()
    # Woken by the timeout only while a row may be held (lines pushed since the last flush): a quiet log otherwise
    # sleeps until its next line, rather than every IDLE seconds for each source the alerts follow (#4805)
    held = False
    while True:
        ready, _, _ = select.select([fd], [], [], idle if held else None)
        if not ready:
            held = False
            for e in parser.flush():
                emit(e)
            continue
        chunk = stream.read1(65536) if hasattr(stream, "read1") else stream.read(65536)
        if not chunk:
            break
        buf += chunk
        *lines, buf = buf.split(b"\n")
        for raw in lines:
            held = True
            for e in parser.push(raw.decode("utf-8", "replace")):
                emit(e)
    for e in parser.flush():
        emit(e)
