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
FIRST_CHUNK = 512 * 1024    # the first read from a file's end; doubled while too few rows came
MAX_CHUNK = 64 * 1024 * 1024
STAMP = re.compile(r"^\[?(\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d(?:[.,]\d+)?(?:Z|[+-]\d\d:?\d\d)?)\]?\s*")
SWITCH_EVERY = 30.0         # s between looks for a glob's newer file while following
SYSLOG_STAMP = re.compile(r"^([A-Z][a-z]{2} [ \d]\d \d\d:\d\d:\d\d)\s+")


def resolve(pattern):
    """A file source's path: the pattern itself, or the newest file matching it as a glob; None when there is none"""
    path = os.path.expanduser(pattern)
    if not glob.has_magic(path):
        return path if os.path.isfile(path) else None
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


def tail(path, source, n=200, keep=lambda e: True, kind=None, since=None):
    """The last N rows of a file that keep(row) lets through, reading back from its end only as far as needed (and no
    further back than a row older than since, epoch seconds)"""
    kind = kind or kind_of(path)
    size = os.path.getsize(path)
    chunk = FIRST_CHUNK
    while True:
        start = max(0, size - chunk)
        with open(path, "rb") as f:
            f.seek(start)
            raw = f.read(size - start)
        text = raw.decode("utf-8", "replace")
        if start > 0:
            # The first line is cut, and a cut entry's first row may be only part of one: both are dropped
            text = text.split("\n", 1)[1] if "\n" in text else ""
        rows = parse_text(text, kind, source)
        if start > 0 and rows:
            rows = rows[1:]
        shown = [e for e in rows if keep(e)]
        reached = since is not None and rows and rows[0]["ts"] is not None and rows[0]["ts"] < since
        if len(shown) >= n or reached or start == 0 or chunk >= MAX_CHUNK:
            return shown[-n:] if n else []
        chunk *= 2


def tail_argv(path, from_start=False):
    """Following from now on (from_start: from its first line): tail -F (by name, so a rotated file's new one is read
    too)"""
    return ["tail", "-F", "-n", "+1" if from_start else "0", "--", path]


def follow(pattern, source, emit, path=None, stop=None, every=None, stderr=subprocess.DEVNULL):
    """Follows a file source from now on until stop is set or tail ends, each row to emit; → tail's exit code (None
    when stopped or there is no file). A glob's (a daily log's laravel-*.log) newest match is looked for again every
    EVERY seconds: tail -F keeps to the file it was given, so after midnight a new day's file would never be read
    (#4803). Once a new file matches, its tail takes over, from its first line."""
    every = SWITCH_EVERY if every is None else every
    path = path or resolve(pattern)
    from_start = False
    # Only a file that wasn't there when following began is moved on to: two files of one glob both still written
    # (access.log, error.log), or yesterday's touched again, would otherwise take turns and be read again from the
    # start, their old errors sent again
    magic = glob.has_magic(os.path.expanduser(pattern))
    seen = set(glob.glob(os.path.expanduser(pattern))) if magic else set()

    def newer():
        if not magic:
            return None
        found = [p for p in glob.glob(os.path.expanduser(pattern)) if p not in seen and os.path.isfile(p)]
        return max(found, key=lambda p: (os.path.getmtime(p), p)) if found else None
    while path and not (stop and stop.is_set()):
        proc = subprocess.Popen(tail_argv(path, from_start), stdout=subprocess.PIPE, stderr=stderr)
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
