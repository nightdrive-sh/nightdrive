"""Containers as a source of Logs (entry.py): docker:NAME and podman:NAME, read with `ENGINE logs --timestamps`.

The engine puts its own time (RFC 3339, nanoseconds) before each line the container wrote, on stdout or stderr: that is
the row's time, and the program's own timestamp after it, if any, is taken out of the message. The rest is read as a
plain file's line (filelog.py): its level from its words, a stack trace folded into the row above. A container's lines
are often indented (`php artisan serve`'s), so an indented line folds only when it came right after the one above
(FOLD_GAP), as a trace's lines do.

Both engines are listed when they answer: docker without access to its socket (not in the docker group) or podman not
installed simply add none. Podman's docker shim (podman-docker) would list the same containers twice: a docker row
whose id is one of podman's is left out.
"""
import datetime
import json
import re
import subprocess

import entry
import filelog

ENGINES = ("podman", "docker")
LIST_TIMEOUT = 5          # s for `ps`: a daemon that hangs mustn't hold up the sidebar
FOLD_GAP = 1.0            # s: an indented line further apart than this from the one above is a row of its own
STAMP = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)) ?")
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")   # docker's and podman's container names


def split(source):
    """docker:NAME → ("docker", "NAME"); ValueError for anything else"""
    engine, _, name = source.partition(":")
    if engine not in ENGINES or not NAME.match(name):
        raise ValueError(f"{source}: not a container (docker:NAME, podman:NAME)")
    return engine, name


def parse_ps(engine, out):
    """`ENGINE ps -a`'s JSON (podman: one list; docker: one object a line) → [{name, id, running, image}]"""
    try:
        items = json.loads(out) if engine == "podman" else [json.loads(x) for x in out.splitlines() if x.strip()]
    except ValueError:
        return []
    rows = []
    for c in items if isinstance(items, list) else []:
        if not isinstance(c, dict):
            continue
        names = c.get("Names")
        name = (names[0] if isinstance(names, list) and names else names if isinstance(names, str) else "") or ""
        name = name.split(",")[0].lstrip("/")
        if not NAME.match(name):
            continue
        rows.append({"name": name, "id": str(c.get("Id") or c.get("ID") or ""),
                     "running": str(c.get("State", "")).lower() == "running", "image": str(c.get("Image") or "")})
    return rows


def ps_argv(engine):
    fmt = "json" if engine == "podman" else "{{json .}}"
    return [engine, "ps", "-a", "--format", fmt]


def listed(run=subprocess.run):
    """Every container of both engines → [(engine, row)]"""
    found = {}
    for engine in ENGINES:
        try:
            r = run(ps_argv(engine), capture_output=True, text=True, timeout=LIST_TIMEOUT)
        except (OSError, subprocess.TimeoutExpired):
            continue
        found[engine] = parse_ps(engine, r.stdout) if r.returncode == 0 else []
    podman_ids = [c["id"] for c in found.get("podman", []) if c["id"]]
    out = [("podman", c) for c in found.get("podman", [])]
    out += [("docker", c) for c in found.get("docker", [])
            if not (c["id"] and any(p.startswith(c["id"]) for p in podman_ids))]
    return out


def container_sources(run=subprocess.run):
    """The containers' sources: running ones first, then by name"""
    rows = [{"id": f"{engine}:{c['name']}", "title": c["name"], "group": "Containers", "running": c["running"],
             "image": c["image"]} for engine, c in listed(run)]
    return sorted(rows, key=lambda r: (not r["running"], r["title"].lower(), r["id"]))


def utc(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def argv(source, n=200, since=None, follow=False):
    """`ENGINE logs` for a source: its last N lines (a filter asks for more: the caller cuts), then following"""
    engine, name = split(source)
    cmd = [engine, "logs", "--timestamps", "--tail", str(n)]
    if since is not None:
        cmd += ["--since", utc(since)]
    if follow:
        cmd.append("--follow")
    return cmd + ["--", name]


def exists_argv(source):
    """Whether the container is there: its error (no such container, no access) is what the window shows"""
    engine, name = split(source)
    return [engine, "container", "inspect", "--format", "{{.Name}}", "--", name]


class Parser:
    """`ENGINE logs --timestamps`' lines → entries"""

    def __init__(self, source):
        self.source, self.folder, self.last_ts = source, entry.Folder(), None

    def push(self, line):
        line = line.rstrip("\r\n")
        m = STAMP.match(line)
        ts, rest = self.last_ts, line
        if m:
            try:
                ts, rest = entry.to_epoch(m.group(1)), line[m.end():]
            except ValueError:
                pass
        if not rest.strip():
            return []
        near = ts is not None and self.last_ts is not None and ts - self.last_ts <= FOLD_GAP
        self.last_ts = ts
        if near and entry.CONTINUATION.match(rest):
            return self.folder.push(entry.make(self.source, rest, ts=ts))     # folds into the row above
        # The program's own time is taken off (the engine's is the row's), a web server's line read whole
        _, level, body, data, cont = filelog.read_line(rest.lstrip())
        if cont:
            body = "    " + body
        return self.folder.push(entry.make(self.source, body, ts=ts, level=level, data=data))

    def flush(self):
        return self.folder.flush()
