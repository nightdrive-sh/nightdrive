"""`logs sources|show|add|remove` (bin/logs, README.md): Logs' sources (sources.py) and their entries (entry.py).

  sources [--json]                    every source: {sources: [{id, title, group, kind, …}]}
  show SOURCE [-n N] [--since WHEN] [--level LEVEL] [--grep TEXT] [-f] [--json]
                                      the last N entries (200); -f then follows. --json: {source, entries: […]}, or
                                      with -f one entry a line
  add PATH|GLOB|ssh:HOST[:SOURCE], remove …
                                      a log file of your own, or another computer's log, among the sources
                                      (logs.json)

A failure (journalctl or a container's engine refusing, ssh not getting in) ends with its last line on stderr and
exit 1, following too: the window shows that line.
"""
import argparse
import ctypes
import json
import os
import signal
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import containers   # noqa: E402
import entry        # noqa: E402
import filelog      # noqa: E402
import journal      # noqa: E402
import remote       # noqa: E402
import signals_src  # noqa: E402
import sources      # noqa: E402


def fail(msg, code=1):
    print(f"logs: {msg}", file=sys.stderr)
    sys.exit(code)


def printer(as_json):
    def emit(e):
        print(json.dumps(e, ensure_ascii=False) if as_json else entry.human(e), flush=True)
    return emit


def last_line(text, argv, code=None):
    lines = (text.decode("utf-8", "replace") if isinstance(text, bytes) else text or "").strip().splitlines()
    return lines[-1] if lines else f"{argv[0]} " + ("failed" if code is None else f"ended ({code})")


def run_lines(argv, parser, merge=False):
    """A command's whole output through a parser → its entries (journalctl, signals recent; merge: its stderr too,
    as a container writes its log to both)"""
    try:
        r = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT if merge else subprocess.PIPE,
                           timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        fail(f"{argv[0]}: {e}")
    # journalctl -g that matches nothing ends with 1 and says nothing: no rows, not a failure (#4804)
    if r.returncode and not r.stdout and (merge or (r.stderr or b"").strip()):
        fail(last_line(r.stderr, argv))
    out = []
    for line in r.stdout.decode("utf-8", "replace").split("\n"):
        out += parser.push(line)
    return out + parser.flush()


def follow(argv, parser, emit, merge=False):
    """Follows a command's output (journalctl -f, tail -F, signals watch, ENGINE logs -f) until it ends or we are
    stopped. Its stderr is kept aside (merge: read as its output, a container's), and when it ends by itself with an
    error, its last line is ours."""
    err = tempfile.TemporaryFile()
    try:
        proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT if merge else err)
    except OSError as e:
        fail(f"{argv[0]}: {e}")
    try:
        entry.follow(proc.stdout, parser, emit)
    except (KeyboardInterrupt, BrokenPipeError):
        proc.terminate()
        return
    code = proc.wait()
    if code:
        err.seek(0)
        fail(last_line(err.read(), argv, code))


def show(a):
    try:
        kind = sources.kind_of(a.source)
    except ValueError as e:
        fail(str(e), 2)
    try:
        since = entry.parse_since(a.since) if a.since else None
    except ValueError:
        fail(f"--since {a.since}: 10m, 2h, 3d, today, yesterday, 14:00 or an ISO time", 2)
    level = entry.level_name(a.level) if a.level else None
    if a.level and not level:
        fail(f"--level: one of {', '.join(entry.LEVELS)}", 2)
    keep = lambda e: entry.matches(e, level, a.grep, since)   # noqa: E731
    emit, follow_with = printer(a.json and a.follow), None

    if kind == "journal":
        rows, follow_with = journal_rows(a, keep, lambda n, follow, after: journal.argv(
            a.source, n, since, level, a.grep, follow, after))
    elif kind == "file":
        path = filelog.resolve(a.source[len("file:"):])
        if not path:
            fail(filelog.denied_hint(a.source[len("file:"):]) or f"{a.source}: no such file")
        if not os.access(path, os.R_OK):    # only root may read it, in a folder we may read (#4804)
            fail(filelog.denied_hint(path) or f"{path}: can't be read")
        file_kind = filelog.kind_of(path)
        try:
            # Read up to a byte, and followed from it: nothing written meanwhile falls between (#4805)
            end = filelog.line_end(path)
            rows = filelog.tail(path, a.source, a.n, keep, file_kind, since, end=end)
        except OSError as e:
            fail(f"{path}: {e.strerror or e}")
        follow_with = lambda: follow_file(a.source, path, keep, emit, end)   # noqa: E731
    elif kind in containers.ENGINES:
        rows, follow_with = container_rows(a, since)
    elif kind == "ssh":
        rows, follow_with = remote_rows(a, since, level, keep)
    else:
        r = subprocess.run(signals_src.recent_argv(a.source, max(a.n, 1000) if (a.grep or a.level or since) else a.n),
                           capture_output=True, text=True, timeout=30)
        rows = signals_src.from_recent(r.stdout, a.source)
        if r.returncode and not rows:
            fail((r.stderr.strip() or "the signal bus didn't answer").splitlines()[-1])
        seen = [e["data"].get("id") for e in rows if e["data"].get("id")]
        # The watch asks for as many again on its own connection: what came after this read is in them (#4805)
        n = max(a.n, 1000) if (a.grep or a.level or since) else a.n
        follow_with = (signals_src.watch_argv(a.source, max(n, 1)), signals_src.Parser(a.source, seen))

    rows = [e for e in rows if keep(e)][-a.n:] if a.n else []
    if a.json and not a.follow:
        print(json.dumps({"source": a.source, "entries": rows}, ensure_ascii=False, indent=2))
        return
    for e in rows:
        emit(e)
    if a.follow and callable(follow_with):
        follow_with()
    elif a.follow:
        argv, parser, *merge = follow_with
        follow(argv, Filtered(parser, keep), emit, *merge)


def follow_file(source, path, keep, emit, offset=None):
    """A file followed as follow() follows a command, moving on to a glob's newer file (filelog.follow), from offset"""
    err = tempfile.TemporaryFile()
    try:
        code = filelog.follow(source[len("file:"):], source, lambda e: keep(e) and emit(e), path=path, stderr=err,
                              offset=offset)
    except OSError as e:
        fail(f"tail: {e}")
    except (KeyboardInterrupt, BrokenPipeError):
        return
    if code:
        err.seek(0)
        fail(last_line(err.read(), ["tail"], code))


def journal_rows(a, keep, make_argv):
    """A journal's last N rows that pass, here or over ssh (make_argv(n, follow, after) → journalctl's command), and
    how it is followed. Where journalctl filters itself (matches() again only for rows folded together), one
    journalctl -f gives the last N and what comes after, with no gap. A level it can't filter (journal.cuts: a
    traceback at info) is read without it, again with more lines until N rows pass, and followed after the last
    line's cursor."""
    filtered = journal.cuts(entry.level_name(a.level) if a.level else None)
    if a.follow and not filtered:
        return [], (make_argv(a.n, True, None), journal.Parser(a.source))
    want = journal.read_more(a.n, filtered)
    while True:
        counted = journal.Counted(journal.Parser(a.source))
        rows = run_lines(make_argv(want, False, None), counted)
        rows.sort(key=lambda e: e["ts"] or 0)   # a traceback held while other units' lines passed
        if not filtered or counted.lines < want or want >= journal.MAX_LINES or \
                sum(1 for e in rows if keep(e)) >= a.n:
            break
        want = min(want * journal.MORE, journal.MAX_LINES)
    return rows, ((make_argv(0, True, counted.cursor()), journal.Parser(a.source)) if a.follow else None)


def remote_rows(a, since, level, keep):
    """Another computer's journal or file over ssh: journalctl there as here (-f gives the last N and what comes), a
    file's end read whole and its kind told from it (remote.py)"""
    _, inner = remote.split(a.source)
    if inner.startswith("journal:"):
        return journal_rows(a, keep, lambda n, follow, after: remote.journal_argv(
            a.source, n, since, level, a.grep, follow, after))
    if a.follow:
        marker = remote.new_marker()
        return [], (remote.file_argv(a.source, a.n, marker), remote.FollowParser(a.source, a.n, keep, marker))
    try:
        r = subprocess.run(remote.file_argv(a.source, a.n), capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        fail(f"ssh: {e}")
    if r.returncode:
        fail(last_line(r.stderr, ["ssh"]))
    return remote.file_rows(r.stdout.decode("utf-8", "replace"), a.source, a.n, keep)[0], None


def container_rows(a, since):
    """A container's last rows, or with -f nothing yet: one `logs --tail N --follow` gives them and what comes after,
    with no gap between. A filter reads further back, as it lets fewer through."""
    try:
        r = subprocess.run(containers.exists_argv(a.source), capture_output=True, text=True, timeout=30)
    except ValueError as e:
        fail(str(e), 2)
    except (OSError, subprocess.TimeoutExpired) as e:
        fail(f"{a.source.split(':')[0]}: {e}")
    if r.returncode:
        fail(last_line(r.stderr, [a.source.split(":")[0]]))
    n = a.n if not (a.level or a.grep) else max(a.n * 10, 2000)
    if a.follow:
        return [], (containers.argv(a.source, n, since, follow=True), containers.Parser(a.source), True)
    rows = run_lines(containers.argv(a.source, n, since), containers.Parser(a.source), merge=True)
    return sorted(rows, key=lambda e: e["ts"] or 0), None


class Filtered:
    """A parser whose rows pass the filters"""

    def __init__(self, parser, keep):
        self.parser, self.keep = parser, keep

    def push(self, line):
        return [e for e in self.parser.push(line) if self.keep(e)]

    def flush(self):
        return [e for e in self.parser.flush() if self.keep(e)]


def list_sources(a):
    rows = sources.listing(journal.units(), containers=containers.container_sources())
    alerts = set(sources.load("alerts"))
    for r in rows:
        if r["id"] in alerts:
            r["alert"] = True      # its errors send log.error (alert.py)
    if a.json:
        print(json.dumps({"sources": rows}, ensure_ascii=False, indent=2))
        return
    group = None
    for r in rows:
        if r["group"] != group:
            group = r["group"]
            print(f"{group}:")
        print(f"  {r['id']}" + (f"  ({r['title']})" if r["title"] not in r["id"] else ""))


def add(a):
    try:
        kept, new = sources.add(a.path)
    except ValueError as e:
        fail(str(e))
    print(f"Added: {kept}" if new else f"Already there: {kept}")


def remove(a):
    try:
        gone = sources.remove(a.path)
    except ValueError as e:
        fail(str(e))
    if not gone:
        fail(f"{a.path}: not among the files or computers you added (logs sources lists them)")
    print(f"Removed: {a.path}")


def end_together():
    """What follows a log (tail, journalctl, ssh) ends with us: at SIGTERM, which the window gives as another source is
    opened, and with the window itself, a crashed one too (LOGS_WINDOW). A tail left alone on a quiet file would stay for
    good: it notices that nobody reads it only as it writes (#5906)"""
    def stopped(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stopped)
    if os.environ.get("LOGS_WINDOW"):
        ctypes.CDLL(None).prctl(1, int(signal.SIGTERM), 0, 0, 0)     # PR_SET_PDEATHSIG


def main(argv=None):
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)   # `logs show … | head` ends quietly
    p = argparse.ArgumentParser(prog="logs")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sources")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=list_sources)
    s = sub.add_parser("show")
    s.add_argument("source")
    s.add_argument("-n", type=int, default=200)
    s.add_argument("--since")
    s.add_argument("--level")
    s.add_argument("--grep")
    s.add_argument("-f", "--follow", action="store_true")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=show)
    for name, func in (("add", add), ("remove", remove)):
        s = sub.add_parser(name)
        s.add_argument("path")
        s.set_defaults(func=func)
    a = p.parse_args(argv)
    if getattr(a, "n", 0) < 0:
        fail("-n: 0 or more", 2)
    if getattr(a, "follow", False):
        end_together()
    try:
        a.func(a)
    except KeyboardInterrupt:       # before it followed anything
        sys.exit(130)


if __name__ == "__main__":
    main()
