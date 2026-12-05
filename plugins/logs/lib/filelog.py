"""A log file as a source of Logs (entry.py): file:PATH, where PATH may be a glob (a daily log's laravel-*.log: the
newest match is read). Laravel's files go through laravel.py; any other file is read line by line, its time from a
leading timestamp where it has one, its level guessed from its words, and indented or "#0 " lines folded into the row
above. The tail is read from the end, so a big file costs only what is shown; following is `tail -F`, which keeps up
with rotation.
"""
import datetime
import glob
import os
import re

import entry
import laravel

HEAD_BYTES = 4096           # what is read to tell Laravel's format
FIRST_CHUNK = 512 * 1024    # the first read from a file's end; doubled while too few rows came
MAX_CHUNK = 64 * 1024 * 1024
STAMP = re.compile(r"^\[?(\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d(?:[.,]\d+)?(?:Z|[+-]\d\d:?\d\d)?)\]?\s*")
SYSLOG_STAMP = re.compile(r"^([A-Z][a-z]{2} [ \d]\d \d\d:\d\d:\d\d)\s+")


def resolve(pattern):
    """A file source's path: the pattern itself, or the newest file matching it as a glob; None when there is none"""
    path = os.path.expanduser(pattern)
    if not glob.has_magic(path):
        return path if os.path.isfile(path) else None
    found = [p for p in glob.glob(path) if os.path.isfile(p)]
    return max(found, key=lambda p: (os.path.getmtime(p), p)) if found else None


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


class PlainParser:
    """Any file's lines → entries: one a line, a continuation folded in; a line with no time takes the one above's"""

    def __init__(self, source):
        self.source, self.folder, self.last_ts = source, entry.Folder(), None

    def push(self, line):
        line = line.rstrip("\r\n")
        if not line.strip():
            return []
        ts, rest = stamp(line)
        if ts is None:
            ts = self.last_ts
        else:
            self.last_ts = ts
        e = entry.make(self.source, rest if entry.CONTINUATION.match(line) is None else line, ts=ts,
                       level=entry.guess_level(rest))
        return self.folder.push(e)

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


def tail_argv(path):
    """Following from now on: tail -F (by name, so a rotated file's new one is read too)"""
    return ["tail", "-F", "-n", "0", "--", path]
