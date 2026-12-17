"""Another computer's logs over ssh, read only: ssh:HOST:journal:… and ssh:HOST:file:PATH.

  ssh:HOST                       its system journal (ssh:HOST:journal:system)
  ssh:HOST:journal:UNIT|user|system[:UNIT]   as on this computer (journal.py), there
  ssh:HOST:file:PATH             a file there: an absolute path, or one in the home ssh logs in to (no glob)

HOST is what `ssh` takes (an alias of ~/.ssh/config, user@host), never anything that starts like an option. Only
journalctl and tail run there, each word quoted, in `ssh -T` with BatchMode: no password is asked (a key or an agent
lets it in, or it fails with ssh's own line), and an unknown host key fails rather than asks, so `ssh HOST` once in a
terminal comes first. Nothing is written there.

A file is followed in one connection: `tail -n LINES` first, then a marker line, then `tail -F` (not when the first tail fails:
its error ends it). What comes before the
marker is the file's end, read as a whole (its kind told from it, the last N rows kept, as filelog.tail does here);
what comes after is followed.
"""
import re
import shlex
import uuid

import filelog
import journal

HOST = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.@%+-]*$")
SSH = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=30"]
LINES_PER_ROW = 20      # a remote file's lines read for each row asked: a trace takes many
MAX_LINES = 50000


def split(source):
    """ssh:HOST[:INNER] → (HOST, INNER: journal:… or file:PATH); ValueError for anything else"""
    if not source.startswith("ssh:"):
        raise ValueError(f"{source}: not a remote source (ssh:HOST, ssh:HOST:journal:…, ssh:HOST:file:PATH)")
    host, _, inner = source[len("ssh:"):].partition(":")
    inner = inner or "journal:system"
    if not HOST.match(host):
        raise ValueError(f"{host or source}: not a host ssh can be given")
    kind = inner.split(":", 1)[0]
    if kind not in ("journal", "file") or (kind == "file" and not path_of(inner)):
        raise ValueError(f"{source}: there, journal:UNIT, journal:user, journal:system[:UNIT] or file:PATH")
    if kind == "file" and any(c in path_of(inner) for c in "*?["):
        raise ValueError(f"{source}: a remote file is one path, not a glob")
    return host, inner


def path_of(inner):
    """file:PATH's path as tail takes it there: ~/x is x, in the home ssh logs in to"""
    path = inner[len("file:"):]
    return path[2:] if path.startswith("~/") else path


def canonical(source):
    """The id as kept and listed: ssh:HOST alone is ssh:HOST:journal:system"""
    host, inner = split(source)
    return f"ssh:{host}:{inner}"


def title_of(source):
    """In the sidebar: host · System, host · nginx.service, host · error.log"""
    host, inner = split(source)
    if inner.startswith("file:"):
        name = inner.rstrip("/").rsplit("/", 1)[-1]
    else:
        system, unit = journal.scope(inner)
        name = unit or ("System" if system else "All units")
    return f"{host} · {name}"


def mixed(source):
    """Whether its rows come from several units (each row then names its own)"""
    try:
        _, inner = split(source)
    except ValueError:
        return False
    return inner in ("journal:user", "journal:system")


def ssh(host, words):
    return SSH + ["--", host, shlex.join(words)]


def journal_argv(source, n=200, since=None, level=None, grep=None, follow=False, after=None):
    host, inner = split(source)
    return ssh(host, journal.argv(inner, n, since, level, grep, follow, after))


def lines_for(n):
    return max(200, min(MAX_LINES, n * LINES_PER_ROW))


def file_argv(source, n=200, marker=None):
    """tail of a remote file: its last lines; with a marker, then the marker and what comes (followed)"""
    host, inner = split(source)
    path = path_of(inner)
    words = ["tail", "-n", str(lines_for(n)), "--", path]
    if marker is None:
        return ssh(host, words)
    # A file that isn't there or can't be read ends it with tail's own line: tail -F would wait for it quietly, and the
    # window would say nothing has come yet (#4804)
    script = f"{shlex.join(words)} || exit; printf '%s\\n' {shlex.quote(marker)}; exec tail -n 0 -F -- {shlex.quote(path)}"
    return SSH + ["--", host, script]


def new_marker():
    return "--logs-follow-" + uuid.uuid4().hex


def file_rows(text, source, n, keep):
    """A remote file's last lines → its last N rows that keep lets through, and its kind (laravel or plain)"""
    lines = text.split("\n")
    kind = "laravel" if filelog.laravel.is_laravel("\n".join(lines[:5])) else "plain"
    rows = filelog.parse_text(text, kind, source)
    if len(lines) >= lines_for(n) and rows:
        rows = rows[1:]     # the first row may be only the end of one cut off: as filelog.tail drops it
    shown = [e for e in rows if keep(e)]
    return (shown[-n:] if n else []), kind


class FollowParser:
    """file_argv(marker=…)'s lines: before the marker gathered and given at once as the last N rows, after it each
    as it comes"""

    def __init__(self, source, n, keep, marker):
        self.source, self.n, self.keep, self.marker = source, n, keep, marker
        self.head, self.parser = [], None

    def push(self, line):
        if self.parser is not None:
            return [e for e in self.parser.push(line) if self.keep(e)]
        if line.rstrip("\r") != self.marker:
            self.head.append(line)
            return []
        rows, kind = file_rows("\n".join(self.head), self.source, self.n, self.keep)
        self.head, self.parser = [], filelog.parser(kind, self.source)
        return rows

    def flush(self):
        return [e for e in self.parser.flush() if self.keep(e)] if self.parser is not None else []

