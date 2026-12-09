"""The journal as a source of Logs (entry.py): `journalctl -o json` lines → entries, the command for a source, and the
units there are. A source is journal:user (every user unit), journal:UNIT (a user unit), journal:system or
journal:system:UNIT. A message's lines that journald got one by one (a Python traceback on stderr) fold into one row.
"""
import json
import re
import subprocess

import entry

# journald's PRIORITY (syslog's) → Logs' level, and back for journalctl -p (the least urgent one let through)
PRIORITY = {0: "critical", 1: "critical", 2: "critical", 3: "error", 4: "warning", 5: "notice", 6: "info", 7: "debug"}
MAX_PRIORITY = {"critical": 2, "error": 3, "warning": 4, "notice": 5, "info": 6, "debug": 7}
UNIT_TYPES = "service,timer,socket,path"


def text(value):
    """A journal field: text, or a list of bytes when it wasn't UTF-8 (or had control characters), or missing"""
    if isinstance(value, list):
        return bytes(v for v in value if isinstance(v, int)).decode("utf-8", "replace")
    return "" if value is None else str(value)


def to_entry(obj, source):
    """One journalctl -o json object → an entry; a message of several lines keeps its first as the message"""
    try:
        ts = int(obj.get("__REALTIME_TIMESTAMP")) / 1e6
    except (TypeError, ValueError):
        ts = None
    try:
        level = PRIORITY.get(int(obj.get("PRIORITY", 6)), "info")
    except (TypeError, ValueError):
        level = "info"
    # systemd's own lines about a unit (Started, Failed) name it in USER_UNIT/UNIT; their sender is only init.scope
    unit = obj.get("USER_UNIT") or obj.get("UNIT") or obj.get("_SYSTEMD_USER_UNIT") or obj.get("_SYSTEMD_UNIT") \
        or obj.get("SYSLOG_IDENTIFIER") or obj.get("_COMM")
    message = text(obj.get("MESSAGE")).rstrip("\n")
    first, _, rest = message.partition("\n")
    data = {k: text(obj[f]) for k, f in (("pid", "_PID"), ("identifier", "SYSLOG_IDENTIFIER"),
                                         ("cursor", "__CURSOR")) if obj.get(f) is not None}
    return entry.make(source, first, ts=ts, level=level, unit=text(unit) or None, trace=rest or None, data=data)


class Parser:
    """journalctl -o json's lines → entries, a traceback's lines folded into one row per unit and process"""

    def __init__(self, source):
        self.source = source
        self.folder = entry.Folder(key=lambda e: (e["unit"], e["data"].get("pid")))

    def push(self, line):
        line = line.strip()
        if not line:
            return []
        try:
            obj = json.loads(line)
        except ValueError:
            return []
        return self.folder.push(to_entry(obj, self.source)) if isinstance(obj, dict) else []

    def flush(self):
        return self.folder.flush()


def scope(source):
    """journal:… → (system, unit or None)"""
    rest = source.split(":", 1)[1] if ":" in source else "user"
    if rest == "system" or rest.startswith("system:"):
        return True, rest[len("system:"):] or None
    return False, None if rest == "user" else rest


def cuts(level):
    """Whether journalctl's -p for LEVEL would leave rows out that folding makes LEVEL: a service's traceback on stderr
    is at info (6), and only Folder makes it an error (#4803). So above info, the level is filtered after folding,
    reading every line: the caller asks for more lines (read_more) and filters itself."""
    return bool(level) and level in MAX_PRIORITY and MAX_PRIORITY[level] < MAX_PRIORITY["info"]


def argv(source, n=200, since=None, level=None, grep=None, follow=False, after=None):
    """The journalctl command for a source: the last N rows (since: epoch seconds; level: the least urgent one shown,
    passed to journalctl only where it cuts nothing, see cuts(); grep: text, case-insensitive, journalctl's own -g), then
    following with -f; after: a cursor, what comes after it instead of the last N"""
    system, unit = scope(source)
    cmd = ["journalctl", "-o", "json", "--no-pager", "-q", "-n", str(n)]
    if not system:
        cmd.append("--user")
    if unit:
        cmd += ["-u", unit]
    if since is not None:
        cmd += ["--since", "@%d" % int(since)]
    if level and level in MAX_PRIORITY and not cuts(level):
        cmd += ["-p", "0..%d" % MAX_PRIORITY[level]]
    if grep:
        # -g takes a pattern (PCRE2), but --grep is text, as matches() reads it: "(foo" or "[x]" taken as written (#4804)
        cmd += ["-g", re.escape(grep), "--case-sensitive=false"]
    if after:
        cmd += ["--after-cursor", after]     # overrides -n
    if follow:
        cmd.append("-f")
    return cmd


def read_more(n, filtered):
    """How many lines to read first for N rows: N, or with a level filtered after folding many more (read again with
    MORE times as many until N rows pass, or the journal's start, or MAX_LINES)"""
    return max(n * 10, 2000) if filtered else n


MORE = 4
MAX_LINES = 200000


class Counted:
    """A parser that counts the lines it was given and keeps the last one's cursor: whether journalctl gave all it
    was asked (so there may be more before), and where following goes on from"""

    def __init__(self, parser):
        self.parser, self.lines, self.last = parser, 0, None

    def push(self, line):
        if line.strip():
            self.lines += 1
            self.last = line
        return self.parser.push(line)

    def flush(self):
        return self.parser.flush()

    def cursor(self):
        try:
            return json.loads(self.last).get("__CURSOR") if self.last else None
        except ValueError:
            return None


def parse_units(out):
    """systemctl list-units --plain --no-legend's lines → unit names (the first column; a failed one starts with ●)"""
    names = []
    for line in out.splitlines():
        parts = line.replace("●", " ").split()
        if parts and "." in parts[0]:
            names.append(parts[0])
    return names


def with_files(loaded, files):
    """The loaded units that have a unit file (theirs or their template's): a transient one (systemd-run's, a rule's
    run) has none, and would crowd the list; its log is still journal:UNIT"""
    def template(u):
        name, at, rest = u.partition("@")
        return name + "@" + rest[rest.rfind("."):] if at else u
    files = set(files)
    return sorted({u for u in loaded if u in files or template(u) in files})


def units(system=False):
    """The units systemd knows, loaded or not, with a unit file: the user's, or the system's"""
    base = ["systemctl"] + ([] if system else ["--user"])
    flags = ["--plain", "--no-legend", "--no-pager", "--type=" + UNIT_TYPES]
    try:
        loaded = subprocess.run(base + ["list-units", "--all"] + flags, capture_output=True, text=True, timeout=10)
        files = subprocess.run(base + ["list-unit-files"] + flags, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return with_files(parse_units(loaded.stdout), parse_units(files.stdout))
