"""A log file as a source of Logs (entry.py): file:PATH, where PATH may be a glob (a daily log's laravel-*.log: the
newest match is read). Laravel's files go through laravel.py; any other file is read line by line, its time from a
leading timestamp where it has one, its level guessed from its words (a web server's or PHP's line is read whole by
weblog.py), and indented or "#0 " lines folded into the row above. The tail is read from the end, so a big file costs only what is shown; following is `tail -F`, which keeps up
with rotation.
"""
import datetime
import glob
import os
import re
import subprocess
import threading

import entry
import laravel
import weblog

HEAD_BYTES = 4096           # what is read to tell Laravel's format
FIRST_CHUNK = 512 * 1024    # the first read from a file's end; each piece before it twice as long, up to MAX_PIECE
MAX_PIECE = 8 * 1024 * 1024
MAX_BACK = 64 * 1024 * 1024  # how far back from the end a file is read at most
MAX_CARRY = 8 * 1024 * 1024  # characters carried to the piece before while no row in them has a time of its own
STAMP = re.compile(r"^\[?(\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d(?:[.,]\d+)?(?:Z|[+-]\d\d:?\d\d)?)\]?\s*")
SWITCH_EVERY = 30.0         # s between looks for a glob's newer file while following
SYSLOG_STAMP = re.compile(r"^([A-Z][a-z]{2} [ \d]\d \d\d:\d\d:\d\d)\s+")


def is_glob(path):
    """Whether an expanded path is read as a glob: it has * ? [ and isn't a file as written (~/Projects/[x]/a.log is
    one, as glob would read [x] as a set, #4804)"""
    return glob.has_magic(path) and not os.path.isfile(path)


def resolve(pattern):
    """A file source's path: the pattern itself, or the newest file matching it as a glob; None when there is none"""
    path = os.path.expanduser(pattern)
    # A path that is there is a file, though it has [ ] in it (~/Projects/[x]/…), as glob would read them as a set
    if os.path.isfile(path):
        return path
    if not glob.has_magic(path):
        return None
    found = [p for p in glob.glob(path) if os.path.isfile(p)]
    return max(found, key=lambda p: (os.path.getmtime(p), p)) if found else None


def denied_hint(pattern):
    """Why a file can't be read when only root may (Fedora's /var/log/httpd), and the one-time way in; else None"""
    path = os.path.expanduser(pattern)
    folder = os.path.dirname(path)
    if os.path.isdir(folder) and not os.access(folder, os.R_OK | os.X_OK):
        where = folder
    elif os.path.isfile(path) and not os.access(path, os.R_OK):
        where = path
    else:
        return None
    acl = f"sudo setfacl -R -m u:$USER:rX {where}"
    if where == folder:
        acl += f" && sudo setfacl -d -m u:$USER:rX {where}"
    return (f"{path}: only root may read it. To read it here, once: {acl} "
            "(or its service's journal, in Web)")


def kind_of(path):
    """laravel or plain, from the file's first lines"""
    try:
        with open(path, "rb") as f:
            head = f.read(HEAD_BYTES).decode("utf-8", "replace")
    except OSError:
        return "plain"
    return "laravel" if laravel.is_laravel(head) else "plain"


def stamp(line, year=None):
    """(epoch seconds or None, the line without its leading timestamp)"""
    m = STAMP.match(line)
    if m:
        try:
            return entry.to_epoch(m.group(1).replace(" ", "T", 1)), line[m.end():]
        except ValueError:
            pass
    m = SYSLOG_STAMP.match(line)
    if m:
        year = year or datetime.date.today().year
        try:
            d = datetime.datetime.strptime(f"{year} {m.group(1)}", "%Y %b %d %H:%M:%S")
            return d.astimezone().timestamp(), line[m.end():]
        except ValueError:
            pass
    return None, line


def read_line(line):
    """A plain line → (ts or None, level, message, data, cont): a web server's format whole (weblog.py), else a leading
    timestamp taken off and the level guessed from the words; a program's colours taken out first, as they would hide
    the format, the time and the level word"""
    line = entry.ANSI.sub("", line)
    w = weblog.parse(line)
    if w:
        return w
    ts, rest = stamp(line)
    return ts, entry.guess_level(rest), rest, {}, False


class PlainParser:
    """Any file's lines → entries: one a line, a continuation folded in; a line with no time takes the one above's"""

    def __init__(self, source):
        self.source, self.folder, self.last_ts = source, entry.Folder(), None

    def push(self, line):
        line = line.rstrip("\r\n")
        if not line.strip():
            return []
        if entry.CONTINUATION.match(line):
            return self.folder.push(entry.make(self.source, line, ts=self.last_ts))
        ts, level, message, data, cont = read_line(line)
        if ts is None:
            ts = self.last_ts
        else:
            self.last_ts = ts
        if cont:
            message = "    " + message      # indented: entry.Folder folds it into the row above
        return self.folder.push(entry.make(self.source, message, ts=ts, level=level, data=data))

    def flush(self):
        return self.folder.flush()


def parser(kind, source):
    return laravel.Parser(source) if kind == "laravel" else PlainParser(source)


def parse_text(text, kind, source):
    p = parser(kind, source)
    out = []
    for line in text.split("\n"):
        out += p.push(line)
    return out + p.flush()


def line_end(path, back=65536):
    """Where the file's last whole line ends, in bytes: what tail() reads and following goes on from (#4805). A line
    still being written is left to the follower, which then reads it whole"""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        f.seek(max(0, size - back))
        piece = f.read(size - max(0, size - back))
    cut = piece.rfind(b"\n")
    if cut < 0:
        return size     # no line ends in it: read as it is
    return size - len(piece) + cut + 1


def tail(path, source, n=200, keep=lambda e: True, kind=None, since=None, end=None):
    """The last N rows of a file that keep(row) lets through, reading back from its end only as far as needed (and no
    further back than a row older than since, epoch seconds, or MAX_BACK)

    Read back a piece at a time, each parsed once (#4804): reading the whole end again at every doubling, and keeping
    every row, made a filter that matched nothing in a 68 MB log take 9 s and 900 MB. Only the rows that pass are kept.
    A piece's first line is cut, and its first row may be only the end of one: their lines are carried to the piece
    before it and parsed again with it."""
    kind = kind or kind_of(path)
    size = os.path.getsize(path)
    end = size if end is None else min(end, size)
    chunk, read = FIRST_CHUNK, 0
    carry = []          # the lines of the earliest row read so far, which the piece before may still add to
    pieces, count = [], 0
    with open(path, "rb") as f:
        while end > 0:
            start = max(0, end - chunk)
            f.seek(start)
            lines = f.read(end - start).split(b"\n")
            read += end - start
            if start > 0 and len(lines) == 1:
                if read >= MAX_BACK:
                    break       # one line longer than MAX_BACK: nothing further back is read
                chunk *= 2      # no line ends in it: a longer piece, from the same end
                continue
            if start > 0:
                end = start + len(lines[0])     # the cut line, read whole with the piece before
                lines = lines[1:]
            text = [b.decode("utf-8", "replace") for b in lines] + carry
            room = sum(map(len, carry)) < MAX_CARRY
            shown, carry, oldest = parse_piece(text, kind, source, keep, whole=start == 0, carry_all=room)
            pieces.append(shown)
            count += len(shown)
            reached = since is not None and oldest is not None and oldest < since
            if count >= n or reached or start == 0 or read >= MAX_BACK:
                break
            chunk = min(chunk * 2, MAX_PIECE)
    rows = [e for piece in reversed(pieces) for e in piece]
    return rows[-n:] if n else []


def parse_piece(lines, kind, source, keep, whole, carry_all=True):
    """A piece's lines → (the rows that keep lets through, the lines carried to the piece before, the time of its first
    whole row). Unless whole (the file's start), the first row may be cut, and the rows after it with no time of their
    own took theirs from it (and may fold into it, a traceback's last line): they are carried too, up to the first row
    with a time. When none has one, the whole piece is carried while carry_all, else its rows are given as they are
    (a file with no times at all: what is carried is parsed again, so it is kept under MAX_CARRY)."""
    p = parser(kind, source)
    shown, pending, start, first = [], [], 0, None    # pending: (where a row began, it or None) before one with a time
    for i in range(len(lines) + 1):
        out = p.push(lines[i]) if i < len(lines) else p.flush()
        for e in out:
            begun, start = start, i     # a row is given by the push of the line after its last
            if first is None and not whole:
                if begun == 0:
                    continue            # the first row: maybe cut
                if e["ts"] is None:
                    pending.append((begun, e if keep(e) else None))
                    continue
            if first is None:
                first = (begun, e["ts"])
            if keep(e):
                shown.append(e)
    if whole:
        return [e for _, e in pending if e] + shown, [], first and first[1]
    if first is None:
        if not pending or carry_all:
            return [], lines, None      # nothing settled here: carried whole
        return [e for _, e in pending if e], lines[:pending[0][0]], None
    return shown, lines[:first[0]], first[1]


def tail_argv(path, from_start=False, offset=None):
    """Following from now on (from_start: from its first line; offset: from that byte, where the rows shown ended, so
    a line written between reading them and tail starting isn't lost, #4805): tail -F (by name, so a rotated file's
    new one is read too)"""
    if offset is not None and not from_start:
        return ["tail", "-F", "-c", f"+{offset + 1}", "--", path]
    return ["tail", "-F", "-n", "+1" if from_start else "0", "--", path]


def follow(pattern, source, emit, path=None, stop=None, every=None, stderr=subprocess.DEVNULL, offset=None):
    """Follows a file source from now on until stop is set or tail ends, each row to emit; → tail's exit code (None
    when stopped or there is no file). A glob's (a daily log's laravel-*.log) newest match is looked for again every
    EVERY seconds: tail -F keeps to the file it was given, so after midnight a new day's file would never be read
    (#4803). Once a new file matches, its tail takes over, from its first line. offset: the first file from that byte
    (tail_argv)."""
    every = SWITCH_EVERY if every is None else every
    path = path or resolve(pattern)
    from_start = False
    # Only a file that wasn't there when following began is moved on to: two files of one glob both still written
    # (access.log, error.log), or yesterday's touched again, would otherwise take turns and be read again from the
    # start, their old errors sent again
    magic = is_glob(os.path.expanduser(pattern))
    seen = set(glob.glob(os.path.expanduser(pattern))) if magic else set()

    def newer():
        if not magic:
            return None
        found = [p for p in glob.glob(os.path.expanduser(pattern)) if p not in seen and os.path.isfile(p)]
        return max(found, key=lambda p: (os.path.getmtime(p), p)) if found else None
    while path and not (stop and stop.is_set()):
        proc = subprocess.Popen(tail_argv(path, from_start, offset), stdout=subprocess.PIPE, stderr=stderr)
        moved, ended = [], threading.Event()

        def watch(path=path, proc=proc, moved=moved, ended=ended):
            while not ended.wait(every):
                new = None if (stop and stop.is_set()) else newer()
                if (stop and stop.is_set()) or new:
                    moved.append(new)
                    proc.terminate()
                    return
        threading.Thread(target=watch, daemon=True).start()
        try:
            entry.follow(proc.stdout, parser(kind_of(path), source), emit)
        finally:
            ended.set()
            proc.terminate()
            code = proc.wait()
        if not moved or not moved[0]:
            return None if moved or (stop and stop.is_set()) else code
        path, from_start = moved[0], True
        seen.add(path)
    return None
