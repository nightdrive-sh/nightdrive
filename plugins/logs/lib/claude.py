"""Claude's side of Logs (mcp.json, #4426): logs_sources and logs_recent, `logs show --json` slimmed for a reader.

  claude.py sources                   the journal's, the files' and the containers' sources: {sources: [{id, title,
                                      group}]}
  claude.py recent SOURCE [-n N] [--since WHEN] [--level LEVEL] [--grep TEXT]
                                      its last entries: {source, entries: [{time, level, unit?, message, trace?,
                                      data? (JSON text)}]}

Only the journal, the files Logs lists and the containers here (docker:NAME, podman:NAME, as `ENGINE logs` reads them
for the user): another computer's (ssh:…) is refused, as it would reach it with the user's keys; the signal bus stays with signals_recent, which keeps to Access (a mail's
signal, a notification), and file:PATH is refused for any file that isn't among Logs' sources, so this never reads
~/.ssh or a .env. Secrets in what it returns are masked by the MCP server (mcp.json's mask), unless Access says not.
"""
import argparse
import contextlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cli  # noqa: E402
import containers  # noqa: E402
import journal  # noqa: E402
import sources  # noqa: E402

MAX_MESSAGE = 2000      # characters of one message, the rest cut: one huge JSON line mustn't fill the reply
MAX_TRACE = 60          # a stack trace's last lines, where the error is
DROP = ("cursor", "pid")  # the journal's bookkeeping, nothing to read


def fail(msg, code=1):
    print(msg, file=sys.stderr)
    sys.exit(code)


def allowed(source, files=None):
    """None when Claude may read source, else the reason"""
    try:
        kind = sources.kind_of(source)
    except ValueError as e:
        return str(e)
    if kind == "signals":
        return "The signal bus is signals_recent's: it keeps to what Access lets you read."
    if kind == "ssh":
        return ("Another computer's log stays in Logs' window and `logs show`: these tools don't reach other machines "
                "through the user's ssh keys.")
    if kind == "file":
        files = sources.file_sources() + sources.web_sources() if files is None else files
        ids = {r["id"] for r in files}
        if source not in ids and "file:" + sources.tidy(source[len("file:"):]) not in ids:
            return (f"{source}: not among Logs' files (logs_sources lists them; the user adds one in Logs with + "
                    "or `logs add PATH`).")
    return None


def slim(e):
    out = {"time": e["time"], "level": e["level"]}
    if e.get("unit"):
        out["unit"] = e["unit"]
    msg = e.get("message") or ""
    out["message"] = msg if len(msg) <= MAX_MESSAGE else msg[:MAX_MESSAGE] + " …"
    if e.get("trace"):
        lines = e["trace"].splitlines()
        cut = len(lines) - MAX_TRACE
        out["trace"] = "\n".join(([f"… {cut} lines above"] if cut > 0 else []) + lines[-MAX_TRACE:])
    data = {k: v for k, v in (e.get("data") or {}).items() if k not in DROP}
    if data:   # as JSON text: the server's mask reads strings only, and a Laravel context may hold a token anywhere
        out["data"] = json.dumps(data, ensure_ascii=False)
    return out


def list_sources():
    rows = sources.journal_sources(journal.units()) + sources.file_sources() + sources.web_sources() \
        + containers.container_sources()
    def short(r):
        return {k: r[k] for k in ("id", "title", "group")} | {k: True for k in ("missing", "running", "denied") if r.get(k)}
    print(json.dumps({"sources": [short(r) for r in rows]}, ensure_ascii=False))


def recent(a):
    why = allowed(a.source)
    if why:
        fail(why)
    argv = ["show", a.source, "-n", str(a.n), "--json"]
    for flag in ("since", "level", "grep"):
        if getattr(a, flag):
            argv += [f"--{flag}", getattr(a, flag)]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cli.main(argv)       # its errors go to stderr with an exit, which is what Claude reads
    shown = json.loads(buf.getvalue())
    print(json.dumps({"source": a.source, "entries": [slim(e) for e in shown["entries"]]}, ensure_ascii=False))


def main(argv=None):
    p = argparse.ArgumentParser(prog="claude.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sources")
    s = sub.add_parser("recent")
    s.add_argument("source")
    s.add_argument("-n", type=int, default=50)
    s.add_argument("--since")
    s.add_argument("--level")
    s.add_argument("--grep")
    a = p.parse_args(argv)
    if a.cmd == "sources":
        list_sources()
    else:
        recent(a)


if __name__ == "__main__":
    main()
